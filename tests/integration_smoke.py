import configparser
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import tempfile
import uuid

import pyodbc

from dao.privacy_service_impl import PrivacyServiceImpl
from exception.privacy_exceptions import (
    ConsentNotPermittedException,
    LegalRetentionException,
    RecordNotFoundException,
    RequestDeadlineExceededException,
)
from util.db_conn_util import DBConnUtil
from util.db_property_util import DBPropertyUtil
from util.mongo_conn_util import MongoConnUtil

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_DB_NAME = "Data_Privacy_and_Consent_Management_System"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
ACTOR = "smoke_test_runner"


def _create_temp_config(
    sql_db_name: str,
    mongo_db_name: str,
) -> Path:
    """Create a temporary config.ini copy with isolated test database names."""
    source = DBPropertyUtil.read_config()
    temp_parser = configparser.ConfigParser(interpolation=None)
    for section in source.sections():
        temp_parser.add_section(section)
        for key, value in source.items(section):
            temp_parser.set(section, key, value)

    temp_parser.set("sqlserver", "database", sql_db_name)
    temp_parser.set("mongodb", "database", mongo_db_name)

    fd, temp_path = tempfile.mkstemp(prefix="privacy_smoke_", suffix=".ini")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        temp_parser.write(handle)
    return Path(temp_path)


def _split_go_batches(sql_text: str) -> list[str]:
    """Split a T-SQL script into executable batches on standalone GO lines."""
    batches = re.split(r"^\s*GO\s*$", sql_text, flags=re.MULTILINE | re.IGNORECASE)
    return [batch.strip() for batch in batches if batch.strip()]


def _initialize_isolated_sql_db(
    sql_db_name: str,
    temp_config_path: Path,
) -> None:
    """Create the isolated SQL Server database and apply sql/schema.sql."""
    if sql_db_name == ORIGINAL_DB_NAME or not sql_db_name.startswith(
        "Data_Privacy_Smoke_"
    ):
        raise RuntimeError(f"Unsafe test SQL database name: {sql_db_name}")

    base_sql_cfg = DBPropertyUtil.get_sqlserver_config()
    master_conn_str = (
        f"DRIVER={{{base_sql_cfg['driver']}}};"
        f"SERVER={base_sql_cfg['server']};"
        "DATABASE=master;"
        f"Trusted_Connection={base_sql_cfg['trusted_connection']};"
        f"Encrypt={base_sql_cfg['encrypt']};"
        f"TrustServerCertificate={base_sql_cfg['trust_server_certificate']};"
    )

    schema_text = SCHEMA_PATH.read_text(encoding="utf-8")
    if ORIGINAL_DB_NAME not in schema_text:
        raise RuntimeError("Original database name not found in sql/schema.sql")

    isolated_schema_text = schema_text.replace(ORIGINAL_DB_NAME, sql_db_name)
    if ORIGINAL_DB_NAME in isolated_schema_text:
        raise RuntimeError("Original database name remained after substitution")

    batches = _split_go_batches(isolated_schema_text)
    create_batches = [
        batch for batch in batches if batch.upper().startswith("CREATE DATABASE")
    ]
    schema_batches = [
        batch
        for batch in batches
        if not batch.upper().startswith("CREATE DATABASE")
        and not batch.upper().startswith("USE ")
    ]

    if len(create_batches) != 1:
        raise RuntimeError(
            f"Expected exactly 1 CREATE DATABASE batch, found {len(create_batches)}"
        )

    master_conn = pyodbc.connect(master_conn_str, autocommit=True, timeout=5)
    master_cursor = None
    try:
        master_cursor = master_conn.cursor()
        master_cursor.execute(create_batches[0])
    finally:
        if master_cursor is not None:
            master_cursor.close()
        master_conn.close()

    test_conn = DBConnUtil.get_connection(temp_config_path)
    test_cursor = None
    try:
        test_cursor = test_conn.cursor()
        for batch in schema_batches:
            test_cursor.execute(batch)
        test_conn.commit()
    except Exception:
        test_conn.rollback()
        raise
    finally:
        if test_cursor is not None:
            test_cursor.close()
        test_conn.close()


