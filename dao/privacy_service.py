from abc import ABC, abstractmethod
from datetime import datetime


class PrivacyService(ABC):
    """Abstract service contract for data privacy and consent management."""

    # FR1 — Registration

    @abstractmethod
    def register_data_principal(
        self,
        full_name: str,
        email: str,
        performed_by: str,
    ) -> int:
        """Register a new data principal and return the generated principal ID.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def register_data_category(
        self,
        category_name: str,
        description: str,
        performed_by: str,
    ) -> int:
        """Register a new data category and return the generated category ID.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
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
        """Register a processing purpose with category mappings and a retention policy.

        Returns the generated purpose ID. performed_by identifies the actor
        for activity logging.
        """

    # FR2 and FR3 — Consent management

    @abstractmethod
    def capture_consent(
        self,
        principal_id: int,
        purpose_id: int,
        expires_at: datetime,
        performed_by: str,
    ) -> int:
        """Capture consent for a principal and purpose while preserving prior history.

        Returns the generated consent ID. performed_by identifies the actor
        for activity logging.
        """

    @abstractmethod
    def withdraw_consent(
        self,
        principal_id: int,
        purpose_id: int,
        performed_by: str,
    ) -> int:
        """Withdraw active consent for a principal and purpose.

        Returns the affected consent ID. performed_by identifies the actor
        for activity logging.
        """

    @abstractmethod
    def check_processing_permission(
        self,
        principal_id: int,
        purpose_id: int,
        performed_by: str,
    ) -> bool:
        """Return True if processing is permitted; otherwise raise a business-rule exception.

        performed_by identifies the actor for activity logging.
        """

    # Personal data management

    @abstractmethod
    def record_personal_data(
        self,
        principal_id: int,
        purpose_id: int,
        category_id: int,
        data_value: str,
        performed_by: str,
    ) -> int:
        """Record personal data after verifying valid consent, returning the record ID.

        performed_by identifies the actor for activity logging.
        """

    # FR4 — Rights requests

    @abstractmethod
    def submit_rights_request(
        self,
        principal_id: int,
        request_type: str,
        performed_by: str,
    ) -> int:
        """Submit a data principal rights request and return the generated request ID.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def start_rights_request(
        self,
        request_id: int,
        performed_by: str,
    ) -> None:
        """Mark a rights request as in progress.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def complete_rights_request(
        self,
        request_id: int,
        performed_by: str,
    ) -> dict:
        """Complete a rights request and return the completion summary dictionary.

        Completing an access request returns the requested information.
        Completing an allowed erasure request removes personal values while
        preserving minimal tracking records. Escalation history is preserved
        when resolving an escalated request. performed_by identifies the actor
        for activity logging.
        """

    @abstractmethod
    def escalate_overdue_requests(
        self,
        performed_by: str,
    ) -> int:
        """Mark overdue rights requests as Escalated and return the count escalated.

        Escalated requests can subsequently be resolved with the escalation
        history preserved. performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def list_rights_requests(
        self,
        performed_by: str,
        principal_id: int | None = None,
    ) -> list[dict]:
        """List rights requests, optionally filtered by principal_id.

        performed_by identifies the actor for activity logging.
        """

    # Supporting display methods

    @abstractmethod
    def list_data_principals(
        self,
        performed_by: str,
    ) -> list[dict]:
        """Return registered data principals for display.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def list_processing_purposes(
        self,
        performed_by: str,
    ) -> list[dict]:
        """Return registered processing purposes for display.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def list_data_categories(
        self,
        performed_by: str,
    ) -> list[dict]:
        """Return registered data categories for display.

        performed_by identifies the actor for activity logging.
        """

    # FR5 and mandatory reports

    @abstractmethod
    def report_consent_rate(
        self,
        performed_by: str,
    ) -> list[dict]:
        """Return the consent rate report across processing purposes.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def report_requests_within_deadline(
        self,
        performed_by: str,
    ) -> list[dict]:
        """Return the report of rights requests handled within deadline.

        performed_by identifies the actor for activity logging.
        """

    @abstractmethod
    def report_past_retention(
        self,
        performed_by: str,
    ) -> list[dict]:
        """Return records past their retention period (serves both FR5 and R3).

        performed_by identifies the actor for activity logging.
        """

    # MongoDB activity log operations

    @abstractmethod
    def get_recent_activity_logs(
        self,
        limit: int = 20,
    ) -> list[dict]:
        """Return the most recent MongoDB activity log entries up to limit."""

    @abstractmethod
    def find_activity_logs_by_record_id(
        self,
        record_id: int,
    ) -> list[dict]:
        """Return MongoDB activity log entries associated with record_id."""

    @abstractmethod
    def find_activity_logs_by_date_range(
        self,
        start_at: datetime,
        end_at: datetime,
    ) -> list[dict]:
        """Return MongoDB activity log entries within the given date range."""

    @abstractmethod
    def count_activity_logs_by_operation(self) -> list[dict]:
        """Return MongoDB activity log counts grouped by operation."""
