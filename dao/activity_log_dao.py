from datetime import datetime, timezone
from pathlib import Path

from pymongo.errors import PyMongoError

from exception.privacy_exceptions import ActivityLogException, InvalidInputException
from util.mongo_conn_util import MongoConnUtil


class ActivityLogDAO:
    """Data access object for recording and querying activity logs in MongoDB."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        """Initialize the DAO with an optional configuration file path."""
        self._config_path = config_path

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> None:
        """Validate that a value is a positive integer (excluding booleans)."""
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise InvalidInputException(f"{field_name} must be a positive integer.")

    @staticmethod
    def _to_utc(value: datetime, field_name: str) -> datetime:
        """Validate a datetime value and normalize it to UTC."""
        if not isinstance(value, datetime):
            raise InvalidInputException(f"{field_name} must be a datetime object.")
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @staticmethod
    def _format_log(document: dict) -> dict:
        """Return a shallow copy of a log document with _id converted to string."""
        formatted = dict(document)
        if "_id" in formatted and formatted["_id"] is not None:
            formatted["_id"] = str(formatted["_id"])
        return formatted

    def log_activity(
        self,
        operation_name: str,
        record_id: int | None,
        performed_by: str,
        details: dict,
    ) -> str:
        """Insert one activity log document and return its inserted ID as a string.

        details should contain only non-sensitive metadata such as entity type,
        record IDs, status, and counts.
        """
        if not isinstance(operation_name, str) or not operation_name.strip():
            raise InvalidInputException("operation_name must be a non-empty string.")
        if not isinstance(performed_by, str) or not performed_by.strip():
            raise InvalidInputException("performed_by must be a non-empty string.")
        if record_id is not None:
            self._validate_positive_int(record_id, "record_id")
        if not isinstance(details, dict):
            raise InvalidInputException("details must be a dictionary.")

        document = {
            "operation_name": operation_name.strip(),
            "record_id": record_id,
            "performed_by": performed_by.strip(),
            "timestamp": datetime.now(timezone.utc),
            "details": dict(details),
        }

        client = None
        try:
            client = MongoConnUtil.get_client(self._config_path)
            collection = MongoConnUtil.get_collection(client, self._config_path)
            result = collection.insert_one(document)
            return str(result.inserted_id)
        except (PyMongoError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
            raise ActivityLogException("Failed to write activity log entry.") from exc
        finally:
            if client is not None:
                client.close()

    def get_recent_activity_logs(self, limit: int = 20) -> list[dict]:
        """Return the most recent activity log documents, newest first."""
        self._validate_positive_int(limit, "limit")

        client = None
        try:
            client = MongoConnUtil.get_client(self._config_path)
            collection = MongoConnUtil.get_collection(client, self._config_path)
            cursor = collection.find().sort("timestamp", -1).limit(limit)
            return [self._format_log(doc) for doc in cursor]
        except (PyMongoError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
            raise ActivityLogException(
                "Failed to retrieve recent activity logs."
            ) from exc
        finally:
            if client is not None:
                client.close()

    def find_activity_logs_by_record_id(self, record_id: int) -> list[dict]:
        """Return activity log documents for the given record_id, newest first."""
        self._validate_positive_int(record_id, "record_id")

        client = None
        try:
            client = MongoConnUtil.get_client(self._config_path)
            collection = MongoConnUtil.get_collection(client, self._config_path)
            cursor = collection.find({"record_id": record_id}).sort("timestamp", -1)
            return [self._format_log(doc) for doc in cursor]
        except (PyMongoError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
            raise ActivityLogException(
                "Failed to retrieve activity logs by record ID."
            ) from exc
        finally:
            if client is not None:
                client.close()

    def find_activity_logs_by_date_range(
        self,
        start_at: datetime,
        end_at: datetime,
    ) -> list[dict]:
        """Return activity logs where start_at <= timestamp < end_at (in UTC)."""
        start_utc = self._to_utc(start_at, "start_at")
        end_utc = self._to_utc(end_at, "end_at")
        if end_utc <= start_utc:
            raise InvalidInputException("end_at must be later than start_at.")

        client = None
        try:
            client = MongoConnUtil.get_client(self._config_path)
            collection = MongoConnUtil.get_collection(client, self._config_path)
            query = {"timestamp": {"$gte": start_utc, "$lt": end_utc}}
            cursor = collection.find(query).sort("timestamp", -1)
            return [self._format_log(doc) for doc in cursor]
        except (PyMongoError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
            raise ActivityLogException(
                "Failed to retrieve activity logs by date range."
            ) from exc
        finally:
            if client is not None:
                client.close()

    def count_activity_logs_by_operation(self) -> list[dict]:
        """Return activity log counts grouped by operation_name."""
        pipeline = [
            {"$group": {"_id": "$operation_name", "count": {"$sum": 1}}},
            {"$sort": {"count": -1, "_id": 1}},
        ]

        client = None
        try:
            client = MongoConnUtil.get_client(self._config_path)
            collection = MongoConnUtil.get_collection(client, self._config_path)
            results = collection.aggregate(pipeline)
            return [
                {"operation_name": doc["_id"], "count": doc["count"]}
                for doc in results
            ]
        except (PyMongoError, FileNotFoundError, KeyError, ValueError, OSError) as exc:
            raise ActivityLogException(
                "Failed to count activity logs by operation."
            ) from exc
        finally:
            if client is not None:
                client.close()
