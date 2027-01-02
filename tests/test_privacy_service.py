from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest
from unittest.mock import MagicMock, patch

import pyodbc

from dao.privacy_service_impl import PrivacyServiceImpl
from exception.privacy_exceptions import (
    ActivityLogException,
    ConsentNotPermittedException,
    ConsentWithdrawalException,
    DatabaseOperationException,
    InvalidInputException,
    InvalidRequestStatusException,
    LegalRetentionException,
    RecordNotFoundException,
    RequestDeadlineExceededException,
)

FIXED_NOW = datetime(2027, 1, 2, 12, 0, 0)
REQ_COLS = [
    ("request_id",),
    ("principal_id",),
    ("request_type",),
    ("request_status",),
    ("requested_at",),
    ("due_at",),
    ("completed_at",),
    ("rejected_at",),
    ("escalated_at",),
    ("rejection_reason",),
]


def _make_request_row(
    request_id: int,
    principal_id: int,
    request_type: str,
    request_status: str,
    due_at: datetime,
    escalated_at: datetime | None = None,
    rejection_reason: str | None = None,
) -> tuple:
    """Build a mock rights_request row matching REQ_COLS."""
    return (
        request_id,
        principal_id,
        request_type,
        request_status,
        due_at - timedelta(days=30),
        due_at,
        None,
        None,
        escalated_at,
        rejection_reason,
    )


