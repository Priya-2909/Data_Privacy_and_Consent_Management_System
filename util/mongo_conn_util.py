from pathlib import Path

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database

from util.db_property_util import DBPropertyUtil


class MongoConnUtil:
    """Utility class for creating MongoDB clients and accessing configured targets."""

    @staticmethod
    def get_client(config_path: str | Path | None = None) -> MongoClient:
        """Create and return a MongoClient using config.ini settings."""
        config = DBPropertyUtil.get_mongodb_config(config_path)
        return MongoClient(
            config["uri"],
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
        )

    @staticmethod
    def get_database(
        client: MongoClient,
        config_path: str | Path | None = None,
    ) -> Database:
        """Return the MongoDB database specified in config.ini."""
        config = DBPropertyUtil.get_mongodb_config(config_path)
        return client[config["database"]]

    @staticmethod
    def get_collection(
        client: MongoClient,
        config_path: str | Path | None = None,
    ) -> Collection:
        """Return the MongoDB collection specified in config.ini."""
        config = DBPropertyUtil.get_mongodb_config(config_path)
        return client[config["database"]][config["collection"]]
