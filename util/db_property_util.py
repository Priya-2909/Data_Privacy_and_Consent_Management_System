import configparser
from pathlib import Path


class DBPropertyUtil:
    """Utility class for reading database configuration from an INI file."""

    @staticmethod
    def read_config(config_path: str | Path | None = None) -> configparser.ConfigParser:
        """Read and return the parsed INI configuration file."""
        path = (
            Path(config_path)
            if config_path is not None
            else Path(__file__).resolve().parent.parent / "config.ini"
        )

        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {path}")
        if not path.is_file():
            raise ValueError(f"Configuration path is not a file: {path}")

        parser = configparser.ConfigParser(interpolation=None)
        read_files = parser.read(path, encoding="utf-8")
        if not read_files:
            raise OSError(f"Unable to read configuration file: {path}")

        return parser

    @staticmethod
    def get_sqlserver_config(config_path: str | Path | None = None) -> dict[str, str]:
        """Return validated Microsoft SQL Server settings from the configuration."""
        parser = DBPropertyUtil.read_config(config_path)
        section = "sqlserver"
        required_keys = (
            "driver",
            "server",
            "database",
            "trusted_connection",
            "encrypt",
            "trust_server_certificate",
        )

        if not parser.has_section(section):
            raise KeyError(f"Missing required configuration section: [{section}]")

        config: dict[str, str] = {}
        for key in required_keys:
            if not parser.has_option(section, key):
                raise KeyError(
                    f"Missing required setting '{key}' in section [{section}]"
                )
            value = parser.get(section, key).strip()
            if not value:
                raise ValueError(
                    f"Configuration setting '{key}' in section [{section}] cannot be empty"
                )
            config[key] = value

        return config

    @staticmethod
    def get_mongodb_config(config_path: str | Path | None = None) -> dict[str, str]:
        """Return validated MongoDB settings from the configuration."""
        parser = DBPropertyUtil.read_config(config_path)
        section = "mongodb"
        required_keys = ("uri", "database", "collection")

        if not parser.has_section(section):
            raise KeyError(f"Missing required configuration section: [{section}]")

        config: dict[str, str] = {}
        for key in required_keys:
            if not parser.has_option(section, key):
                raise KeyError(
                    f"Missing required setting '{key}' in section [{section}]"
                )
            value = parser.get(section, key).strip()
            if not value:
                raise ValueError(
                    f"Configuration setting '{key}' in section [{section}] cannot be empty"
                )
            config[key] = value

        return config