def _query_all(temp_config_path: Path, sql: str, params: tuple = ()) -> list[tuple]:
    """Run a read-only parameterized query against the isolated test database."""
    conn = DBConnUtil.get_connection(temp_config_path)
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        return [tuple(row) for row in cursor.fetchall()]
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def _execute_update(
    temp_config_path: Path,
    sql: str,
    params: tuple = (),
) -> int:
    """Run a single parameterized update ONLY against the isolated test database."""
    conn = DBConnUtil.get_connection(temp_config_path)
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        affected = cursor.rowcount
        conn.commit()
        return affected
    except Exception:
        conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        conn.close()


def run_smoke_tests() -> None:
    """Execute live isolated integration smoke tests against SQL Server and MongoDB."""
    start_window = datetime.now(timezone.utc) - timedelta(seconds=2)
    suffix = uuid.uuid4().hex
    sql_db_name = f"Data_Privacy_Smoke_{suffix}"
    mongo_db_name = f"data_privacy_smoke_{suffix}"

    orig_sql_db = DBPropertyUtil.get_sqlserver_config()["database"]
    orig_mongo_db = DBPropertyUtil.get_mongodb_config()["database"]
    assert sql_db_name != orig_sql_db
    assert mongo_db_name != orig_mongo_db

    temp_config_path = _create_temp_config(sql_db_name, mongo_db_name)
    print(f"SQL Server test database: {sql_db_name}")
    print(f"MongoDB test database:    {mongo_db_name}")

    try:
        _initialize_isolated_sql_db(sql_db_name, temp_config_path)
        service = PrivacyServiceImpl(temp_config_path)

        # Scenario 1: Register principals, category, and two processing purposes
        p1_name, p1_email = "Elena Vance", "elena.smoke@example.test"
        p2_name, p2_email = "Marcus Cole", "marcus.smoke@example.test"
        p1_id = service.register_data_principal(p1_name, p1_email, ACTOR)
        p2_id = service.register_data_principal(p2_name, p2_email, ACTOR)
        cat_id = service.register_data_category(
            "Contact Details",
            "Fictional contact data for smoke testing.",
            ACTOR,
        )
        marketing_id = service.register_processing_purpose(
            "Marketing",
            "Promotional outreach (non-legal retention).",
            [cat_id],
            30,
            False,
            None,
            ACTOR,
        )
        billing_id = service.register_processing_purpose(
            "Billing",
            "Invoice retention (legal requirement).",
            [cat_id],
            365,
            True,
            "Statutory tax record retention",
            ACTOR,
        )

        mappings = _query_all(
            temp_config_path,
            "SELECT purpose_id, category_id FROM purpose_data_category ORDER BY purpose_id",
        )
        assert (marketing_id, cat_id) in mappings
        assert (billing_id, cat_id) in mappings

        policies = _query_all(
            temp_config_path,
            "SELECT purpose_id, retention_days, is_legal_retention FROM retention_policy ORDER BY purpose_id",
        )
        policy_map = {row[0]: (row[1], bool(row[2])) for row in policies}
        assert policy_map[marketing_id] == (30, False)
        assert policy_map[billing_id] == (365, True)
        print("PASS Scenario 1: Registration, category mappings, and retention policies verified.")

        # Scenario 2: BR1 and BR2 — consent capture, permission, record, withdrawal, renewal
        future_expiry = datetime.now(timezone.utc) + timedelta(days=60)
        p1_phone_value = "SMOKE-PHONE-1111"

        first_consent_id = service.capture_consent(p1_id, marketing_id, future_expiry, ACTOR)
        assert service.check_processing_permission(p1_id, marketing_id, ACTOR) is True
        p1_marketing_record_id = service.record_personal_data(
            p1_id, marketing_id, cat_id, p1_phone_value, ACTOR
        )
        assert p1_marketing_record_id > 0

        withdrawn_id = service.withdraw_consent(p1_id, marketing_id, ACTOR)
        assert withdrawn_id == first_consent_id

        try:
            service.check_processing_permission(p1_id, marketing_id, ACTOR)
            raise AssertionError("Expected ConsentNotPermittedException after withdrawal")
        except ConsentNotPermittedException:
            pass

        renewed_consent_id = service.capture_consent(p1_id, marketing_id, future_expiry, ACTOR)
        assert renewed_consent_id != withdrawn_id
        consent_rows = _query_all(
            temp_config_path,
            """
            SELECT consent_id, consent_status, withdrawn_at
            FROM consent_record
            WHERE principal_id = ? AND purpose_id = ?
            ORDER BY consent_id
            """,
            (p1_id, marketing_id),
        )
        assert len(consent_rows) == 2
        assert consent_rows[0][0] == withdrawn_id and consent_rows[0][1] == "Withdrawn"
        assert consent_rows[0][2] is not None
        assert consent_rows[1][0] == renewed_consent_id and consent_rows[1][1] == "Active"
        assert consent_rows[1][2] is None
        print("PASS Scenario 2: BR1/BR2 consent lifecycle and history preservation verified.")

        # Scenario 3: BR4 — Refused erasure due to active legal retention
        p1_billing_value = "SMOKE-INVOICE-2222"
        service.capture_consent(p1_id, billing_id, future_expiry, ACTOR)
        p1_billing_record_id = service.record_personal_data(
            p1_id, billing_id, cat_id, p1_billing_value, ACTOR
        )
        refused_req_id = service.submit_rights_request(p1_id, "Erasure", ACTOR)
        service.start_rights_request(refused_req_id, ACTOR)

        try:
            service.complete_rights_request(refused_req_id, ACTOR)
            raise AssertionError("Expected LegalRetentionException for Billing retention")
        except LegalRetentionException:
            pass

        refused_row = _query_all(
            temp_config_path,
            """
            SELECT request_status, rejected_at, rejection_reason
            FROM rights_request
            WHERE request_id = ?
            """,
            (refused_req_id,),
        )[0]
        assert refused_row[0] == "Rejected"
        assert refused_row[1] is not None
        assert refused_row[2] and len(refused_row[2].strip()) > 0

        billing_data_row = _query_all(
            temp_config_path,
            "SELECT data_value, erased_at FROM personal_data_record WHERE record_id = ?",
            (p1_billing_record_id,),
        )[0]
        assert billing_data_row[0] == p1_billing_value
        assert billing_data_row[1] is None
        print("PASS Scenario 3: BR4 refused erasure persisted rejection and preserved data.")

        # Scenario 4: Allowed erasure for second principal
        p2_alt_value = "SMOKE-ALT-CONTACT-3333"
        p2_consent_id = service.capture_consent(p2_id, marketing_id, future_expiry, ACTOR)
        p2_record_id = service.record_personal_data(
            p2_id, marketing_id, cat_id, p2_alt_value, ACTOR
        )
        erasure_req_id = service.submit_rights_request(p2_id, "Erasure", ACTOR)
        service.start_rights_request(erasure_req_id, ACTOR)
        erasure_result = service.complete_rights_request(erasure_req_id, ACTOR)
        assert erasure_result["request_status"] == "Completed"
        assert erasure_result["erased_personal_data_records"] == 1
        assert erasure_result["withdrawn_consents"] == 1
        assert erasure_result["principal_erased"] == 1

        p2_record_row = _query_all(
            temp_config_path,
            "SELECT data_value, erased_at FROM personal_data_record WHERE record_id = ?",
            (p2_record_id,),
        )[0]
        assert p2_record_row[0] is None and p2_record_row[1] is not None

        p2_consent_row = _query_all(
            temp_config_path,
            "SELECT consent_status, withdrawn_at FROM consent_record WHERE consent_id = ?",
            (p2_consent_id,),
        )[0]
        assert p2_consent_row[0] == "Withdrawn" and p2_consent_row[1] is not None

        p2_principal_row = _query_all(
            temp_config_path,
            "SELECT full_name, email, erased_at FROM data_principal WHERE principal_id = ?",
            (p2_id,),
        )[0]
        assert p2_principal_row[0] is None
        assert p2_principal_row[1] is None
        assert p2_principal_row[2] is not None
        print("PASS Scenario 4: Allowed erasure anonymized identifiers, cleared values, and withdrew consent.")

        # Scenario 5: BR3 — Overdue escalation and resolution preserving escalation history
        access_req_id = service.submit_rights_request(p1_id, "Access", ACTOR)
        past_requested_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=31)
        affected = _execute_update(
            temp_config_path,
            "UPDATE rights_request SET requested_at = ? WHERE request_id = ?",
            (past_requested_at, access_req_id),
        )
        assert affected == 1

        try:
            service.start_rights_request(access_req_id, ACTOR)
            raise AssertionError("Expected RequestDeadlineExceededException for overdue request")
        except RequestDeadlineExceededException:
            pass

        esc_row = _query_all(
            temp_config_path,
            "SELECT request_status, escalated_at FROM rights_request WHERE request_id = ?",
            (access_req_id,),
        )[0]
        assert esc_row[0] == "Escalated" and esc_row[1] is not None
        original_escalated_at = esc_row[1]

        access_result = service.complete_rights_request(access_req_id, ACTOR)
        assert access_result["request_status"] == "Completed"
        assert access_result["request_type"] == "Access"
        assert len(access_result["personal_data_records"]) == 2

        resolved_row = _query_all(
            temp_config_path,
            "SELECT request_status, completed_at, escalated_at FROM rights_request WHERE request_id = ?",
            (access_req_id,),
        )[0]
        assert resolved_row[0] == "Completed"
        assert resolved_row[1] is not None
        assert resolved_row[2] == original_escalated_at
        print("PASS Scenario 5: BR3 escalation committed and preserved after Access completion.")

        # Scenario 6: Multi-table transaction rollback on invalid category ID
        before_counts = (
            _query_all(temp_config_path, "SELECT COUNT(*) FROM processing_purpose")[0][0],
            _query_all(temp_config_path, "SELECT COUNT(*) FROM purpose_data_category")[0][0],
            _query_all(temp_config_path, "SELECT COUNT(*) FROM retention_policy")[0][0],
        )
        try:
            service.register_processing_purpose(
                "InvalidRollbackPurpose",
                "Should never persist.",
                [999999],
                15,
                False,
                None,
                ACTOR,
            )
            raise AssertionError("Expected RecordNotFoundException for invalid category ID")
        except RecordNotFoundException:
            pass

        after_counts = (
            _query_all(temp_config_path, "SELECT COUNT(*) FROM processing_purpose")[0][0],
            _query_all(temp_config_path, "SELECT COUNT(*) FROM purpose_data_category")[0][0],
            _query_all(temp_config_path, "SELECT COUNT(*) FROM retention_policy")[0][0],
        )
        assert before_counts == after_counts
        ghost = _query_all(
            temp_config_path,
            "SELECT purpose_id FROM processing_purpose WHERE purpose_name = ?",
            ("InvalidRollbackPurpose",),
        )
        assert ghost == []
        print("PASS Scenario 6: Multi-table transaction integrity and rollback verified.")

        # Scenario 7: MongoDB activity log verification
        end_window = datetime.now(timezone.utc) + timedelta(seconds=5)
        recent_logs = service.get_recent_activity_logs(limit=100)
        assert len(recent_logs) > 0

        record_logs = service.find_activity_logs_by_record_id(p1_id)
        assert len(record_logs) >= 1

        range_logs = service.find_activity_logs_by_date_range(start_window, end_window)
        assert len(range_logs) == len(recent_logs)

        op_counts = service.count_activity_logs_by_operation()
        assert len(op_counts) > 0
        ops_present = {item["operation_name"] for item in op_counts}
        for expected_op in (
            "register_data_principal",
            "register_processing_purpose",
            "capture_consent",
            "withdraw_consent",
            "record_personal_data",
            "complete_rights_request",
        ):
            assert expected_op in ops_present, f"Missing operation in logs: {expected_op}"

        serialized_logs = str(recent_logs)
        sensitive_samples = (
            p1_name,
            p1_email,
            p2_name,
            p2_email,
            p1_phone_value,
            p1_billing_value,
            p2_alt_value,
        )
        for sample in sensitive_samples:
            assert sample not in serialized_logs, f"Sensitive value leaked into logs: {sample}"

        mongo_client = MongoConnUtil.get_client(temp_config_path)
        try:
            collection = MongoConnUtil.get_collection(mongo_client, temp_config_path)
            total_log_count = collection.count_documents({})
        finally:
            mongo_client.close()

        assert total_log_count == len(recent_logs)
        print("PASS Scenario 7: MongoDB activity logs, queries, aggregation, and privacy checks verified.")
        print(f"Final activity-log count: {total_log_count}")
        print("ALL LIVE INTEGRATION SMOKE TESTS PASSED.")
    finally:
        if temp_config_path.exists():
            temp_config_path.unlink()


if __name__ == "__main__":
    run_smoke_tests()
