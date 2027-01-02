from pathlib import Path

import pyodbc

from util.db_property_util import DBPropertyUtil


class DBConnUtil:
    """Utility class for creating Microsoft SQL Server connections."""

    @staticmethod
    def get_connection(config_path: str | Path | None = None) -> pyodbc.Connection:
        """Create and return a pyodbc connection using config.ini settings."""
        config = DBPropertyUtil.get_sqlserver_config(config_path)

        connection_string = (
            f"DRIVER={{{config['driver']}}};"
            f"SERVER={config['server']};"
            f"DATABASE={config['database']};"
            f"Trusted_Connection={config['trusted_connection']};"
            f"Encrypt={config['encrypt']};"
            f"TrustServerCertificate={config['trust_server_certificate']};"
        )

        return pyodbc.connect(connection_string, autocommit=False, timeout=5)
