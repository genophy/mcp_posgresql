"""Configuration loader for PostgreSQL MCP server.

Loads database connection configuration from .mcp/postgres.cnf file.
"""

import configparser
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class PostgresConfig:
    """PostgreSQL connection configuration."""

    host: str = "localhost"
    port: int = 5432
    database: str = "postgres"
    user: str = "postgres"
    password: str = ""
    uri: Optional[str] = None

    @property
    def connection_string(self) -> str:
        """Build a PostgreSQL connection string from config."""
        if self.uri:
            return self.uri
        return (
            f"host={self.host} port={self.port} dbname={self.database} "
            f"user={self.user} password={self.password}"
        )


def _find_config_file() -> Optional[Path]:
    """Find the postgres.cnf config file relative to project root."""
    candidates = [
        Path(__file__).parent.parent / ".." / ".mcp" / "postgres.cnf",
        Path.cwd() / ".mcp" / "postgres.cnf",
    ]
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.exists():
            return resolved
    return None


def load_config() -> PostgresConfig:
    """Load PostgreSQL configuration.

    Priority:
    1. POSTGRES_URI or DATABASE_URL environment variable
    2. .mcp/postgres.cnf config file

    Returns:
        PostgresConfig with loaded settings.

    Raises:
        ValueError: If no valid configuration can be loaded.
    """
    uri = os.environ.get("POSTGRES_URI") or os.environ.get("DATABASE_URL")
    if uri:
        logger.info("Loaded config from environment variable POSTGRES_URI")
        return PostgresConfig(uri=uri)

    config_path = _find_config_file()
    if not config_path:
        raise ValueError(
            "No configuration found. Please create .mcp/postgres.cnf "
            "or set the POSTGRES_URI environment variable."
        )

    logger.info("Loaded config from %s", config_path)
    return _load_from_file(config_path)


def _load_from_file(config_path: Path) -> PostgresConfig:
    """Load configuration from an INI-style config file."""
    parser = configparser.ConfigParser()
    parser.read(config_path)

    section = "postgresql"
    if not parser.has_section(section):
        section = "DEFAULT"

    uri = parser.get(section, "POSTGRES_URI", fallback=None)
    if uri:
        # Strip surrounding quotes from URI value (configparser may preserve them)
        uri = uri.strip().strip('"').strip("'")
        return PostgresConfig(uri=uri)

    return PostgresConfig(
        host=parser.get(section, "host", fallback="localhost"),
        port=parser.getint(section, "port", fallback=5432),
        database=parser.get(section, "database", fallback="postgres"),
        user=parser.get(section, "user", fallback="postgres"),
        password=parser.get(section, "password", fallback=""),
    )