class TestPrivacyService(unittest.TestCase):
    """Unit tests for PrivacyServiceImpl using mocked SQL and MongoDB dependencies."""

    def setUp(self) -> None:
        self.service = PrivacyServiceImpl()
        self.conn = MagicMock()
        self.cursor = MagicMock()
        self.conn.cursor.return_value = self.cursor

        self.conn_patcher = patch(
            "dao.privacy_service_impl.DBConnUtil.get_connection",
            return_value=self.conn,
        )
        self.log_patcher = patch.object(
            self.service._activity_log_dao,
            "log_activity",
            return_value="mock-log-id",
        )
        self.now_patcher = patch.object(
            self.service,
            "_utc_now",
            return_value=FIXED_NOW,
        )

        self.mock_get_conn = self.conn_patcher.start()
        self.mock_log = self.log_patcher.start()
        self.now_patcher.start()

    def tearDown(self) -> None:
        self.now_patcher.stop()
        self.log_patcher.stop()
        self.conn_patcher.stop()
        PrivacyServiceImpl.connection = None

    # TC01 — BR1: Processing permission

    def test_tc01_active_unexpired_consent_allows_processing(self) -> None:
        self.cursor.fetchone.side_effect = [(1, None), (2,), (101,)]

        permitted = self.service.check_processing_permission(1, 2, "PrivacyOfficer")

        self.assertTrue(permitted)
        consent_sql, params = self.cursor.execute.call_args.args
        self.assertIn("consent_status = 'Active'", consent_sql)
        self.assertIn("withdrawn_at IS NULL", consent_sql)
        self.assertEqual(params, (1, 2, FIXED_NOW, FIXED_NOW))
        self.cursor.close.assert_called_once()
        self.conn.close.assert_called_once()
        self.assertIsNone(PrivacyServiceImpl.connection)

    def test_tc01_expired_consent_rejects_processing(self) -> None:
        self.cursor.fetchone.side_effect = [(1, None), (2,), None]

        with self.assertRaises(ConsentNotPermittedException):
            self.service.check_processing_permission(1, 2, "PrivacyOfficer")

        consent_sql, params = self.cursor.execute.call_args.args
        self.assertIn("expires_at > ?", consent_sql)
        self.assertEqual(params[3], FIXED_NOW)
        self.conn.close.assert_called_once()

    def test_tc01_withdrawn_or_missing_consent_rejects_processing(self) -> None:
        self.cursor.fetchone.side_effect = [(1, None), (2,), None]

        with self.assertRaises(ConsentNotPermittedException):
            self.service.check_processing_permission(1, 2, "PrivacyOfficer")

        self.conn.rollback.assert_called_once()
        self.conn.commit.assert_not_called()
        self.mock_log.assert_not_called()

    def test_tc01_consent_for_different_purpose_does_not_authorize(self) -> None:
        def execute_by_purpose(sql: str, params: tuple = ()) -> None:
            if "FROM data_principal" in sql:
                self.cursor.fetchone.return_value = (1, None)
            elif "FROM processing_purpose" in sql:
                self.cursor.fetchone.return_value = (params[0],)
            elif "FROM consent_record" in sql:
                # Only purpose_id=1 has active consent; purpose_id=2 does not.
                self.cursor.fetchone.return_value = (101,) if params[1] == 1 else None

        self.cursor.execute.side_effect = execute_by_purpose

        self.assertTrue(self.service.check_processing_permission(1, 1, "PrivacyOfficer"))
        with self.assertRaises(ConsentNotPermittedException):
            self.service.check_processing_permission(1, 2, "PrivacyOfficer")

    # TC02 — BR2: Consent withdrawal

    def test_tc02_withdraw_consent_updates_status_timestamp_and_commits(self) -> None:
        self.cursor.fetchone.side_effect = [(1, None), (2,), (55,)]
        self.cursor.rowcount = 1

        consent_id = self.service.withdraw_consent(1, 2, "Customer:1")

        self.assertEqual(consent_id, 55)
        update_sql, params = self.cursor.execute.call_args.args
        self.assertIn("SET consent_status = 'Withdrawn'", update_sql)
        self.assertIn("withdrawn_at = ?", update_sql)
        self.assertEqual(params, (FIXED_NOW, 55))
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()
        self.mock_log.assert_called_once()
        self.assertEqual(
            self.mock_log.call_args.kwargs["operation_name"], "withdraw_consent"
        )

    def test_tc02_withdraw_without_active_consent_raises_exception(self) -> None:
        self.cursor.fetchone.side_effect = [(1, None), (2,), None]

        with self.assertRaises(ConsentWithdrawalException):
            self.service.withdraw_consent(1, 2, "Customer:1")

        self.conn.rollback.assert_called_once()
        self.conn.commit.assert_not_called()

    def test_tc02_capture_consent_renewal_preserves_history(self) -> None:
        future_expiry = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)
        self.cursor.fetchone.side_effect = [(1, None), (2,), None, (77,)]

        new_consent_id = self.service.capture_consent(
            1, 2, future_expiry, "Customer:1"
        )

        self.assertEqual(new_consent_id, 77)
        executed_sql = [call.args[0] for call in self.cursor.execute.call_args_list]
        self.assertTrue(
            any("SET consent_status = 'Expired'" in sql for sql in executed_sql)
        )
        self.assertFalse(any("DELETE" in sql.upper() for sql in executed_sql))
        self.conn.commit.assert_called_once()

    # TC03 — BR3: Request deadline

    def test_tc03_start_rights_request_on_time_succeeds(self) -> None:
        self.cursor.description = REQ_COLS
        self.cursor.fetchall.return_value = [
            _make_request_row(10, 1, "Access", "Received", FIXED_NOW + timedelta(days=5))
        ]
        self.cursor.rowcount = 1

        self.service.start_rights_request(10, "PrivacyOfficer")

        update_sql, params = self.cursor.execute.call_args.args
        self.assertIn("SET request_status = 'InProgress'", update_sql)
        self.assertEqual(params, (10,))
        self.conn.commit.assert_called_once()
        self.mock_log.assert_called_once()

    def test_tc03_overdue_request_commits_escalation_before_raising(self) -> None:
        self.cursor.description = REQ_COLS
        self.cursor.fetchall.return_value = [
            _make_request_row(11, 1, "Access", "Received", FIXED_NOW - timedelta(minutes=1))
        ]
        self.cursor.rowcount = 1

        with self.assertRaises(RequestDeadlineExceededException):
            self.service.start_rights_request(11, "PrivacyOfficer")

        update_sql, params = self.cursor.execute.call_args.args
        self.assertIn("SET request_status = 'Escalated'", update_sql)
        self.assertIn("escalated_at = ?", update_sql)
        self.assertEqual(params, (FIXED_NOW, 11))
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()
        self.mock_log.assert_called_once()
        self.assertEqual(self.mock_log.call_args.kwargs["details"]["status"], "Escalated")

    def test_tc03_complete_escalated_request_preserves_escalation_history(self) -> None:
        escalated_at = FIXED_NOW - timedelta(days=1)

        def execute_access(sql: str, params: tuple = ()) -> None:
            if "FROM rights_request" in sql:
                self.cursor.description = REQ_COLS
                self.cursor.fetchall.return_value = [
                    _make_request_row(
                        12,
                        1,
                        "Access",
                        "Escalated",
                        FIXED_NOW - timedelta(days=2),
                        escalated_at=escalated_at,
                    )
                ]
            elif "FROM data_principal" in sql and "full_name" in sql:
                self.cursor.description = [
                    ("principal_id",),
                    ("full_name",),
                    ("email",),
                    ("registered_at",),
                    ("erased_at",),
                ]
                self.cursor.fetchall.return_value = [
                    (1, "Asha", "asha@example.com", FIXED_NOW - timedelta(days=100), None)
                ]
            elif "FROM data_principal" in sql:
                self.cursor.fetchone.return_value = (1, None)
            elif "FROM personal_data_record" in sql:
                self.cursor.description = [
                    ("record_id",),
                    ("principal_id",),
                    ("purpose_id",),
                    ("category_id",),
                    ("data_value",),
                    ("collected_at",),
                ]
                self.cursor.fetchall.return_value = [
                    (1, 1, 1, 1, "asha@example.com", FIXED_NOW - timedelta(days=20))
                ]
            elif "UPDATE rights_request" in sql:
                self.assertNotIn("escalated_at", sql.lower())
                self.cursor.rowcount = 1

        self.cursor.execute.side_effect = execute_access

        result = self.service.complete_rights_request(12, "PrivacyOfficer")

        self.assertEqual(result["request_status"], "Completed")
        self.assertEqual(len(result["personal_data_records"]), 1)
        self.conn.commit.assert_called_once()
        self.assertNotIn("asha@example.com", str(self.mock_log.call_args.kwargs["details"]))

    # TC04 — BR4: Legal retention

    def test_tc04_active_legal_retention_rejects_and_commits_without_erasing(self) -> None:
        def execute_legal(sql: str, params: tuple = ()) -> None:
            if "FROM rights_request" in sql:
                self.cursor.description = REQ_COLS
                self.cursor.fetchall.return_value = [
                    _make_request_row(
                        20, 1, "Erasure", "InProgress", FIXED_NOW + timedelta(days=10)
                    )
                ]
            elif "FROM data_principal" in sql:
                self.cursor.fetchone.return_value = (1, None)
            elif "INNER JOIN retention_policy" in sql:
                self.cursor.fetchall.return_value = [(2, 2)]
            elif "UPDATE rights_request" in sql:
                self.assertIn("request_status = 'Rejected'", sql)
                self.assertIn("rejection_reason = ?", sql)
                self.cursor.rowcount = 1
            elif "UPDATE personal_data_record" in sql or "UPDATE consent_record" in sql:
                self.fail("Must not erase data or withdraw consent under legal retention.")

        self.cursor.execute.side_effect = execute_legal

        with self.assertRaises(LegalRetentionException):
            self.service.complete_rights_request(20, "PrivacyOfficer")

        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()
        self.mock_log.assert_called_once()
        self.assertEqual(self.mock_log.call_args.kwargs["details"]["status"], "Rejected")

    def test_tc04_allowed_erasure_removes_values_and_withdraws_consent(self) -> None:
        updates_executed: list[str] = []

        def execute_erasure(sql: str, params: tuple = ()) -> None:
            if "FROM rights_request" in sql:
                self.cursor.description = REQ_COLS
                self.cursor.fetchall.return_value = [
                    _make_request_row(
                        21, 2, "Erasure", "InProgress", FIXED_NOW + timedelta(days=10)
                    )
                ]
            elif "FROM data_principal" in sql:
                self.cursor.fetchone.return_value = (2, None)
            elif "INNER JOIN retention_policy" in sql:
                self.cursor.fetchall.return_value = []
            elif "UPDATE personal_data_record" in sql:
                self.assertIn("data_value = NULL", sql)
                updates_executed.append("erase_data")
                self.cursor.rowcount = 2
            elif "SET consent_status = 'Expired'" in sql:
                updates_executed.append("expire_consent")
                self.cursor.rowcount = 1
            elif "SET consent_status = 'Withdrawn'" in sql:
                updates_executed.append("withdraw_consent")
                self.cursor.rowcount = 1
            elif "UPDATE data_principal" in sql:
                self.assertIn("full_name = NULL", sql)
                self.assertIn("email = NULL", sql)
                updates_executed.append("anonymize_principal")
                self.cursor.rowcount = 1
            elif "UPDATE rights_request" in sql:
                updates_executed.append("complete_request")
                self.cursor.rowcount = 1
            elif "DELETE" in sql.upper():
                self.fail("Physical DELETE is prohibited during erasure.")

        self.cursor.execute.side_effect = execute_erasure

        summary = self.service.complete_rights_request(21, "PrivacyOfficer")

        self.assertEqual(
            updates_executed,
            [
                "erase_data",
                "expire_consent",
                "withdraw_consent",
                "anonymize_principal",
                "complete_request",
            ],
        )
        self.assertEqual(summary["erased_personal_data_records"], 2)
        self.assertEqual(summary["expired_consents"], 1)
        self.assertEqual(summary["withdrawn_consents"], 1)
        self.assertEqual(summary["principal_erased"], 1)
        self.conn.commit.assert_called_once()

    def test_tc04_erasure_failure_rolls_back_all_sql_changes(self) -> None:
        def execute_fail(sql: str, params: tuple = ()) -> None:
            if "FROM rights_request" in sql:
                self.cursor.description = REQ_COLS
                self.cursor.fetchall.return_value = [
                    _make_request_row(
                        22, 2, "Erasure", "InProgress", FIXED_NOW + timedelta(days=10)
                    )
                ]
            elif "FROM data_principal" in sql:
                self.cursor.fetchone.return_value = (2, None)
            elif "INNER JOIN retention_policy" in sql:
                self.cursor.fetchall.return_value = []
            elif "UPDATE data_principal" in sql:
                raise pyodbc.ProgrammingError("42000", "Simulated SQL update failure")
            else:
                self.cursor.rowcount = 1

        self.cursor.execute.side_effect = execute_fail

        with self.assertRaises(DatabaseOperationException):
            self.service.complete_rights_request(22, "PrivacyOfficer")

        self.conn.rollback.assert_called_once()
        self.conn.commit.assert_not_called()
        self.conn.close.assert_called_once()
        self.assertIsNone(PrivacyServiceImpl.connection)

    # TC05 — Lifecycle transitions and date/duration calculations

    def test_tc05_invalid_lifecycle_transitions_raise_status_exception(self) -> None:
        for status in ("Completed", "Rejected", "Received"):
            self.cursor.reset_mock()
            self.conn.reset_mock()

            def execute_status(sql: str, params: tuple = (), current: str = status) -> None:
                if "FROM rights_request" in sql:
                    self.cursor.description = REQ_COLS
                    self.cursor.fetchall.return_value = [
                        _make_request_row(
                            30, 1, "Access", current, FIXED_NOW + timedelta(days=5)
                        )
                    ]
                elif "FROM data_principal" in sql:
                    self.cursor.fetchone.return_value = (1, None)

            self.cursor.execute.side_effect = execute_status

            with self.assertRaises(InvalidRequestStatusException):
                self.service.complete_rights_request(30, "PrivacyOfficer")

            self.conn.rollback.assert_called_once()

    def test_tc05_deadline_equality_boundary_is_on_time(self) -> None:
        self.cursor.description = REQ_COLS
        self.cursor.fetchall.return_value = [
            _make_request_row(31, 1, "Access", "Received", FIXED_NOW)
        ]
        self.cursor.rowcount = 1

        # Exact equality (due_at == FIXED_NOW) must succeed, not escalate.
        self.service.start_rights_request(31, "PrivacyOfficer")

        update_sql = self.cursor.execute.call_args.args[0]
        self.assertIn("SET request_status = 'InProgress'", update_sql)
        self.conn.commit.assert_called_once()

    def test_tc05_submit_rights_request_does_not_insert_due_at(self) -> None:
        self.cursor.fetchone.side_effect = [(1, None), (99,)]

        request_id = self.service.submit_rights_request(1, "Access", "Customer:1")

        self.assertEqual(request_id, 99)
        insert_sql, params = self.cursor.execute.call_args.args
        self.assertNotIn("due_at", insert_sql.lower())
        self.assertEqual(params, (1, "Access", FIXED_NOW))
        self.conn.commit.assert_called_once()

    def test_tc05_legal_retention_query_uses_dateadd_for_distinct_scenarios(self) -> None:
        scenarios = [
            (datetime(2027, 1, 2, 12, 0, 0), True),   # within 365-day legal retention
            (datetime(2028, 6, 1, 12, 0, 0), False),  # beyond 365-day legal retention
        ]
        for check_now, expect_blocked in scenarios:
            self.cursor.reset_mock()
            self.conn.reset_mock()
            captured_queries: list[tuple[str, tuple]] = []

            def execute_scenario(
                sql: str,
                params: tuple = (),
                blocked: bool = expect_blocked,
            ) -> None:
                captured_queries.append((sql, params))
                if "FROM rights_request" in sql:
                    self.cursor.description = REQ_COLS
                    self.cursor.fetchall.return_value = [
                        _make_request_row(
                            40, 1, "Erasure", "InProgress", check_now + timedelta(days=10)
                        )
                    ]
                elif "FROM data_principal" in sql:
                    self.cursor.fetchone.return_value = (1, None)
                elif "INNER JOIN retention_policy" in sql:
                    self.cursor.fetchall.return_value = [(2, 2)] if blocked else []
                else:
                    self.cursor.rowcount = 1

            self.cursor.execute.side_effect = execute_scenario

            with patch.object(self.service, "_utc_now", return_value=check_now):
                if expect_blocked:
                    with self.assertRaises(LegalRetentionException):
                        self.service.complete_rights_request(40, "PrivacyOfficer")
                else:
                    result = self.service.complete_rights_request(40, "PrivacyOfficer")
                    self.assertEqual(result["request_status"], "Completed")

            retention_queries = [
                q for q in captured_queries if "INNER JOIN retention_policy" in q[0]
            ]
            self.assertEqual(len(retention_queries), 1)
            sql_text, sql_params = retention_queries[0]
            self.assertIn("DATEADD(DAY, rp.retention_days, pdr.collected_at) > ?", sql_text)
            self.assertEqual(sql_params, (1, check_now))

    # TC06 — Reports (mocked sample_data.sql outputs + SQL verification)

    def test_tc06_report_consent_rate_returns_five_sample_purposes_and_cleans_up(self) -> None:
        self.cursor.description = [
            ("purpose_id",),
            ("purpose_name",),
            ("valid_consent_count",),
            ("total_principals",),
            ("consent_rate_percentage",),
        ]
        self.cursor.fetchall.return_value = [
            (1, "Marketing", 2, 5, Decimal("40.00")),
            (2, "Billing", 2, 5, Decimal("40.00")),
            (3, "Customer Support", 2, 5, Decimal("40.00")),
            (4, "Order Fulfilment", 1, 5, Decimal("20.00")),
            (5, "Account Management", 2, 5, Decimal("40.00")),
        ]

        rows = self.service.report_consent_rate("PrivacyOfficer")

        rates = [row["consent_rate_percentage"] for row in rows]
        self.assertEqual(
            rates,
            [
                Decimal("40.00"),
                Decimal("40.00"),
                Decimal("40.00"),
                Decimal("20.00"),
                Decimal("40.00"),
            ],
        )
        sql_text = self.cursor.execute.call_args.args[0]
        self.assertIn("NULLIF(t.total_principals, 0)", sql_text)
        self.assertIn("COUNT(DISTINCT dp.principal_id)", sql_text)
        self.conn.commit.assert_not_called()
        self.cursor.close.assert_called_once()
        self.conn.close.assert_called_once()
        self.assertIsNone(self.mock_log.call_args.kwargs["record_id"])
        self.assertEqual(self.mock_log.call_args.kwargs["details"]["count"], 5)

    def test_tc06_report_requests_within_deadline_returns_five_on_time_requests(self) -> None:
        self.cursor.description = [
            ("request_id",),
            ("principal_id",),
            ("request_type",),
            ("requested_at",),
            ("due_at",),
            ("completed_at",),
            ("request_status",),
        ]
        self.cursor.fetchall.return_value = [
            (1, 1, "Access", FIXED_NOW - timedelta(days=20), FIXED_NOW + timedelta(days=10), FIXED_NOW - timedelta(days=15), "Completed"),
            (4, 2, "Access", FIXED_NOW - timedelta(days=45), FIXED_NOW - timedelta(days=15), FIXED_NOW - timedelta(days=20), "Completed"),
            (9, 3, "Access", FIXED_NOW - timedelta(days=8), FIXED_NOW + timedelta(days=22), FIXED_NOW - timedelta(days=6), "Completed"),
            (10, 4, "Access", FIXED_NOW - timedelta(days=20), FIXED_NOW + timedelta(days=10), FIXED_NOW - timedelta(days=18), "Completed"),
            (13, 5, "Access", FIXED_NOW - timedelta(days=20), FIXED_NOW + timedelta(days=10), FIXED_NOW - timedelta(days=12), "Completed"),
        ]

        rows = self.service.report_requests_within_deadline("PrivacyOfficer")

        self.assertEqual([row["request_id"] for row in rows], [1, 4, 9, 10, 13])
        sql_text = self.cursor.execute.call_args.args[0]
        self.assertIn("WHERE request_status = 'Completed'", sql_text)
        self.assertIn("completed_at <= due_at", sql_text)
        self.cursor.close.assert_called_once()
        self.conn.close.assert_called_once()

    def test_tc06_report_past_retention_returns_five_overdue_records(self) -> None:
        self.cursor.description = [
            ("record_id",),
            ("principal_id",),
            ("purpose_name",),
            ("category_name",),
            ("collected_at",),
            ("retention_days",),
            ("retention_end_at",),
            ("is_legal_retention",),
        ]
        self.cursor.fetchall.return_value = [
            (12, 4, "Order Fulfilment", "Address Information", FIXED_NOW - timedelta(days=240), 180, FIXED_NOW - timedelta(days=60), False),
            (6, 2, "Account Management", "Identity Information", FIXED_NOW - timedelta(days=390), 365, FIXED_NOW - timedelta(days=25), False),
            (8, 3, "Billing", "Financial Information", FIXED_NOW - timedelta(days=390), 365, FIXED_NOW - timedelta(days=25), True),
            (7, 3, "Marketing", "Contact Information", FIXED_NOW - timedelta(days=110), 90, FIXED_NOW - timedelta(days=20), False),
            (10, 4, "Marketing", "Contact Information", FIXED_NOW - timedelta(days=110), 90, FIXED_NOW - timedelta(days=20), False),
        ]

        rows = self.service.report_past_retention("PrivacyOfficer")

        self.assertEqual([row["record_id"] for row in rows], [12, 6, 8, 7, 10])
        sql_text = self.cursor.execute.call_args.args[0]
        self.assertIn("FROM vw_past_retention_records", sql_text)
        self.assertIn("ORDER BY retention_end_at", sql_text)
        self.cursor.close.assert_called_once()
        self.conn.close.assert_called_once()

    # TC07 — Record not found

    def test_tc07_nonexistent_principal_raises_record_not_found(self) -> None:
        self.cursor.fetchone.return_value = None

        with self.assertRaises(RecordNotFoundException):
            self.service.check_processing_permission(999, 1, "PrivacyOfficer")

        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()

    def test_tc07_nonexistent_request_raises_record_not_found(self) -> None:
        self.cursor.description = REQ_COLS
        self.cursor.fetchall.return_value = []

        with self.assertRaises(RecordNotFoundException):
            self.service.start_rights_request(999, "PrivacyOfficer")

        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()

    # TC08 — Service-level invalid input validation

    def test_tc08_service_rejects_blank_input_and_invalid_ids(self) -> None:
        with self.assertRaises(InvalidInputException):
            self.service.register_data_principal("   ", "asha@example.com", "PrivacyOfficer")
        with self.assertRaises(InvalidInputException):
            self.service.check_processing_permission(0, 1, "PrivacyOfficer")
        with self.assertRaises(InvalidInputException):
            self.service.submit_rights_request(-1, "Access", "PrivacyOfficer")

        self.mock_get_conn.assert_not_called()

    # Partial MongoDB activity logging failure after SQL commit

    def test_batch_escalation_partial_log_failure_reports_without_rollback(self) -> None:
        self.cursor.fetchall.return_value = [(10,), (20,), (30,)]
        mongo_failure = ActivityLogException("Simulated MongoDB failure on ID 20")

        def log_side_effect(**kwargs) -> str:
            if kwargs.get("record_id") == 20:
                raise mongo_failure
            return "mock-log-id"

        self.mock_log.side_effect = log_side_effect

        with self.assertRaises(ActivityLogException) as ctx:
            self.service.escalate_overdue_requests("PrivacyOfficer")

        self.assertIs(ctx.exception.__cause__, mongo_failure)
        message = str(ctx.exception)
        self.assertIn("remain saved", message)
        self.assertIn("[10, 30]", message)
        self.assertIn("[20]", message)
        self.assertEqual(
            [call.kwargs["record_id"] for call in self.mock_log.call_args_list],
            [10, 20, 30],
        )
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()


if __name__ == "__main__":
    unittest.main()
