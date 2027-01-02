from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import MagicMock, patch

from bson import ObjectId
from pymongo.errors import PyMongoError

from dao.activity_log_dao import ActivityLogDAO
from exception.privacy_exceptions import ActivityLogException, InvalidInputException


def _make_mock_cursor(documents: list[dict]) -> MagicMock:
    """Create a mock MongoDB cursor supporting sort(), limit(), and iteration."""
    cursor = MagicMock()
    cursor.sort.return_value = cursor
    cursor.limit.return_value = cursor
    cursor.__iter__.return_value = iter(documents)
    return cursor


class TestActivityLogDAO(unittest.TestCase):
    """Unit tests for ActivityLogDAO using a mocked MongoClient."""

    def setUp(self) -> None:
        self.dao = ActivityLogDAO()
        self.mock_client = MagicMock()
        self.mock_collection = MagicMock()
        self.util_patcher = patch("dao.activity_log_dao.MongoConnUtil")
        self.mock_util = self.util_patcher.start()
        self.mock_util.get_client.return_value = self.mock_client
        self.mock_util.get_collection.return_value = self.mock_collection

    def tearDown(self) -> None:
        self.util_patcher.stop()

    def test_log_activity_document_structure_and_client_cleanup(self) -> None:
        inserted_oid = ObjectId()
        self.mock_collection.insert_one.return_value = MagicMock(inserted_id=inserted_oid)

        result_id = self.dao.log_activity(
            "capture_consent",
            15,
            "PrivacyOfficer",
            {"entity": "consent_record", "status": "Active"},
        )

        self.assertEqual(result_id, str(inserted_oid))
        inserted_doc = self.mock_collection.insert_one.call_args.args[0]
        self.assertEqual(
            set(inserted_doc.keys()),
            {"operation_name", "record_id", "performed_by", "timestamp", "details"},
        )
        self.assertEqual(inserted_doc["operation_name"], "capture_consent")
        self.assertEqual(inserted_doc["record_id"], 15)
        self.assertEqual(inserted_doc["performed_by"], "PrivacyOfficer")
        self.assertEqual(inserted_doc["timestamp"].tzinfo, timezone.utc)
        self.mock_client.close.assert_called_once()

    def test_log_activity_allows_none_record_id_and_rejects_invalid_inputs(self) -> None:
        inserted_oid = ObjectId()
        self.mock_collection.insert_one.return_value = MagicMock(inserted_id=inserted_oid)

        self.dao.log_activity("report_past_retention", None, "PrivacyOfficer", {"count": 5})
        inserted_doc = self.mock_collection.insert_one.call_args.args[0]
        self.assertIsNone(inserted_doc["record_id"])
        self.mock_client.close.assert_called_once()

        with self.assertRaises(InvalidInputException):
            self.dao.log_activity("", 1, "PrivacyOfficer", {})
        with self.assertRaises(InvalidInputException):
            self.dao.log_activity("op", 0, "PrivacyOfficer", {})
        with self.assertRaises(InvalidInputException):
            self.dao.log_activity("op", 1, "   ", {})
        with self.assertRaises(InvalidInputException):
            self.dao.log_activity("op", 1, "PrivacyOfficer", "invalid-details")

    def test_get_recent_activity_logs_sorts_newest_first_with_limit(self) -> None:
        oid = ObjectId()
        cursor = _make_mock_cursor([{"_id": oid, "operation_name": "capture_consent"}])
        self.mock_collection.find.return_value = cursor

        logs = self.dao.get_recent_activity_logs(limit=5)

        self.assertEqual(logs[0]["_id"], str(oid))
        cursor.sort.assert_called_once_with("timestamp", -1)
        cursor.limit.assert_called_once_with(5)
        self.mock_client.close.assert_called_once()

    def test_find_activity_logs_by_record_id_filters_and_cleans_up(self) -> None:
        oid = ObjectId()
        cursor = _make_mock_cursor([{"_id": oid, "record_id": 42}])
        self.mock_collection.find.return_value = cursor

        logs = self.dao.find_activity_logs_by_record_id(42)

        self.assertEqual(logs[0]["_id"], str(oid))
        self.mock_collection.find.assert_called_once_with({"record_id": 42})
        cursor.sort.assert_called_once_with("timestamp", -1)
        self.mock_client.close.assert_called_once()

    def test_find_activity_logs_by_date_range_normalizes_utc_and_validates_order(self) -> None:
        oid = ObjectId()
        cursor = _make_mock_cursor([{"_id": oid, "operation_name": "withdraw_consent"}])
        self.mock_collection.find.return_value = cursor

        start_naive = datetime(2027, 1, 2, 6, 0)
        ist = timezone(timedelta(hours=5, minutes=30))
        end_ist = datetime(2027, 1, 2, 13, 30, tzinfo=ist)  # 08:00 UTC

        logs = self.dao.find_activity_logs_by_date_range(start_naive, end_ist)

        self.assertEqual(logs[0]["_id"], str(oid))
        self.mock_collection.find.assert_called_once_with(
            {
                "timestamp": {
                    "$gte": datetime(2027, 1, 2, 6, 0, tzinfo=timezone.utc),
                    "$lt": datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc),
                }
            }
        )
        self.mock_client.close.assert_called_once()

        with self.assertRaises(InvalidInputException):
            self.dao.find_activity_logs_by_date_range(
                datetime(2027, 1, 2, 10, 0),
                datetime(2027, 1, 2, 9, 0),
            )

    def test_count_activity_logs_by_operation_uses_group_and_sort_pipeline(self) -> None:
        self.mock_collection.aggregate.return_value = [
            {"_id": "capture_consent", "count": 4},
            {"_id": "withdraw_consent", "count": 1},
        ]

        counts = self.dao.count_activity_logs_by_operation()

        self.assertEqual(
            counts,
            [
                {"operation_name": "capture_consent", "count": 4},
                {"operation_name": "withdraw_consent", "count": 1},
            ],
        )
        pipeline = self.mock_collection.aggregate.call_args.args[0]
        self.assertEqual(
            pipeline,
            [
                {"$group": {"_id": "$operation_name", "count": {"$sum": 1}}},
                {"$sort": {"count": -1, "_id": 1}},
            ],
        )
        self.mock_client.close.assert_called_once()

    def test_mongodb_error_wraps_in_activity_log_exception_and_closes_client(self) -> None:
        original_error = PyMongoError("Simulated MongoDB outage")
        self.mock_collection.insert_one.side_effect = original_error

        with self.assertRaises(ActivityLogException) as ctx:
            self.dao.log_activity("capture_consent", 1, "PrivacyOfficer", {})

        self.assertIs(ctx.exception.__cause__, original_error)
        self.mock_client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
