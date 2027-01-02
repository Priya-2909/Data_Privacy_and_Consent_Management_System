from datetime import datetime, timezone

from dao.privacy_service import PrivacyService
from dao.privacy_service_impl import PrivacyServiceImpl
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


class MainModule:
    """Menu-driven console application for the Data Privacy and Consent Management System."""

    _DATETIME_FORMAT = "%Y-%m-%d %H:%M"

    def __init__(self, service: PrivacyService | None = None) -> None:
        """Initialize the console module with an optional injected service."""
        self._service: PrivacyService = (
            service if service is not None else PrivacyServiceImpl()
        )
        self._actor: str = ""
        self._handlers = {
            1: self._handle_register_data_principal,
            2: self._handle_register_data_category,
            3: self._handle_register_processing_purpose,
            4: self._handle_list_data_principals,
            5: self._handle_list_processing_purposes,
            6: self._handle_list_data_categories,
            7: self._handle_capture_consent,
            8: self._handle_withdraw_consent,
            9: self._handle_check_processing_permission,
            10: self._handle_record_personal_data,
            11: self._handle_submit_rights_request,
            12: self._handle_start_rights_request,
            13: self._handle_complete_rights_request,
            14: self._handle_escalate_overdue_requests,
            15: self._handle_list_rights_requests,
            16: self._handle_report_consent_rate,
            17: self._handle_report_requests_within_deadline,
            18: self._handle_report_past_retention,
            19: self._handle_get_recent_activity_logs,
            20: self._handle_find_activity_logs_by_record_id,
            21: self._handle_find_activity_logs_by_date_range,
            22: self._handle_count_activity_logs_by_operation,
        }

    # Input helpers

    @staticmethod
    def _prompt_non_empty(prompt: str) -> str:
        """Read a non-empty trimmed string from standard input."""
        value = input(prompt).strip()
        if not value:
            raise ValueError("Input cannot be empty.")
        return value

    @staticmethod
    def _prompt_menu_choice(prompt: str) -> int:
        """Read an integer menu option between 0 and 22."""
        raw = input(prompt).strip()
        try:
            choice = int(raw)
        except ValueError as exc:
            raise ValueError(
                "Menu choice must be an integer between 0 and 22."
            ) from exc
        if choice < 0 or choice > 22:
            raise ValueError("Menu choice must be between 0 and 22.")
        return choice

    @staticmethod
    def _prompt_positive_int(prompt: str) -> int:
        """Read a positive integer from standard input."""
        raw = input(prompt).strip()
        if not raw:
            raise ValueError("Please enter a positive integer.")
        try:
            number = int(raw)
        except ValueError as exc:
            raise ValueError("Please enter a valid positive integer.") from exc
        if number <= 0:
            raise ValueError("Value must be a positive integer.")
        return number

    @staticmethod
    def _prompt_optional_positive_int(prompt: str) -> int | None:
        """Read a positive integer or return None when left blank."""
        raw = input(prompt).strip()
        if not raw:
            return None
        try:
            number = int(raw)
        except ValueError as exc:
            raise ValueError(
                "Please enter a valid positive integer or leave blank."
            ) from exc
        if number <= 0:
            raise ValueError("Value must be a positive integer.")
        return number

    @staticmethod
    def _prompt_int_list(prompt: str) -> list[int]:
        """Read a comma-separated list of distinct positive integers."""
        raw = input(prompt).strip()
        if not raw:
            raise ValueError("Please enter at least one positive category ID.")
        values: list[int] = []
        for part in raw.split(","):
            token = part.strip()
            if not token:
                raise ValueError("Category ID list cannot contain empty items.")
            try:
                number = int(token)
            except ValueError as exc:
                raise ValueError(
                    "Each category ID must be a valid positive integer."
                ) from exc
            if number <= 0:
                raise ValueError("Each category ID must be a positive integer.")
            if number in values:
                raise ValueError(
                    f"Duplicate category ID '{number}' is not allowed."
                )
            values.append(number)
        return values

    @classmethod
    def _prompt_request_type(cls, prompt: str) -> str:
        """Read and normalize a rights request type ('Access' or 'Erasure')."""
        raw = cls._prompt_non_empty(prompt).lower()
        if raw == "access":
            return "Access"
        if raw == "erasure":
            return "Erasure"
        raise ValueError("Request type must be 'Access' or 'Erasure'.")

    @staticmethod
    def _prompt_yes_no(prompt: str) -> bool:
        """Read a yes/no response and return a boolean."""
        raw = input(prompt).strip().lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        raise ValueError("Please enter 'y' (yes) or 'n' (no).")

    @classmethod
    def _prompt_utc_datetime(cls, prompt: str) -> datetime:
        """Parse a UTC datetime in YYYY-MM-DD HH:MM format."""
        raw = input(prompt).strip()
        if not raw:
            raise ValueError("Date and time cannot be empty.")
        try:
            parsed = datetime.strptime(raw, cls._DATETIME_FORMAT)
        except ValueError as exc:
            raise ValueError(
                "Invalid date format. Please use YYYY-MM-DD HH:MM (UTC)."
            ) from exc
        return parsed.replace(tzinfo=timezone.utc)

    @staticmethod
    def _format_value(value: object) -> str:
        """Format a single value cleanly for console display."""
        if value is None:
            return "-"
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        return str(value)

    @classmethod
    def _print_records(cls, title: str, records: list[dict], empty_message: str) -> None:
        """Display a list of dictionaries in a readable console format."""
        print(f"\n--- {title} ({len(records)} record(s)) ---")
        if not records:
            print(empty_message)
            return
        for index, record in enumerate(records, start=1):
            print(f"[{index}]")
            for key, value in record.items():
                print(f"  {key}: {cls._format_value(value)}")

    # Menu display

    @staticmethod
    def _display_menu() -> None:
        """Print the grouped console menu."""
        print("\n" + "=" * 60)
        print("MAIN MENU")
        print("=" * 60)
        print("Registration and reference data")
        print("  1. Register data principal")
        print("  2. Register data category")
        print("  3. Register processing purpose with categories and retention policy")
        print("  4. List data principals")
        print("  5. List processing purposes")
        print("  6. List data categories")
        print("\nConsent and personal data")
        print("  7. Capture consent")
        print("  8. Withdraw consent")
        print("  9. Check processing permission")
        print(" 10. Record personal data")
        print("\nRights request management")
        print(" 11. Submit rights request")
        print(" 12. Start rights request")
        print(" 13. Complete rights request")
        print(" 14. Escalate overdue requests")
        print(" 15. List rights requests")
        print("\nReports")
        print(" 16. R1 - Consent rate per purpose")
        print(" 17. R2 - Requests completed within the deadline")
        print(" 18. R3 - Records past their retention period")
        print("\nMongoDB activity logs")
        print(" 19. View recent activity logs")
        print(" 20. Search activity logs by record ID")
        print(" 21. Search activity logs by date range")
        print(" 22. Count activities by operation type")
        print("\n  0. Exit")
        print("=" * 60)

    # Registration and reference data handlers

    def _handle_register_data_principal(self) -> None:
        full_name = self._prompt_non_empty("Enter full name: ")
        email = self._prompt_non_empty("Enter email address: ")
        principal_id = self._service.register_data_principal(
            full_name, email, self._actor
        )
        print(f"Success: Data principal registered with ID {principal_id}.")

    def _handle_register_data_category(self) -> None:
        category_name = self._prompt_non_empty("Enter category name: ")
        description = self._prompt_non_empty("Enter category description: ")
        category_id = self._service.register_data_category(
            category_name, description, self._actor
        )
        print(f"Success: Data category registered with ID {category_id}.")

    def _handle_register_processing_purpose(self) -> None:
        purpose_name = self._prompt_non_empty("Enter purpose name: ")
        description = self._prompt_non_empty("Enter purpose description: ")
        category_ids = self._prompt_int_list(
            "Enter comma-separated category IDs (e.g., 1,2): "
        )
        retention_days = self._prompt_positive_int("Enter retention days: ")
        is_legal_retention = self._prompt_yes_no(
            "Is this a legal retention requirement? (y/n): "
        )
        legal_reason: str | None = None
        if is_legal_retention:
            legal_reason = self._prompt_non_empty("Enter legal retention reason: ")
        purpose_id = self._service.register_processing_purpose(
            purpose_name,
            description,
            category_ids,
            retention_days,
            is_legal_retention,
            legal_reason,
            self._actor,
        )
        print(f"Success: Processing purpose registered with ID {purpose_id}.")

    def _handle_list_data_principals(self) -> None:
        principals = self._service.list_data_principals(self._actor)
        self._print_records(
            "Data Principals",
            principals,
            "No active data principals found.",
        )

    def _handle_list_processing_purposes(self) -> None:
        purposes = self._service.list_processing_purposes(self._actor)
        self._print_records(
            "Processing Purposes",
            purposes,
            "No processing purposes found.",
        )

    def _handle_list_data_categories(self) -> None:
        categories = self._service.list_data_categories(self._actor)
        self._print_records(
            "Data Categories",
            categories,
            "No data categories found.",
        )

    # Consent and personal data handlers

    def _handle_capture_consent(self) -> None:
        principal_id = self._prompt_positive_int("Enter principal ID: ")
        purpose_id = self._prompt_positive_int("Enter purpose ID: ")
        expires_at = self._prompt_utc_datetime(
            "Enter consent expiry (YYYY-MM-DD HH:MM in UTC): "
        )
        consent_id = self._service.capture_consent(
            principal_id, purpose_id, expires_at, self._actor
        )
        print(f"Success: Consent captured with ID {consent_id}.")

    def _handle_withdraw_consent(self) -> None:
        principal_id = self._prompt_positive_int("Enter principal ID: ")
        purpose_id = self._prompt_positive_int("Enter purpose ID: ")
        consent_id = self._service.withdraw_consent(
            principal_id, purpose_id, self._actor
        )
        print(f"Success: Consent ID {consent_id} has been withdrawn.")

    def _handle_check_processing_permission(self) -> None:
        principal_id = self._prompt_positive_int("Enter principal ID: ")
        purpose_id = self._prompt_positive_int("Enter purpose ID: ")
        permitted = self._service.check_processing_permission(
            principal_id, purpose_id, self._actor
        )
        if permitted:
            print(
                f"Result: Processing IS permitted for principal ID {principal_id} "
                f"and purpose ID {purpose_id}."
            )

    def _handle_record_personal_data(self) -> None:
        principal_id = self._prompt_positive_int("Enter principal ID: ")
        purpose_id = self._prompt_positive_int("Enter purpose ID: ")
        category_id = self._prompt_positive_int("Enter category ID: ")
        data_value = self._prompt_non_empty("Enter personal data value: ")
        record_id = self._service.record_personal_data(
            principal_id, purpose_id, category_id, data_value, self._actor
        )
        print(f"Success: Personal data recorded with record ID {record_id}.")

    # Rights request handlers

    def _handle_submit_rights_request(self) -> None:
        principal_id = self._prompt_positive_int("Enter principal ID: ")
        request_type = self._prompt_request_type(
            "Enter request type (Access or Erasure): "
        )
        request_id = self._service.submit_rights_request(
            principal_id, request_type, self._actor
        )
        print(
            f"Success: Rights request submitted with ID {request_id} (status: Received)."
        )

    def _handle_start_rights_request(self) -> None:
        request_id = self._prompt_positive_int("Enter rights request ID: ")
        self._service.start_rights_request(request_id, self._actor)
        print(
            f"Success: Rights request ID {request_id} is now InProgress."
        )

    def _handle_complete_rights_request(self) -> None:
        request_id = self._prompt_positive_int("Enter rights request ID: ")
        result = self._service.complete_rights_request(request_id, self._actor)

        print(f"\n--- Rights Request Completed ---")
        print(f"  request_id: {result.get('request_id')}")
        print(f"  request_type: {result.get('request_type')}")
        print(f"  request_status: {result.get('request_status')}")

        if result.get("request_type") == "Access":
            principal = result.get("principal") or {}
            print("\nPrincipal Profile:")
            for key, value in principal.items():
                print(f"  {key}: {self._format_value(value)}")
            records = result.get("personal_data_records") or []
            self._print_records(
                "Personal Data Records",
                records,
                "No retained personal data records found.",
            )
        else:
            print(
                f"  erased_personal_data_records: "
                f"{result.get('erased_personal_data_records')}"
            )
            print(f"  expired_consents: {result.get('expired_consents')}")
            print(f"  withdrawn_consents: {result.get('withdrawn_consents')}")
            print(f"  principal_erased: {result.get('principal_erased')}")

    def _handle_escalate_overdue_requests(self) -> None:
        count = self._service.escalate_overdue_requests(self._actor)
        print(f"Success: {count} overdue rights request(s) escalated.")

    def _handle_list_rights_requests(self) -> None:
        principal_id = self._prompt_optional_positive_int(
            "Enter principal ID to filter (leave blank for all): "
        )
        requests = self._service.list_rights_requests(
            self._actor, principal_id=principal_id
        )
        self._print_records(
            "Rights Requests",
            requests,
            "No rights requests found.",
        )

    # Report handlers

    def _handle_report_consent_rate(self) -> None:
        rows = self._service.report_consent_rate(self._actor)
        self._print_records(
            "R1 - Consent Rate per Purpose",
            rows,
            "No processing purposes available for the report.",
        )

    def _handle_report_requests_within_deadline(self) -> None:
        rows = self._service.report_requests_within_deadline(self._actor)
        self._print_records(
            "R2 - Requests Completed Within Deadline",
            rows,
            "No rights requests completed within deadline.",
        )

    def _handle_report_past_retention(self) -> None:
        rows = self._service.report_past_retention(self._actor)
        self._print_records(
            "R3 - Records Past Retention Period",
            rows,
            "No records are past their retention period.",
        )

    # MongoDB activity log handlers

    def _handle_get_recent_activity_logs(self) -> None:
        limit = self._prompt_optional_positive_int(
            "Enter maximum number of logs to view (leave blank for 20): "
        )
        logs = self._service.get_recent_activity_logs(
            limit=limit if limit is not None else 20
        )
        self._print_records(
            "Recent Activity Logs",
            logs,
            "No activity logs found.",
        )

    def _handle_find_activity_logs_by_record_id(self) -> None:
        record_id = self._prompt_positive_int("Enter record ID to search: ")
        logs = self._service.find_activity_logs_by_record_id(record_id)
        self._print_records(
            f"Activity Logs for Record ID {record_id}",
            logs,
            f"No activity logs found for record ID {record_id}.",
        )

    def _handle_find_activity_logs_by_date_range(self) -> None:
        print(
            "Note: Date range search includes the start timestamp and excludes "
            "the end timestamp (UTC)."
        )
        start_at = self._prompt_utc_datetime(
            "Enter start date/time (YYYY-MM-DD HH:MM in UTC): "
        )
        end_at = self._prompt_utc_datetime(
            "Enter end date/time (YYYY-MM-DD HH:MM in UTC): "
        )
        if end_at <= start_at:
            raise ValueError("End date/time must be later than start date/time.")
        logs = self._service.find_activity_logs_by_date_range(start_at, end_at)
        self._print_records(
            "Activity Logs by Date Range",
            logs,
            "No activity logs found in the specified date range.",
        )

    def _handle_count_activity_logs_by_operation(self) -> None:
        counts = self._service.count_activity_logs_by_operation()
        self._print_records(
            "Activity Counts by Operation Type",
            counts,
            "No activity logs found.",
        )

    # Application loop

    def _prompt_actor(self) -> None:
        """Prompt for a non-empty actor identifier used for activity logging."""
        print("Note: The actor identifier is used for activity logging, not authentication.")
        while not self._actor:
            try:
                self._actor = self._prompt_non_empty(
                    "Enter actor identifier (e.g., PrivacyOfficer or Customer:1): "
                )
            except ValueError as exc:
                print(f"[Invalid Input] {exc}")

    @staticmethod
    def _print_privacy_error(exc: PrivacyException) -> None:
        """Display a clear, friendly label while preserving the exception message."""
        if isinstance(exc, ActivityLogException):
            print(f"[Activity Log Warning] {exc}")
        elif isinstance(exc, RequestDeadlineExceededException):
            print(f"[Deadline Escalation] {exc}")
        elif isinstance(exc, LegalRetentionException):
            print(f"[Legal Retention] {exc}")
        elif isinstance(exc, ConsentNotPermittedException):
            print(f"[Consent Required] {exc}")
        elif isinstance(exc, ConsentWithdrawalException):
            print(f"[Consent Withdrawal] {exc}")
        elif isinstance(exc, DuplicateRecordException):
            print(f"[Duplicate Record] {exc}")
        elif isinstance(exc, RecordNotFoundException):
            print(f"[Not Found] {exc}")
        elif isinstance(exc, InvalidRequestStatusException):
            print(f"[Invalid Status] {exc}")
        elif isinstance(exc, InvalidInputException):
            print(f"[Invalid Input] {exc}")
        elif isinstance(exc, DatabaseOperationException):
            print(f"[Database Error] {exc}")
        else:
            print(f"[Error] {exc}")

    def main(self) -> None:
        """Run the interactive menu loop until Exit or interruption."""
        print("=" * 60)
        print("Data Privacy and Consent Management System")
        print("=" * 60)

        try:
            self._prompt_actor()
            print(f"Active actor for logging: {self._actor}")

            while True:
                self._display_menu()
                try:
                    choice = self._prompt_menu_choice("Select an option (0-22): ")
                except ValueError as exc:
                    print(f"[Invalid Input] {exc}")
                    continue

                if choice == 0:
                    print("Exiting Data Privacy and Consent Management System. Goodbye.")
                    break

                handler = self._handlers[choice]
                try:
                    handler()
                except PrivacyException as exc:
                    self._print_privacy_error(exc)
                except ValueError as exc:
                    print(f"[Invalid Input] {exc}")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting Data Privacy and Consent Management System. Goodbye.")


if __name__ == "__main__":
    MainModule().main()
