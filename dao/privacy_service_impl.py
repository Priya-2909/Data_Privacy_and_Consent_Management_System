from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re

import pyodbc

from dao.activity_log_dao import ActivityLogDAO
from dao.privacy_service import PrivacyService
from exception.privacy_exceptions import (
    ActivityLogException,
    ConsentNotPermittedException,
    ConsentWithdrawalException,
    DatabaseOperationException,
    DuplicateRecordException,
    InvalidInputException,
    InvalidRequestStatusException,
    LegalRetentionException,
    PrivacyException,
    RecordNotFoundException,
    RequestDeadlineExceededException,
)
from util.db_conn_util import DBConnUtil

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PrivacyServiceImpl(PrivacyService):
    """Concrete service implementation backed by Microsoft SQL Server and MongoDB."""

    connection: pyodbc.Connection | None = None

    def __init__(self, config_path: str | Path | None = None) -> None:
        """Initialize the service with an optional configuration file path."""
        self._config_path = config_path
        self._activity_log_dao = ActivityLogDAO(config_path)

    # Shared helpers

    @staticmethod
    def _utc_now() -> datetime:
        """Return the current UTC timestamp (naive for SQL Server DATETIME2)."""
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _to_utc_naive(value: datetime, field_name: str) -> datetime:
        """Validate a datetime and convert it to a naive UTC timestamp for SQL Server."""
        if not isinstance(value, datetime):
            raise InvalidInputException(f"{field_name} must be a datetime object.")
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _validate_non_empty_str(
        value: str,
        field_name: str,
        max_length: int | None = None,
    ) -> str:
        """Validate a non-empty string and optional maximum character length."""
        if not isinstance(value, str) or not value.strip():
            raise InvalidInputException(f"{field_name} must be a non-empty string.")
        cleaned = value.strip()
        if max_length is not None and len(cleaned) > max_length:
            raise InvalidInputException(
                f"{field_name} must not exceed {max_length} characters."
            )
        return cleaned

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> int:
        """Validate that a value is a positive integer (excluding booleans)."""
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise InvalidInputException(f"{field_name} must be a positive integer.")
        return value

    @classmethod
    def _validate_actor(cls, performed_by: str) -> str:
        """Validate the actor identifier used for activity logging."""
        return cls._validate_non_empty_str(performed_by, "performed_by")

    @classmethod
    def _validate_email(cls, email: str) -> str:
        """Validate email format and maximum schema length."""
        cleaned = cls._validate_non_empty_str(email, "email", max_length=255)
        if not _EMAIL_PATTERN.match(cleaned):
            raise InvalidInputException("email must have a valid email format.")
        return cleaned

    @staticmethod
    def _rows_to_dicts(cursor: pyodbc.Cursor) -> list[dict]:
        """Convert cursor result rows into a list of column-keyed dictionaries."""
        if not cursor.description:
            return []
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    @staticmethod
    def _is_duplicate_key_error(exc: pyodbc.Error) -> bool:
        """Return True when a pyodbc error indicates a SQL Server unique violation."""
        message = " ".join(str(arg) for arg in exc.args)
        lowered = message.lower()
        return (
            "2601" in message
            or "2627" in message
            or "unique" in lowered
            or "duplicate key" in lowered
        )

    @contextmanager
    def _db_session(self, commit: bool = False) -> Iterator[pyodbc.Cursor]:
        """Open a SQL Server connection and cursor, managing commit/rollback and cleanup."""
        conn: pyodbc.Connection | None = None
        cursor: pyodbc.Cursor | None = None
        try:
            conn = DBConnUtil.get_connection(self._config_path)
            PrivacyServiceImpl.connection = conn
            cursor = conn.cursor()
            yield cursor
            if commit:
                conn.commit()
        except PrivacyException:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise
        except pyodbc.IntegrityError as exc:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
            if self._is_duplicate_key_error(exc):
                raise DuplicateRecordException(
                    "A record with the same unique value already exists."
                ) from exc
            raise DatabaseOperationException(
                "A database integrity error occurred."
            ) from exc
        except (pyodbc.Error, FileNotFoundError, KeyError, ValueError, OSError) as exc:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise DatabaseOperationException(
                "A database operation failed."
            ) from exc
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            PrivacyServiceImpl.connection = None

    def _log_activity(
        self,
        operation_name: str,
        record_id: int | None,
        performed_by: str,
        details: dict,
        sql_committed: bool = False,
    ) -> None:
        """Record safe operation metadata in MongoDB after a successful SQL operation."""
        try:
            self._activity_log_dao.log_activity(
                operation_name=operation_name,
                record_id=record_id,
                performed_by=performed_by,
                details=details,
            )
        except ActivityLogException as exc:
            if sql_committed:
                raise ActivityLogException(
                    f"SQL changes for '{operation_name}' were already saved, "
                    "but MongoDB activity logging failed. Do not automatically retry."
                ) from exc
            raise

    # FR1 — Registration

    def register_data_principal(
        self,
        full_name: str,
        email: str,
        performed_by: str,
    ) -> int:
        """Register a new data principal and return the generated principal ID."""
        cleaned_name = self._validate_non_empty_str(
            full_name, "full_name", max_length=100
        )
        cleaned_email = self._validate_email(email)
        actor = self._validate_actor(performed_by)
        registered_at = self._utc_now()

        with self._db_session(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO data_principal (full_name, email, registered_at)
                OUTPUT INSERTED.principal_id
                VALUES (?, ?, ?)
                """,
                (cleaned_name, cleaned_email, registered_at),
            )
            row = cursor.fetchone()
            if row is None:
                raise DatabaseOperationException(
                    "Failed to retrieve the generated principal ID."
                )
            principal_id = int(row[0])

        self._log_activity(
            operation_name="register_data_principal",
            record_id=principal_id,
            performed_by=actor,
            details={"entity": "data_principal", "status": "created"},
            sql_committed=True,
        )
        return principal_id

    def register_data_category(
        self,
        category_name: str,
        description: str,
        performed_by: str,
    ) -> int:
        """Register a new data category and return the generated category ID."""
        cleaned_name = self._validate_non_empty_str(
            category_name, "category_name", max_length=100
        )
        cleaned_description = self._validate_non_empty_str(
            description, "description", max_length=500
        )
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO data_category (category_name, description)
                OUTPUT INSERTED.category_id
                VALUES (?, ?)
                """,
                (cleaned_name, cleaned_description),
            )
            row = cursor.fetchone()
            if row is None:
                raise DatabaseOperationException(
                    "Failed to retrieve the generated category ID."
                )
            category_id = int(row[0])

        self._log_activity(
            operation_name="register_data_category",
            record_id=category_id,
            performed_by=actor,
            details={"entity": "data_category", "status": "created"},
            sql_committed=True,
        )
        return category_id

    def register_processing_purpose(
        self,
        purpose_name: str,
        description: str,
        category_ids: list[int],
        retention_days: int,
        is_legal_retention: bool,
        legal_reason: str | None,
        performed_by: str,
    ) -> int:
        """Register a processing purpose, its category mappings, and retention policy."""
        cleaned_name = self._validate_non_empty_str(
            purpose_name, "purpose_name", max_length=100
        )
        cleaned_description = self._validate_non_empty_str(
            description, "description", max_length=500
        )
        if not isinstance(category_ids, list) or len(category_ids) == 0:
            raise InvalidInputException(
                "category_ids must be a non-empty list of positive integers."
            )
        validated_category_ids = [
            self._validate_positive_int(cid, "category_id") for cid in category_ids
        ]
        if len(set(validated_category_ids)) != len(validated_category_ids):
            raise InvalidInputException("category_ids must contain distinct values.")

        validated_days = self._validate_positive_int(retention_days, "retention_days")
        if not isinstance(is_legal_retention, bool):
            raise InvalidInputException("is_legal_retention must be a boolean.")

        cleaned_legal_reason: str | None
        if is_legal_retention:
            if legal_reason is None:
                raise InvalidInputException(
                    "legal_reason is required when is_legal_retention is True."
                )
            cleaned_legal_reason = self._validate_non_empty_str(
                legal_reason, "legal_reason", max_length=500
            )
        elif legal_reason is not None and isinstance(legal_reason, str) and legal_reason.strip():
            cleaned_legal_reason = self._validate_non_empty_str(
                legal_reason, "legal_reason", max_length=500
            )
        elif legal_reason is not None and not isinstance(legal_reason, str):
            raise InvalidInputException("legal_reason must be a string or None.")
        else:
            cleaned_legal_reason = None

        actor = self._validate_actor(performed_by)
        placeholders = ", ".join("?" for _ in validated_category_ids)

        with self._db_session(commit=True) as cursor:
            cursor.execute(
                f"SELECT category_id FROM data_category WHERE category_id IN ({placeholders})",
                tuple(validated_category_ids),
            )
            found_ids = {int(row[0]) for row in cursor.fetchall()}
            missing_ids = sorted(set(validated_category_ids) - found_ids)
            if missing_ids:
                raise RecordNotFoundException(
                    f"Data category ID(s) not found: {missing_ids}"
                )

            cursor.execute(
                """
                INSERT INTO processing_purpose (purpose_name, description)
                OUTPUT INSERTED.purpose_id
                VALUES (?, ?)
                """,
                (cleaned_name, cleaned_description),
            )
            row = cursor.fetchone()
            if row is None:
                raise DatabaseOperationException(
                    "Failed to retrieve the generated purpose ID."
                )
            purpose_id = int(row[0])

            for category_id in validated_category_ids:
                cursor.execute(
                    """
                    INSERT INTO purpose_data_category (purpose_id, category_id)
                    VALUES (?, ?)
                    """,
                    (purpose_id, category_id),
                )

            cursor.execute(
                """
                INSERT INTO retention_policy (
                    purpose_id,
                    retention_days,
                    is_legal_retention,
                    legal_reason
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    purpose_id,
                    validated_days,
                    1 if is_legal_retention else 0,
                    cleaned_legal_reason,
                ),
            )

        self._log_activity(
            operation_name="register_processing_purpose",
            record_id=purpose_id,
            performed_by=actor,
            details={
                "entity": "processing_purpose",
                "category_ids": validated_category_ids,
                "retention_days": validated_days,
                "is_legal_retention": is_legal_retention,
                "status": "created",
            },
            sql_committed=True,
        )
        return purpose_id

    def _fetch_principal(
        self,
        cursor: pyodbc.Cursor,
        principal_id: int,
        lock: bool = False,
    ) -> dict:
        """Fetch principal existence and erasure status, optionally locking the row."""
        lock_hint = " WITH (UPDLOCK, HOLDLOCK)" if lock else ""
        cursor.execute(
            f"""
            SELECT principal_id, erased_at
            FROM data_principal{lock_hint}
            WHERE principal_id = ?
            """,
            (principal_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise RecordNotFoundException(
                f"Data principal ID {principal_id} not found."
            )
        return {"principal_id": int(row[0]), "erased_at": row[1]}

    def _ensure_purpose_exists(
        self,
        cursor: pyodbc.Cursor,
        purpose_id: int,
    ) -> None:
        """Verify that the specified processing purpose exists."""
        cursor.execute(
            """
            SELECT purpose_id
            FROM processing_purpose
            WHERE purpose_id = ?
            """,
            (purpose_id,),
        )
        if cursor.fetchone() is None:
            raise RecordNotFoundException(
                f"Processing purpose ID {purpose_id} not found."
            )

    def _assert_processing_permitted(
        self,
        cursor: pyodbc.Cursor,
        principal_id: int,
        purpose_id: int,
        now_utc: datetime,
        lock_principal: bool = False,
        principal: dict | None = None,
        purpose_verified: bool = False,
    ) -> int:
        """Enforce BR1 using an existing cursor and return the active consent ID."""
        if principal is None:
            principal = self._fetch_principal(cursor, principal_id, lock=lock_principal)
        if not purpose_verified:
            self._ensure_purpose_exists(cursor, purpose_id)

        if principal["erased_at"] is not None:
            raise ConsentNotPermittedException(
                f"Processing is not permitted for erased principal ID {principal_id}."
            )

        cursor.execute(
            """
            SELECT consent_id
            FROM consent_record
            WHERE principal_id = ?
              AND purpose_id = ?
              AND consent_status = 'Active'
              AND granted_at <= ?
              AND expires_at > ?
              AND withdrawn_at IS NULL
            """,
            (principal_id, purpose_id, now_utc, now_utc),
        )
        row = cursor.fetchone()
        if row is None:
            raise ConsentNotPermittedException(
                f"No active valid consent found for principal ID {principal_id} "
                f"and purpose ID {purpose_id}."
            )
        return int(row[0])

    @classmethod
    def _validate_request_type(cls, request_type: str) -> str:
        """Validate that request_type is either 'Access' or 'Erasure'."""
        cleaned = cls._validate_non_empty_str(request_type, "request_type")
        if cleaned not in ("Access", "Erasure"):
            raise InvalidInputException(
                "request_type must be either 'Access' or 'Erasure'."
            )
        return cleaned

    def _fetch_request(
        self,
        cursor: pyodbc.Cursor,
        request_id: int,
        lock: bool = False,
    ) -> dict:
        """Fetch a rights request by ID, optionally locking the row."""
        lock_hint = " WITH (UPDLOCK, HOLDLOCK)" if lock else ""
        cursor.execute(
            f"""
            SELECT
                request_id,
                principal_id,
                request_type,
                request_status,
                requested_at,
                due_at,
                completed_at,
                rejected_at,
                escalated_at,
                rejection_reason
            FROM rights_request{lock_hint}
            WHERE request_id = ?
            """,
            (request_id,),
        )
        rows = self._rows_to_dicts(cursor)
        if not rows:
            raise RecordNotFoundException(
                f"Rights request ID {request_id} not found."
            )
        return rows[0]

    @staticmethod
    def _escalate_overdue_on_cursor(
        cursor: pyodbc.Cursor,
        now_utc: datetime,
    ) -> list[int]:
        """Mark overdue Received/InProgress requests as Escalated on an open cursor."""
        cursor.execute(
            """
            UPDATE rights_request
            SET request_status = 'Escalated',
                escalated_at = ?
            OUTPUT INSERTED.request_id
            WHERE request_status IN ('Received', 'InProgress')
              AND due_at < ?
            """,
            (now_utc, now_utc),
        )
        return [int(row[0]) for row in cursor.fetchall()]

    @staticmethod
    def _escalate_single_request_on_cursor(
        cursor: pyodbc.Cursor,
        request_id: int,
        now_utc: datetime,
    ) -> None:
        """Mark a single overdue unresolved request as Escalated on an open cursor."""
        cursor.execute(
            """
            UPDATE rights_request
            SET request_status = 'Escalated',
                escalated_at = ?
            WHERE request_id = ?
              AND request_status IN ('Received', 'InProgress')
            """,
            (now_utc, request_id),
        )
        if cursor.rowcount == 0:
            raise InvalidRequestStatusException(
                f"Rights request ID {request_id} could not be escalated."
            )

    # FR2 and FR3 — Consent management

    def capture_consent(
        self,
        principal_id: int,
        purpose_id: int,
        expires_at: datetime,
        performed_by: str,
    ) -> int:
        """Capture consent for a principal and purpose while preserving history."""
        validated_principal_id = self._validate_positive_int(
            principal_id, "principal_id"
        )
        validated_purpose_id = self._validate_positive_int(purpose_id, "purpose_id")
        actor = self._validate_actor(performed_by)
        expires_utc = self._to_utc_naive(expires_at, "expires_at")
        now_utc = self._utc_now()

        if expires_utc <= now_utc:
            raise InvalidInputException(
                "expires_at must be strictly later than the current UTC time."
            )

        with self._db_session(commit=True) as cursor:
            principal = self._fetch_principal(
                cursor, validated_principal_id, lock=True
            )
            self._ensure_purpose_exists(cursor, validated_purpose_id)

            if principal["erased_at"] is not None:
                raise ConsentNotPermittedException(
                    f"Cannot capture consent for erased principal ID {validated_principal_id}."
                )

            cursor.execute(
                """
                SELECT consent_id
                FROM consent_record
                WHERE principal_id = ?
                  AND purpose_id = ?
                  AND consent_status = 'Active'
                  AND expires_at > ?
                  AND withdrawn_at IS NULL
                """,
                (validated_principal_id, validated_purpose_id, now_utc),
            )
            if cursor.fetchone() is not None:
                raise DuplicateRecordException(
                    f"An active unexpired consent already exists for principal ID "
                    f"{validated_principal_id} and purpose ID {validated_purpose_id}."
                )

            cursor.execute(
                """
                UPDATE consent_record
                SET consent_status = 'Expired'
                WHERE principal_id = ?
                  AND purpose_id = ?
                  AND consent_status = 'Active'
                  AND expires_at <= ?
                """,
                (validated_principal_id, validated_purpose_id, now_utc),
            )

            cursor.execute(
                """
                INSERT INTO consent_record (
                    principal_id,
                    purpose_id,
                    consent_status,
                    granted_at,
                    expires_at
                )
                OUTPUT INSERTED.consent_id
                VALUES (?, ?, 'Active', ?, ?)
                """,
                (validated_principal_id, validated_purpose_id, now_utc, expires_utc),
            )
            row = cursor.fetchone()
            if row is None:
                raise DatabaseOperationException(
                    "Failed to retrieve the generated consent ID."
                )
            consent_id = int(row[0])

        self._log_activity(
            operation_name="capture_consent",
            record_id=consent_id,
            performed_by=actor,
            details={
                "entity": "consent_record",
                "principal_id": validated_principal_id,
                "purpose_id": validated_purpose_id,
                "status": "Active",
            },
            sql_committed=True,
        )
        return consent_id

    def withdraw_consent(
        self,
        principal_id: int,
        purpose_id: int,
        performed_by: str,
    ) -> int:
        """Immediately withdraw the active unexpired consent for a principal and purpose."""
        validated_principal_id = self._validate_positive_int(
            principal_id, "principal_id"
        )
        validated_purpose_id = self._validate_positive_int(purpose_id, "purpose_id")
        actor = self._validate_actor(performed_by)
        now_utc = self._utc_now()

        with self._db_session(commit=True) as cursor:
            self._fetch_principal(cursor, validated_principal_id, lock=True)
            self._ensure_purpose_exists(cursor, validated_purpose_id)

            cursor.execute(
                """
                SELECT consent_id
                FROM consent_record
                WHERE principal_id = ?
                  AND purpose_id = ?
                  AND consent_status = 'Active'
                  AND granted_at <= ?
                  AND expires_at > ?
                  AND withdrawn_at IS NULL
                """,
                (validated_principal_id, validated_purpose_id, now_utc, now_utc),
            )
            row = cursor.fetchone()
            if row is None:
                raise ConsentWithdrawalException(
                    f"No active unexpired consent found to withdraw for principal ID "
                    f"{validated_principal_id} and purpose ID {validated_purpose_id}."
                )
            consent_id = int(row[0])

            cursor.execute(
                """
                UPDATE consent_record
                SET consent_status = 'Withdrawn',
                    withdrawn_at = ?
                WHERE consent_id = ?
                  AND consent_status = 'Active'
                  AND withdrawn_at IS NULL
                """,
                (now_utc, consent_id),
            )
            if cursor.rowcount == 0:
                raise ConsentWithdrawalException(
                    f"Active consent ID {consent_id} could not be withdrawn."
                )

        self._log_activity(
            operation_name="withdraw_consent",
            record_id=consent_id,
            performed_by=actor,
            details={
                "entity": "consent_record",
                "principal_id": validated_principal_id,
                "purpose_id": validated_purpose_id,
                "status": "Withdrawn",
            },
            sql_committed=True,
        )
        return consent_id

    def check_processing_permission(
        self,
        principal_id: int,
        purpose_id: int,
        performed_by: str,
    ) -> bool:
        """Return True if BR1 permits processing; otherwise raise ConsentNotPermittedException."""
        validated_principal_id = self._validate_positive_int(
            principal_id, "principal_id"
        )
        validated_purpose_id = self._validate_positive_int(purpose_id, "purpose_id")
        actor = self._validate_actor(performed_by)
        now_utc = self._utc_now()

        with self._db_session(commit=False) as cursor:
            consent_id = self._assert_processing_permitted(
                cursor,
                validated_principal_id,
                validated_purpose_id,
                now_utc,
                lock_principal=False,
            )

        self._log_activity(
            operation_name="check_processing_permission",
            record_id=consent_id,
            performed_by=actor,
            details={
                "entity": "consent_record",
                "principal_id": validated_principal_id,
                "purpose_id": validated_purpose_id,
                "permitted": True,
            },
            sql_committed=False,
        )
        return True

    # Personal data management

    def record_personal_data(
        self,
        principal_id: int,
        purpose_id: int,
        category_id: int,
        data_value: str,
        performed_by: str,
    ) -> int:
        """Record personal data after verifying mapping, retention policy, and consent."""
        validated_principal_id = self._validate_positive_int(
            principal_id, "principal_id"
        )
        validated_purpose_id = self._validate_positive_int(purpose_id, "purpose_id")
        validated_category_id = self._validate_positive_int(category_id, "category_id")
        cleaned_value = self._validate_non_empty_str(
            data_value, "data_value", max_length=500
        )
        actor = self._validate_actor(performed_by)
        collected_at = self._utc_now()

        with self._db_session(commit=True) as cursor:
            principal = self._fetch_principal(
                cursor, validated_principal_id, lock=True
            )
            self._ensure_purpose_exists(cursor, validated_purpose_id)

            cursor.execute(
                """
                SELECT 1
                FROM purpose_data_category
                WHERE purpose_id = ? AND category_id = ?
                """,
                (validated_purpose_id, validated_category_id),
            )
            if cursor.fetchone() is None:
                raise InvalidInputException(
                    f"Data category ID {validated_category_id} is not mapped "
                    f"to processing purpose ID {validated_purpose_id}."
                )

            cursor.execute(
                """
                SELECT policy_id
                FROM retention_policy
                WHERE purpose_id = ?
                """,
                (validated_purpose_id,),
            )
            if cursor.fetchone() is None:
                raise RecordNotFoundException(
                    f"No retention policy found for processing purpose ID {validated_purpose_id}."
                )

            self._assert_processing_permitted(
                cursor,
                validated_principal_id,
                validated_purpose_id,
                collected_at,
                principal=principal,
                purpose_verified=True,
            )

            cursor.execute(
                """
                INSERT INTO personal_data_record (
                    principal_id,
                    purpose_id,
                    category_id,
                    data_value,
                    collected_at
                )
                OUTPUT INSERTED.record_id
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    validated_principal_id,
                    validated_purpose_id,
                    validated_category_id,
                    cleaned_value,
                    collected_at,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                raise DatabaseOperationException(
                    "Failed to retrieve the generated personal data record ID."
                )
            record_id = int(row[0])

        self._log_activity(
            operation_name="record_personal_data",
            record_id=record_id,
            performed_by=actor,
            details={
                "entity": "personal_data_record",
                "principal_id": validated_principal_id,
                "purpose_id": validated_purpose_id,
                "category_id": validated_category_id,
                "status": "created",
            },
            sql_committed=True,
        )
        return record_id

    # FR4 — Rights requests

    def submit_rights_request(
        self,
        principal_id: int,
        request_type: str,
        performed_by: str,
    ) -> int:
        """Submit a new Access or Erasure rights request and return its request ID."""
        validated_principal_id = self._validate_positive_int(
            principal_id, "principal_id"
        )
        validated_type = self._validate_request_type(request_type)
        actor = self._validate_actor(performed_by)
        requested_at = self._utc_now()

        with self._db_session(commit=True) as cursor:
            principal = self._fetch_principal(
                cursor, validated_principal_id, lock=True
            )
            if principal["erased_at"] is not None:
                raise InvalidInputException(
                    f"Cannot submit a rights request for erased principal ID "
                    f"{validated_principal_id}."
                )

            cursor.execute(
                """
                INSERT INTO rights_request (
                    principal_id,
                    request_type,
                    request_status,
                    requested_at
                )
                OUTPUT INSERTED.request_id
                VALUES (?, ?, 'Received', ?)
                """,
                (validated_principal_id, validated_type, requested_at),
            )
            row = cursor.fetchone()
            if row is None:
                raise DatabaseOperationException(
                    "Failed to retrieve the generated rights request ID."
                )
            request_id = int(row[0])

        self._log_activity(
            operation_name="submit_rights_request",
            record_id=request_id,
            performed_by=actor,
            details={
                "entity": "rights_request",
                "principal_id": validated_principal_id,
                "request_type": validated_type,
                "status": "Received",
            },
            sql_committed=True,
        )
        return request_id

    def start_rights_request(
        self,
        request_id: int,
        performed_by: str,
    ) -> None:
        """Transition a rights request from Received to InProgress, or escalate if overdue."""
        validated_request_id = self._validate_positive_int(request_id, "request_id")
        actor = self._validate_actor(performed_by)
        now_utc = self._utc_now()
        escalated = False

        with self._db_session(commit=True) as cursor:
            req = self._fetch_request(cursor, validated_request_id, lock=True)
            status = req["request_status"]
            due_at = req["due_at"]

            if status in ("Received", "InProgress") and due_at < now_utc:
                self._escalate_single_request_on_cursor(
                    cursor, validated_request_id, now_utc
                )
                escalated = True
            elif status != "Received":
                raise InvalidRequestStatusException(
                    f"Cannot start rights request ID {validated_request_id} "
                    f"from status '{status}'."
                )
            else:
                cursor.execute(
                    """
                    UPDATE rights_request
                    SET request_status = 'InProgress'
                    WHERE request_id = ?
                      AND request_status = 'Received'
                    """,
                    (validated_request_id,),
                )
                if cursor.rowcount == 0:
                    raise InvalidRequestStatusException(
                        f"Rights request ID {validated_request_id} could not be started."
                    )

        if escalated:
            self._log_activity(
                operation_name="start_rights_request",
                record_id=validated_request_id,
                performed_by=actor,
                details={
                    "entity": "rights_request",
                    "status": "Escalated",
                    "overdue": True,
                },
                sql_committed=True,
            )
            raise RequestDeadlineExceededException(
                f"Rights request ID {validated_request_id} has exceeded its "
                "deadline and has been escalated."
            )

        self._log_activity(
            operation_name="start_rights_request",
            record_id=validated_request_id,
            performed_by=actor,
            details={"entity": "rights_request", "status": "InProgress"},
            sql_committed=True,
        )

    def complete_rights_request(
        self,
        request_id: int,
        performed_by: str,
    ) -> dict:
        """Complete an Access or Erasure rights request, enforcing deadlines and legal retention."""
        validated_request_id = self._validate_positive_int(request_id, "request_id")
        actor = self._validate_actor(performed_by)
        now_utc = self._utc_now()

        outcome = ""
        result_payload: dict | None = None
        log_details: dict = {}
        rejected_principal_id: int | None = None

        with self._db_session(commit=True) as cursor:
            initial_req = self._fetch_request(cursor, validated_request_id, lock=False)
            principal_id = int(initial_req["principal_id"])

            # Acquire principal lock before request update lock to avoid deadlocks.
            principal = self._fetch_principal(cursor, principal_id, lock=True)
            req = self._fetch_request(cursor, validated_request_id, lock=True)

            status = req["request_status"]
            req_type = req["request_type"]
            due_at = req["due_at"]

            if status in ("Completed", "Rejected"):
                raise InvalidRequestStatusException(
                    f"Rights request ID {validated_request_id} is already '{status}'."
                )

            if status in ("Received", "InProgress") and due_at < now_utc:
                self._escalate_single_request_on_cursor(
                    cursor, validated_request_id, now_utc
                )
                outcome = "escalated"
                log_details = {
                    "entity": "rights_request",
                    "request_type": req_type,
                    "status": "Escalated",
                    "overdue": True,
                }
            elif status not in ("InProgress", "Escalated"):
                raise InvalidRequestStatusException(
                    f"Cannot complete rights request ID {validated_request_id} "
                    f"from status '{status}'."
                )
            elif req_type == "Access":
                cursor.execute(
                    """
                    SELECT principal_id, full_name, email, registered_at, erased_at
                    FROM data_principal
                    WHERE principal_id = ?
                    """,
                    (principal_id,),
                )
                profile_rows = self._rows_to_dicts(cursor)
                principal_profile = profile_rows[0] if profile_rows else {}

                if principal["erased_at"] is None:
                    cursor.execute(
                        """
                        SELECT
                            record_id,
                            principal_id,
                            purpose_id,
                            category_id,
                            data_value,
                            collected_at
                        FROM personal_data_record
                        WHERE principal_id = ?
                          AND erased_at IS NULL
                        ORDER BY record_id
                        """,
                        (principal_id,),
                    )
                    personal_data_records = self._rows_to_dicts(cursor)
                else:
                    personal_data_records = []

                cursor.execute(
                    """
                    UPDATE rights_request
                    SET request_status = 'Completed',
                        completed_at = ?
                    WHERE request_id = ?
                      AND request_status IN ('InProgress', 'Escalated')
                    """,
                    (now_utc, validated_request_id),
                )
                if cursor.rowcount == 0:
                    raise InvalidRequestStatusException(
                        f"Rights request ID {validated_request_id} could not be completed."
                    )

                outcome = "completed_access"
                result_payload = {
                    "request_id": validated_request_id,
                    "request_type": "Access",
                    "request_status": "Completed",
                    "principal": principal_profile,
                    "personal_data_records": personal_data_records,
                }
                log_details = {
                    "entity": "rights_request",
                    "request_type": "Access",
                    "status": "Completed",
                    "records_returned": len(personal_data_records),
                }
            else:
                cursor.execute(
                    """
                    SELECT pdr.record_id, pdr.purpose_id
                    FROM personal_data_record pdr
                    INNER JOIN retention_policy rp
                        ON pdr.purpose_id = rp.purpose_id
                    WHERE pdr.principal_id = ?
                      AND pdr.erased_at IS NULL
                      AND rp.is_legal_retention = 1
                      AND DATEADD(DAY, rp.retention_days, pdr.collected_at) > ?
                    ORDER BY pdr.record_id
                    """,
                    (principal_id, now_utc),
                )
                blocked_rows = cursor.fetchall()

                if blocked_rows:
                    rejection_reason = (
                        f"Erasure rejected: {len(blocked_rows)} personal data "
                        "record(s) remain under active legal retention."
                    )
                    cursor.execute(
                        """
                        UPDATE rights_request
                        SET request_status = 'Rejected',
                            rejected_at = ?,
                            rejection_reason = ?
                        WHERE request_id = ?
                          AND request_status IN ('InProgress', 'Escalated')
                        """,
                        (now_utc, rejection_reason, validated_request_id),
                    )
                    if cursor.rowcount == 0:
                        raise InvalidRequestStatusException(
                            f"Rights request ID {validated_request_id} could not be rejected."
                        )
                    outcome = "rejected_legal_retention"
                    rejected_principal_id = principal_id
                    log_details = {
                        "entity": "rights_request",
                        "request_type": "Erasure",
                        "status": "Rejected",
                        "blocked_records": len(blocked_rows),
                    }
                else:
                    cursor.execute(
                        """
                        UPDATE personal_data_record
                        SET data_value = NULL,
                            erased_at = ?
                        WHERE principal_id = ?
                          AND erased_at IS NULL
                        """,
                        (now_utc, principal_id),
                    )
                    erased_records_count = max(cursor.rowcount, 0)

                    cursor.execute(
                        """
                        UPDATE consent_record
                        SET consent_status = 'Expired'
                        WHERE principal_id = ?
                          AND consent_status = 'Active'
                          AND expires_at <= ?
                        """,
                        (principal_id, now_utc),
                    )
                    expired_consents_count = max(cursor.rowcount, 0)

                    cursor.execute(
                        """
                        UPDATE consent_record
                        SET consent_status = 'Withdrawn',
                            withdrawn_at = ?
                        WHERE principal_id = ?
                          AND consent_status = 'Active'
                          AND withdrawn_at IS NULL
                        """,
                        (now_utc, principal_id),
                    )
                    withdrawn_consents_count = max(cursor.rowcount, 0)

                    cursor.execute(
                        """
                        UPDATE data_principal
                        SET full_name = NULL,
                            email = NULL,
                            erased_at = ?
                        WHERE principal_id = ?
                          AND erased_at IS NULL
                        """,
                        (now_utc, principal_id),
                    )
                    principal_erased = max(cursor.rowcount, 0)

                    cursor.execute(
                        """
                        UPDATE rights_request
                        SET request_status = 'Completed',
                            completed_at = ?
                        WHERE request_id = ?
                          AND request_status IN ('InProgress', 'Escalated')
                        """,
                        (now_utc, validated_request_id),
                    )
                    if cursor.rowcount == 0:
                        raise InvalidRequestStatusException(
                            f"Rights request ID {validated_request_id} could not be completed."
                        )

                    outcome = "completed_erasure"
                    result_payload = {
                        "request_id": validated_request_id,
                        "request_type": "Erasure",
                        "request_status": "Completed",
                        "erased_personal_data_records": erased_records_count,
                        "expired_consents": expired_consents_count,
                        "withdrawn_consents": withdrawn_consents_count,
                        "principal_erased": principal_erased,
                    }
                    log_details = {
                        "entity": "rights_request",
                        "request_type": "Erasure",
                        "status": "Completed",
                        "erased_personal_data_records": erased_records_count,
                        "expired_consents": expired_consents_count,
                        "withdrawn_consents": withdrawn_consents_count,
                    }

        self._log_activity(
            operation_name="complete_rights_request",
            record_id=validated_request_id,
            performed_by=actor,
            details=log_details,
            sql_committed=True,
        )

        if outcome == "escalated":
            raise RequestDeadlineExceededException(
                f"Rights request ID {validated_request_id} has exceeded its "
                "deadline and has been escalated."
            )
        if outcome == "rejected_legal_retention":
            raise LegalRetentionException(
                f"Erasure request ID {validated_request_id} for principal ID "
                f"{rejected_principal_id} was rejected due to active legal retention."
            )
        return result_payload if result_payload is not None else {}

    def _log_escalation_batch(
        self,
        escalated_ids: list[int],
        performed_by: str,
        list_details: dict | None = None,
    ) -> None:
        """Log committed overdue escalations independently (and optional list audit)."""
        confirmed_ids: list[int] = []
        unconfirmed_ids: list[int] = []
        first_error: ActivityLogException | None = None

        for req_id in escalated_ids:
            try:
                self._activity_log_dao.log_activity(
                    operation_name="escalate_overdue_requests",
                    record_id=req_id,
                    performed_by=performed_by,
                    details={
                        "entity": "rights_request",
                        "status": "Escalated",
                        "overdue": True,
                    },
                )
                confirmed_ids.append(req_id)
            except ActivityLogException as exc:
                unconfirmed_ids.append(req_id)
                if first_error is None:
                    first_error = exc

        list_log_status: str | None = None
        if list_details is not None:
            try:
                self._activity_log_dao.log_activity(
                    operation_name="list_rights_requests",
                    record_id=None,
                    performed_by=performed_by,
                    details=list_details,
                )
                list_log_status = "confirmed"
            except ActivityLogException as exc:
                list_log_status = "unconfirmed"
                if first_error is None:
                    first_error = exc

        if first_error is not None:
            sql_note = (
                "Committed SQL escalation changes remain saved"
                if escalated_ids
                else "SQL read completed"
            )
            parts = [f"{sql_note}, but MongoDB activity logging had failures."]
            if escalated_ids:
                parts.append(f"Confirmed escalation log IDs: {confirmed_ids}.")
                parts.append(f"Unconfirmed escalation log IDs: {unconfirmed_ids}.")
            if list_log_status is not None:
                parts.append(f"list_rights_requests log: {list_log_status}.")
            parts.append("Do not automatically retry uncertain writes.")
            raise ActivityLogException(" ".join(parts)) from first_error

    def escalate_overdue_requests(
        self,
        performed_by: str,
    ) -> int:
        """Mark all overdue Received/InProgress requests as Escalated and return count."""
        actor = self._validate_actor(performed_by)
        now_utc = self._utc_now()

        with self._db_session(commit=True) as cursor:
            escalated_ids = self._escalate_overdue_on_cursor(cursor, now_utc)

        self._log_escalation_batch(escalated_ids, actor)
        return len(escalated_ids)

    def list_rights_requests(
        self,
        performed_by: str,
        principal_id: int | None = None,
    ) -> list[dict]:
        """Auto-escalate overdue requests and list rights requests with optional filter."""
        actor = self._validate_actor(performed_by)
        validated_principal_id = (
            self._validate_positive_int(principal_id, "principal_id")
            if principal_id is not None
            else None
        )
        now_utc = self._utc_now()

        with self._db_session(commit=True) as cursor:
            escalated_ids = self._escalate_overdue_on_cursor(cursor, now_utc)

            if validated_principal_id is not None:
                cursor.execute(
                    """
                    SELECT
                        request_id,
                        principal_id,
                        request_type,
                        request_status,
                        requested_at,
                        due_at,
                        completed_at,
                        rejected_at,
                        escalated_at,
                        rejection_reason
                    FROM rights_request
                    WHERE principal_id = ?
                    ORDER BY request_id
                    """,
                    (validated_principal_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT
                        request_id,
                        principal_id,
                        request_type,
                        request_status,
                        requested_at,
                        due_at,
                        completed_at,
                        rejected_at,
                        escalated_at,
                        rejection_reason
                    FROM rights_request
                    ORDER BY request_id
                    """
                )
            results = self._rows_to_dicts(cursor)

        self._log_escalation_batch(
            escalated_ids,
            actor,
            list_details={
                "entity": "rights_request",
                "principal_id": validated_principal_id,
                "count": len(results),
                "escalated_count": len(escalated_ids),
            },
        )
        return results

    # Supporting display methods

    def list_data_principals(self, performed_by: str) -> list[dict]:
        """Return non-erased data principals without exposing email addresses."""
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=False) as cursor:
            cursor.execute(
                """
                SELECT principal_id, full_name, registered_at
                FROM data_principal
                WHERE erased_at IS NULL
                ORDER BY principal_id
                """
            )
            results = self._rows_to_dicts(cursor)

        self._log_activity(
            operation_name="list_data_principals",
            record_id=None,
            performed_by=actor,
            details={"entity": "data_principal", "count": len(results)},
            sql_committed=False,
        )
        return results

    def list_processing_purposes(self, performed_by: str) -> list[dict]:
        """Return processing purposes with their category mappings and retention info."""
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=False) as cursor:
            cursor.execute(
                """
                SELECT
                    pp.purpose_id,
                    pp.purpose_name,
                    pp.description,
                    dc.category_id,
                    dc.category_name,
                    rp.retention_days,
                    rp.is_legal_retention,
                    rp.legal_reason
                FROM processing_purpose pp
                LEFT JOIN purpose_data_category pdc
                    ON pp.purpose_id = pdc.purpose_id
                LEFT JOIN data_category dc
                    ON pdc.category_id = dc.category_id
                LEFT JOIN retention_policy rp
                    ON pp.purpose_id = rp.purpose_id
                ORDER BY pp.purpose_id, dc.category_id
                """
            )
            results = self._rows_to_dicts(cursor)

        self._log_activity(
            operation_name="list_processing_purposes",
            record_id=None,
            performed_by=actor,
            details={"entity": "processing_purpose", "count": len(results)},
            sql_committed=False,
        )
        return results

    def list_data_categories(self, performed_by: str) -> list[dict]:
        """Return all data categories with IDs, names, and descriptions."""
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=False) as cursor:
            cursor.execute(
                """
                SELECT category_id, category_name, description
                FROM data_category
                ORDER BY category_id
                """
            )
            results = self._rows_to_dicts(cursor)

        self._log_activity(
            operation_name="list_data_categories",
            record_id=None,
            performed_by=actor,
            details={"entity": "data_category", "count": len(results)},
            sql_committed=False,
        )
        return results

    # FR5 and mandatory reports

    def report_consent_rate(self, performed_by: str) -> list[dict]:
        """Return consent rate metrics per processing purpose (R1)."""
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=False) as cursor:
            cursor.execute(
                """
                SELECT
                    p.purpose_id,
                    p.purpose_name,
                    COUNT(DISTINCT dp.principal_id) AS valid_consent_count,
                    t.total_principals,
                    CAST(
                        100.0 * COUNT(DISTINCT dp.principal_id)
                        / NULLIF(t.total_principals, 0)
                        AS DECIMAL(5,2)
                    ) AS consent_rate_percentage
                FROM processing_purpose p
                LEFT JOIN consent_record cr
                    ON p.purpose_id = cr.purpose_id
                    AND cr.consent_status = 'Active'
                    AND cr.granted_at <= SYSUTCDATETIME()
                    AND cr.expires_at > SYSUTCDATETIME()
                LEFT JOIN data_principal dp
                    ON cr.principal_id = dp.principal_id
                    AND dp.erased_at IS NULL
                CROSS JOIN (
                    SELECT COUNT(*) AS total_principals
                    FROM data_principal
                    WHERE erased_at IS NULL
                ) t
                GROUP BY
                    p.purpose_id,
                    p.purpose_name,
                    t.total_principals
                ORDER BY p.purpose_id
                """
            )
            results = self._rows_to_dicts(cursor)

        self._log_activity(
            operation_name="report_consent_rate",
            record_id=None,
            performed_by=actor,
            details={"report": "R1", "count": len(results)},
            sql_committed=False,
        )
        return results

    def report_requests_within_deadline(self, performed_by: str) -> list[dict]:
        """Return completed rights requests finished on or before their deadline (R2)."""
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=False) as cursor:
            cursor.execute(
                """
                SELECT
                    request_id,
                    principal_id,
                    request_type,
                    requested_at,
                    due_at,
                    completed_at,
                    request_status
                FROM rights_request
                WHERE request_status = 'Completed'
                    AND completed_at <= due_at
                ORDER BY request_id
                """
            )
            results = self._rows_to_dicts(cursor)

        self._log_activity(
            operation_name="report_requests_within_deadline",
            record_id=None,
            performed_by=actor,
            details={"report": "R2", "count": len(results)},
            sql_committed=False,
        )
        return results

    def report_past_retention(self, performed_by: str) -> list[dict]:
        """Return records past their retention period from vw_past_retention_records (FR5/R3)."""
        actor = self._validate_actor(performed_by)

        with self._db_session(commit=False) as cursor:
            cursor.execute(
                """
                SELECT *
                FROM vw_past_retention_records
                ORDER BY retention_end_at
                """
            )
            results = self._rows_to_dicts(cursor)

        self._log_activity(
            operation_name="report_past_retention",
            record_id=None,
            performed_by=actor,
            details={"report": "FR5/R3", "count": len(results)},
            sql_committed=False,
        )
        return results

    # MongoDB activity log operations

    def get_recent_activity_logs(self, limit: int = 20) -> list[dict]:
        """Return the most recent MongoDB activity log entries up to limit."""
        return self._activity_log_dao.get_recent_activity_logs(limit=limit)

    def find_activity_logs_by_record_id(self, record_id: int) -> list[dict]:
        """Return MongoDB activity log entries associated with record_id."""
        return self._activity_log_dao.find_activity_logs_by_record_id(record_id)

    def find_activity_logs_by_date_range(
        self,
        start_at: datetime,
        end_at: datetime,
    ) -> list[dict]:
        """Return MongoDB activity log entries within the given UTC date range."""
        return self._activity_log_dao.find_activity_logs_by_date_range(
            start_at, end_at
        )

    def count_activity_logs_by_operation(self) -> list[dict]:
        """Return MongoDB activity log counts grouped by operation name."""
        return self._activity_log_dao.count_activity_logs_by_operation()
