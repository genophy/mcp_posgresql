"""Database connection management for PostgreSQL MCP server."""

import logging
from contextlib import contextmanager
from typing import Any, Generator

import psycopg2
import psycopg2.extras
from psycopg2 import extensions

from .config import PostgresConfig

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages PostgreSQL database connections and operations."""

    def __init__(self, config: PostgresConfig) -> None:
        """Initialize database manager with configuration.

        Args:
            config: PostgreSQL connection configuration.
        """
        self.config = config

    def _connect(self) -> extensions.connection:
        """Create a new database connection.

        Returns:
            psycopg2 connection object.

        Raises:
            psycopg2.Error: If connection fails.
        """
        logger.debug("Connecting to PostgreSQL database: %s", self.config.database)
        return psycopg2.connect(self.config.connection_string)

    @contextmanager
    def get_connection(self) -> Generator[extensions.connection, None, None]:
        """Context manager for database connections.

        Yields:
            psycopg2 connection object.

        Raises:
            psycopg2.Error: If connection fails.
        """
        conn: extensions.connection | None = None
        try:
            conn = self._connect()
            yield conn
        except psycopg2.Error as e:
            logger.error("Database connection error: %s", e)
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                conn.close()

    @contextmanager
    def get_cursor(self, cursor_factory: Any = None) -> Generator[Any, None, None]:
        """Context manager for database cursors.

        Args:
            cursor_factory: Optional factory function for custom cursor types.

        Yields:
            psycopg2 cursor object.
        """
        with self.get_connection() as conn:
            if cursor_factory:
                cursor = conn.cursor(cursor_factory=cursor_factory)
            else:
                cursor = conn.cursor()
            try:
                yield cursor
                conn.commit()
            except psycopg2.Error:
                conn.rollback()
                raise

    def is_select_query(self, sql: str) -> bool:
        """Check if SQL statement is a SELECT query.

        Args:
            sql: SQL statement to check.

        Returns:
            True if the SQL is a SELECT statement.
        """
        stripped = sql.strip().upper()
        for line in stripped.split("\n"):
            line = line.strip()
            if line and not line.startswith("--"):
                return line.startswith("SELECT")
        return False

    def is_write_query(self, sql: str) -> bool:
        """Check if SQL statement modifies data.

        Args:
            sql: SQL statement to check.

        Returns:
            True if the SQL modifies data (INSERT/UPDATE/DELETE/DDL).
        """
        stripped = sql.strip().upper()
        write_prefixes = (
            "INSERT", "UPDATE", "DELETE", "CREATE", "DROP",
            "ALTER", "TRUNCATE", "GRANT", "REVOKE",
        )
        for line in stripped.split("\n"):
            line = line.strip()
            if line and not line.startswith("--"):
                return any(line.startswith(prefix) for prefix in write_prefixes)
        return False

    def execute_query(self, sql: str, params: dict | None = None) -> list[dict]:
        """Execute a SELECT query and return results as list of dicts.

        Args:
            sql: SQL SELECT query to execute.
            params: Optional query parameters as dict (named params like %(name)s).

        Returns:
            List of dictionaries representing rows.

        Raises:
            psycopg2.Error: If query fails.
        """
        results: list[dict] = []
        with self.get_cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            # psycopg2 supports dict params directly with named placeholders %(name)s
            cursor.execute(sql, params or None)
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            for row in rows:
                result_row: dict[str, Any] = {}
                for col in columns:
                    result_row[col] = dict(row).get(col)
                results.append(result_row)
        return results

    def execute_command(self, sql: str, params: dict | None = None) -> str:
        """Execute a non-SELECT command and return status info.

        Args:
            sql: SQL command to execute.
            params: Optional query parameters as dict (named params like %(name)s).

        Returns:
            Status string describing the operation result.
        """
        with self.get_cursor() as cursor:
            cursor.execute(sql, params or None)
            if cursor.rowcount is not None and cursor.rowcount >= 0:
                return f"OK: {cursor.rowcount} row(s) affected"
            return "OK: command executed successfully"