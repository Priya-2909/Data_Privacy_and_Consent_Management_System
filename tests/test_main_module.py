from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import MagicMock, patch

from dao.privacy_service import PrivacyService
from exception.privacy_exceptions import (
    ActivityLogException,
    ConsentNotPermittedException,
    LegalRetentionException,
    RecordNotFoundException,
)
from main.main_module import MainModule


class TestMainModule(unittest.TestCase):
    """Unit tests for MainModule input validation, error handling, and navigation."""

    def setUp(self) -> None:
        self.mock_service = MagicMock(spec=PrivacyService)

    def _run_menu(self, user_inputs: list[str]) -> str:
        output = io.StringIO()
        with patch("builtins.input", side_effect=user_inputs), redirect_stdout(output):
            MainModule(service=self.mock_service).main()
        return output.getvalue()

    def test_tc08_invalid_menu_choices_do_not_crash(self) -> None:
        output = self._run_menu(["PrivacyOfficer", "abc", "99", "-1", "0"])

        self.assertIn("Menu choice must be an integer between 0 and 22.", output)
        self.assertIn("Menu choice must be between 0 and 22.", output)
        self.assertIn("Goodbye.", output)

    def test_tc08_blank_text_and_invalid_ids_rejected_before_service_call(self) -> None:
        output = self._run_menu(
            [
                "PrivacyOfficer",
                "1", "   ",
                "20", "0",
                "20", "-3",
                "19", "not-a-number",
                "0",
            ]
        )

        self.assertIn("Input cannot be empty.", output)
        self.assertIn("Value must be a positive integer.", output)
        self.assertIn("Please enter a valid positive integer or leave blank.", output)
        self.mock_service.register_data_principal.assert_not_called()
        self.mock_service.find_activity_logs_by_record_id.assert_not_called()
        self.mock_service.get_recent_activity_logs.assert_not_called()

    def test_tc08_invalid_datetime_and_reversed_date_range_rejected(self) -> None:
        output = self._run_menu(
            [
                "PrivacyOfficer",
                "7", "1", "2", "2027/06/01 12:00",
                "21", "2027-01-05 12:00", "2027-01-05 12:00",
                "21", "2027-01-06 12:00", "2027-01-05 12:00",
                "0",
            ]
        )

        self.assertIn("Invalid date format. Please use YYYY-MM-DD HH:MM (UTC).", output)
        self.assertIn("End date/time must be later than start date/time.", output)
        self.mock_service.capture_consent.assert_not_called()
        self.mock_service.find_activity_logs_by_date_range.assert_not_called()

    def test_tc08_invalid_category_list_yes_no_and_missing_legal_reason_rejected(self) -> None:
        output = self._run_menu(
            [
                "PrivacyOfficer",
                "3", "Marketing", "Desc", "1, 1",
                "3", "Marketing", "Desc", "1, 2", "30", "maybe",
                "3", "Billing", "Desc", "1", "365", "y", "   ",
                "0",
            ]
        )

        self.assertIn("Duplicate category ID '1' is not allowed.", output)
        self.assertIn("Please enter 'y' (yes) or 'n' (no).", output)
        self.assertIn("Input cannot be empty.", output)
        self.mock_service.register_processing_purpose.assert_not_called()

    def test_tc08_service_exceptions_display_friendly_messages_and_continue(self) -> None:
        self.mock_service.find_activity_logs_by_record_id.side_effect = (
            RecordNotFoundException("Record 404 not found.")
        )
        self.mock_service.check_processing_permission.side_effect = (
            ConsentNotPermittedException("No active consent.")
        )
        self.mock_service.complete_rights_request.side_effect = (
            LegalRetentionException("Blocked by legal retention.")
        )
        self.mock_service.escalate_overdue_requests.side_effect = (
            ActivityLogException("Committed SQL changes remain saved.")
        )
        self.mock_service.register_data_principal.return_value = 10

        output = self._run_menu(
            [
                "PrivacyOfficer",
                "20", "404",
                "9", "1", "2",
                "13", "5",
                "14",
                "1", "Asha", "asha@example.com",
                "0",
            ]
        )

        self.assertIn("[Not Found] Record 404 not found.", output)
        self.assertIn("[Consent Required] No active consent.", output)
        self.assertIn("[Legal Retention] Blocked by legal retention.", output)
        self.assertIn("[Activity Log Warning] Committed SQL changes remain saved.", output)
        self.assertIn("Success: Data principal registered with ID 10.", output)
        self.assertIn("Goodbye.", output)

    def test_tc08_exit_terminates_menu_cleanly_including_eof(self) -> None:
        normal_output = self._run_menu(["PrivacyOfficer", "0"])
        self.assertIn("Goodbye.", normal_output)

        eof_output = io.StringIO()
        with patch("builtins.input", side_effect=EOFError), redirect_stdout(eof_output):
            MainModule(service=self.mock_service).main()
        self.assertIn("Goodbye.", eof_output.getvalue())


if __name__ == "__main__":
    unittest.main()
