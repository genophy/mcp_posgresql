"""PostgreSQL MCP Server - Streamable HTTP transport.

Starts an MCP server using FastMCP with StreamableHTTP transport on port 9036.
Provides tools for querying and managing PostgreSQL databases.
"""

import json
import logging
import sys
import argparse
import time
from typing import Any

from mcp.server.fastmcp import FastMCP
import uvicorn

from .config import load_config, PostgresConfig
from .database import DatabaseManager

logger = logging.getLogger(__name__)

# Global database manager instance
_db_manager: DatabaseManager | None = None

# Create the MCP server
mcp = FastMCP("postgresql")


def _get_db() -> DatabaseManager:
    """Get the database manager instance."""
    if _db_manager is None:
        raise RuntimeError("Database manager not initialized. Call init_db first.")
    return _db_manager


def _create_db_from_uri(uri: str) -> DatabaseManager:
    """Create a DatabaseManager from a PostgreSQL URI."""
    config = PostgresConfig(uri=uri)
    return DatabaseManager(config)


def _json_dumps(data: Any, indent: int | None = None) -> str:
    """Serialize data to JSON string."""
    return json.dumps(data, indent=indent, ensure_ascii=False, default=str)


def _wrap_result(data: Any) -> dict:
    """Wrap data as a successful MCP content result."""
    return {
        "content": [{"type": "text", "text": _json_dumps(data, indent=2)}],
    }


def _wrap_error(message: str, is_warning: bool = False) -> dict:
    """Wrap an error or warning message."""
    result = {
        "content": [{"type": "text", "text": message}],
    }
    if is_warning:
        result["isWarning"] = True
    else:
        result["isError"] = True
    return result


def _log_request(tool_name: str, params: dict) -> None:
    """Log request details when debug logging is enabled."""
    debug_logger = logging.getLogger("mcp_postgresql.requests")
    if debug_logger.isEnabledFor(logging.DEBUG):
        debug_logger.debug("=== MCP Request ===")
        debug_logger.debug("Tool: %s", tool_name)
        debug_logger.debug("Params: %s", _json_dumps(params, indent=2))


def _log_response(tool_name: str, response: dict, elapsed_ms: float) -> None:
    """Log response details when debug logging is enabled."""
    debug_logger = logging.getLogger("mcp_postgresql.responses")
    if debug_logger.isEnabledFor(logging.DEBUG):
        debug_logger.debug("=== MCP Response ===")
        debug_logger.debug("Tool: %s", tool_name)
        debug_logger.debug("Elapsed: %.2f ms", elapsed_ms)
        debug_logger.debug("Response: %s", _json_dumps(response, indent=2))


# ---------------------------------------------------------------------------
# Tool: postgresql_query
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_query(
    sql: str,
    params: dict[str, Any] | None = None,
) -> dict:
    """Execute a SQL SELECT query and return results as JSON. Read-only, only supports SELECT statements. For data modification, use postgresql_execute.

    Args:
        sql: SQL SELECT query to execute.
        params: Optional query parameters.
        postgres_uri: Optional PostgreSQL connection URI to override the default connection.
    """
    start_time = time.time()
    _log_request("postgresql_query", {"sql": sql, "params": params})

    # Support client-specified POSTGRES_URI
    postgres_uri = params.pop("postgres_uri", None) if params else None
    db = _get_db()
    if postgres_uri:
        db = _create_db_from_uri(postgres_uri)

    if not sql or not sql.strip():
        result = _wrap_error("SQL query is required")
        _log_response("postgresql_query", result, (time.time() - start_time) * 1000)
        return result

    if not db.is_select_query(sql):
        result = _wrap_error(
            "postgresql_query only supports SELECT statements. "
            "Use postgresql_execute for data modification."
        )
        _log_response("postgresql_query", result, (time.time() - start_time) * 1000)
        return result

    try:
        if params:
            results = db.execute_query(sql, params=params)
        else:
            results = db.execute_query(sql)
        result = _wrap_result(results)
        _log_response("postgresql_query", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_query failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_query", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# Tool: postgresql_execute
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_execute(
    sql: str,
    params: dict[str, Any] | None = None,
    confirm: bool = False,
) -> dict:
    """Execute a SQL statement that modifies data (INSERT/UPDATE/DELETE) or DDL (CREATE/DROP/ALTER). Write operations require confirm: true.

    Args:
        sql: SQL statement to execute.
        params: Optional query parameters.
        confirm: Set to true to confirm write operations.
        postgres_uri: Optional PostgreSQL connection URI to override the default connection.
    """
    start_time = time.time()
    _log_request("postgresql_execute", {"sql": sql, "params": params, "confirm": confirm})

    # Support client-specified POSTGRES_URI
    params = params or {}
    postgres_uri = params.pop("postgres_uri", None)
    db = _get_db()
    if postgres_uri:
        db = _create_db_from_uri(postgres_uri)

    if not sql or not sql.strip():
        result = _wrap_error("SQL query is required")
        _log_response("postgresql_execute", result, (time.time() - start_time) * 1000)
        return result

    if not confirm and db.is_write_query(sql):
        op_type = sql.strip().split()[0] if sql.strip() else "UNKNOWN"
        preview = sql[:200] + ("..." if len(sql) > 200 else "")
        result = _wrap_error(
            f"Write operation detected. This will modify database data.\n"
            f"Operation type: {op_type}\n"
            f"SQL: {preview}\n\n"
            f"To execute, set 'confirm': true in the request arguments.",
            is_warning=True,
        )
        _log_response("postgresql_execute", result, (time.time() - start_time) * 1000)
        return result

    try:
        if params:
            output = db.execute_command(sql, params=params)
        else:
            output = db.execute_command(sql)
        result = _wrap_result(output)
        _log_response("postgresql_execute", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_execute failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_execute", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# Tool: postgresql_script
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_script(
    sql: str,
    auto_execute: bool = False,
) -> dict:
    """Execute a SQL script with multiple statements separated by semicolons. Write operations require auto_execute: true.

    Args:
        sql: SQL script with multiple statements.
        auto_execute: Set to true to execute write operations.
        postgres_uri: Optional PostgreSQL connection URI to override the default connection.
    """
    start_time = time.time()
    _log_request("postgresql_script", {"sql": sql, "auto_execute": auto_execute})

    # Support client-specified POSTGRES_URI
    params = {}  # Will be populated by caller if needed
    db = _get_db()

    if not sql or not sql.strip():
        result = _wrap_error("SQL script is required")
        _log_response("postgresql_script", result, (time.time() - start_time) * 1000)
        return result

    statements = _split_sql_statements(sql)
    statements = _filter_comments(statements)

    if not statements:
        result = _wrap_error("No valid SQL statements found")
        _log_response("postgresql_script", result, (time.time() - start_time) * 1000)
        return result

    has_writes = any(db.is_write_query(s) for s in statements)

    if not auto_execute and has_writes:
        write_count = sum(1 for s in statements if db.is_write_query(s))
        select_count = len(statements) - write_count
        preview = (
            f"Script contains {len(statements)} SQL statement(s):\n"
            f"  - {select_count} SELECT query(ies)\n"
            f"  - {write_count} write operation(s) (INSERT/UPDATE/DELETE/DDL)\n\n"
            f"To execute this script, set 'auto_execute': true in the request.\n\n"
            f"Statements preview:\n" + "\n---\n".join(
                f"{i + 1}. {s[:100]}{'...' if len(s) > 100 else ''}"
                for i, s in enumerate(statements)
            )
        )
        result = _wrap_error(preview, is_warning=True)
        _log_response("postgresql_script", result, (time.time() - start_time) * 1000)
        return result

    results: list[dict] = []
    for i, stmt in enumerate(statements, 1):
        try:
            if db.is_select_query(stmt):
                stmt_results = db.execute_query(stmt)
                results.append({
                    "statement": i,
                    "type": "SELECT",
                    "rows": _json_dumps(stmt_results, indent=2),
                })
            else:
                status = db.execute_command(stmt)
                results.append({"statement": i, "type": "MODIFY", "status": status})
        except Exception as e:
            logger.error("Statement %d failed: %s", i, e)
            results.append({"statement": i, "type": "ERROR", "error": str(e)})

    result = _wrap_result(results)
    _log_response("postgresql_script", result, (time.time() - start_time) * 1000)
    return result


# ---------------------------------------------------------------------------
# Tool: postgresql_list_tables
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_list_tables(schema: str = "public") -> dict:
    """List all tables in the database. Returns table name, schema, and estimated rows.

    Args:
        schema: Schema name (default: public). Use '*' for all schemas.
    """
    start_time = time.time()
    _log_request("postgresql_list_tables", {"schema": schema})

    db = _get_db()

    try:
        if schema == "*":
            sql = """
                SELECT schemaname, relname as table_name, n_live_tup as estimated_rows
                FROM pg_stat_user_tables
                ORDER BY schemaname, relname;
            """
            rows = db.execute_query(sql)
        else:
            sql = """
                SELECT schemaname, relname as table_name, n_live_tup as estimated_rows
                FROM pg_stat_user_tables
                WHERE schemaname = %(s)s
                ORDER BY relname;
            """
            rows = db.execute_query(sql, params={"s": schema})
        result = _wrap_result(rows)
        _log_response("postgresql_list_tables", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_list_tables failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_list_tables", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# Tool: postgresql_table_schema
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_table_schema(
    table_name: str,
    schema: str = "public",
) -> dict:
    """Get table structure: column name, data type, nullable, default value, primary key.

    Args:
        table_name: Table name to get schema for.
        schema: Schema name (default: public).
    """
    start_time = time.time()
    _log_request("postgresql_table_schema", {"table_name": table_name, "schema": schema})

    db = _get_db()

    if not table_name:
        result = _wrap_error("table_name is required")
        _log_response("postgresql_table_schema", result, (time.time() - start_time) * 1000)
        return result

    sql = """
        SELECT
            ordinal_position AS ordinal,
            column_name AS column_name,
            data_type AS data_type,
            character_maximum_length AS max_length,
            numeric_precision AS precision,
            is_nullable AS nullable,
            column_default AS column_default,
            CASE
                WHEN pk.constraint_type = 'PRIMARY KEY' THEN true
                ELSE false
            END AS is_primary_key
        FROM information_schema.columns c
        LEFT JOIN (
            SELECT kcu.table_schema, kcu.table_name, kcu.column_name, tc.constraint_type
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
                ON tc.constraint_name = kcu.constraint_name
                AND tc.table_schema = kcu.table_schema
            WHERE tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE', 'FOREIGN KEY')
        ) pk ON c.table_schema = pk.table_schema
            AND c.table_name = pk.table_name
            AND c.column_name = pk.column_name
        WHERE c.table_schema = %(s)s
          AND c.table_name = %(t)s
        ORDER BY c.ordinal_position;
    """

    try:
        rows = db.execute_query(sql, params={"s": schema, "t": table_name})
        result = _wrap_result(rows)
        _log_response("postgresql_table_schema", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_table_schema failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_table_schema", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# Tool: postgresql_column_comments
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_column_comments(
    table_name: str,
    schema: str = "public",
) -> dict:
    """Get column comments (descriptions) for a table.

    Args:
        table_name: Table name to get column comments for.
        schema: Schema name (default: public).
    """
    start_time = time.time()
    _log_request("postgresql_column_comments", {"table_name": table_name, "schema": schema})

    db = _get_db()

    if not table_name:
        result = _wrap_error("table_name is required")
        _log_response("postgresql_column_comments", result, (time.time() - start_time) * 1000)
        return result

    sql = """
        SELECT
            c.column_name AS column_name,
            pgd.description AS comment
        FROM information_schema.columns c
        LEFT JOIN pg_catalog.pg_statio_all_tables st
            ON c.table_schema = st.schemaname
            AND c.table_name = st.relname
        LEFT JOIN pg_catalog.pg_description pgd
            ON st.relid = pgd.objoid
            AND c.ordinal_position = pgd.objsubid
        WHERE c.table_schema = %(s)s
          AND c.table_name = %(t)s
        ORDER BY c.ordinal_position;
    """

    try:
        rows = db.execute_query(sql, params={"s": schema, "t": table_name})
        filtered = [r for r in rows if r.get("column_name")]
        result = _wrap_result(filtered)
        _log_response("postgresql_column_comments", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_column_comments failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_column_comments", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# Tool: postgresql_table_constraints
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_table_constraints(
    table_name: str,
    schema: str = "public",
) -> dict:
    """Get table constraints: primary key, foreign key, unique, check constraints.

    Args:
        table_name: Table name to get constraints for.
        schema: Schema name (default: public).
    """
    start_time = time.time()
    _log_request("postgresql_table_constraints", {"table_name": table_name, "schema": schema})

    db = _get_db()

    if not table_name:
        result = _wrap_error("table_name is required")
        _log_response("postgresql_table_constraints", result, (time.time() - start_time) * 1000)
        return result

    sql = """
        SELECT
            tc.constraint_name AS constraint_name,
            tc.constraint_type AS constraint_type,
            string_agg(kcu.column_name, ', ' ORDER BY kcu.ordinal_position) AS columns,
            tc.match_option AS match_option,
            rc.delete_rule AS on_delete,
            rc.update_rule AS on_update,
            fkc.table_name AS referenced_table,
            string_agg(fkc.column_name, ', ' ORDER BY fkc.ordinal_position) AS referenced_columns
        FROM information_schema.table_constraints tc
        LEFT JOIN information_schema.key_column_usage kcu
            ON tc.constraint_name = kcu.constraint_name
            AND tc.table_schema = kcu.table_schema
        LEFT JOIN information_schema.referential_constraints rc
            ON tc.constraint_name = rc.constraint_name
            AND tc.table_schema = rc.constraint_schema
        LEFT JOIN (
            SELECT
                kcu.table_schema, kcu.table_name, kcu.constraint_name,
                kcu.column_name, kcu.ordinal_position,
                ccu.table_name AS table_name, ccu.column_name AS column_name
            FROM information_schema.key_column_usage kcu
            JOIN information_schema.constraint_column_usage ccu
                ON kcu.constraint_name = ccu.constraint_name
                AND kcu.table_schema = ccu.table_schema
        ) fkc ON tc.constraint_name = fkc.constraint_name
            AND tc.table_schema = fkc.table_schema
        WHERE tc.table_schema = %(s)s
          AND tc.table_name = %(t)s
        GROUP BY
            tc.constraint_name, tc.constraint_type, tc.match_option,
            rc.delete_rule, rc.update_rule,
            fkc.table_name, fkc.column_name
        ORDER BY
            CASE tc.constraint_type
                WHEN 'PRIMARY KEY' THEN 1
                WHEN 'UNIQUE' THEN 2
                WHEN 'FOREIGN KEY' THEN 3
                WHEN 'CHECK' THEN 4
            END,
            tc.constraint_name;
    """

    try:
        rows = db.execute_query(sql, params={"s": schema, "t": table_name})
        result = _wrap_result(rows)
        _log_response("postgresql_table_constraints", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_table_constraints failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_table_constraints", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# Tool: postgresql_paginate
# ---------------------------------------------------------------------------

@mcp.tool()
def postgresql_paginate(
    table_name: str,
    page: int = 1,
    page_size: int = 50,
    columns: str = "*",
    where: str | None = None,
    order_by: str | None = None,
) -> dict:
    """Paginated query of table records. Returns records and total count.

    Args:
        table_name: Table name to query.
        page: Page number (starting from 1).
        page_size: Number of records per page (default: 50, max: 1000).
        columns: Comma-separated column names (default: all columns '*').
        where: WHERE clause without 'WHERE' keyword (optional).
        order_by: ORDER BY clause without 'ORDER BY' keyword (optional).
    """
    start_time = time.time()
    _log_request("postgresql_paginate", {
        "table_name": table_name, "page": page, "page_size": page_size,
        "columns": columns, "where": where, "order_by": order_by,
    })

    db = _get_db()

    if not table_name:
        result = _wrap_error("table_name is required")
        _log_response("postgresql_paginate", result, (time.time() - start_time) * 1000)
        return result

    if not isinstance(page, int) or page < 1:
        page = 1
    if not isinstance(page_size, int) or page_size < 1 or page_size > 1000:
        page_size = 50

    offset = (page - 1) * page_size

    def _sanitize_cols(cols: str) -> str:
        if cols == "*":
            return "*"
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ *,")
        return "".join(c for c in cols if c in allowed)

    safe_cols = _sanitize_cols(columns)

    count_sql = f"SELECT COUNT(*) AS total FROM {table_name}"
    data_sql = f"SELECT {safe_cols} FROM {table_name}"

    if where:
        count_sql += f" WHERE {where}"
        data_sql += f" WHERE {where}"

    if order_by:
        safe_order = _sanitize_cols(order_by).upper()
        for dir_kw in (" DESC", " ASC"):
            if dir_kw in safe_order:
                safe_order = safe_order.replace(dir_kw, "")
        data_sql += f" ORDER BY {safe_order}"

    data_sql += f" LIMIT {page_size} OFFSET {offset}"

    try:
        count_result = db.execute_query(count_sql)
        total = count_result[0]["total"] if count_result else 0
        rows = db.execute_query(data_sql)

        result = _wrap_result({
            "table": table_name,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size if page_size > 0 else 0,
            "records": rows,
        })
        _log_response("postgresql_paginate", result, (time.time() - start_time) * 1000)
        return result
    except Exception as e:
        logger.exception("postgresql_paginate failed")
        result = _wrap_error(str(e))
        _log_response("postgresql_paginate", result, (time.time() - start_time) * 1000)
        return result


# ---------------------------------------------------------------------------
# SQL Helpers
# ---------------------------------------------------------------------------

def _split_sql_statements(sql: str) -> list[str]:
    """Split SQL script into individual statements."""
    statements: list[str] = []
    current: list[str] = []
    in_single_quote = False
    in_double_quote = False

    for char in sql:
        if char == "'" and not in_double_quote:
            in_single_quote = not in_single_quote
        elif char == '"' and not in_single_quote:
            in_double_quote = not in_double_quote
        elif char == ";" and not in_single_quote and not in_double_quote:
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
        else:
            current.append(char)

    remainder = "".join(current).strip()
    if remainder:
        statements.append(remainder)

    return statements


def _filter_comments(statements: list[str]) -> list[str]:
    """Remove empty statements and pure comment blocks."""
    filtered: list[str] = []
    for stmt in statements:
        lines = stmt.split("\n")
        has_content = False
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("--") and not stripped.startswith("/*"):
                has_content = True
                break
        if has_content:
            filtered.append(stmt)
    return filtered


# ---------------------------------------------------------------------------
# Database initialization
# ---------------------------------------------------------------------------

def init_db(config: PostgresConfig | None = None) -> DatabaseManager:
    """Initialize the database manager. Called by main()."""
    global _db_manager
    if config is None:
        config = load_config()
    _db_manager = DatabaseManager(config)
    logger.info("Connected to PostgreSQL database: %s", config.database)
    return _db_manager


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Main entry point. Parse args and start the server."""
    parser = argparse.ArgumentParser(description="PostgreSQL MCP Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=9036, help="Port to listen on")
    parser.add_argument("--log-level", default="info", choices=["debug", "info", "warning", "error"], help="Logging level")
    args = parser.parse_args()

    # Configure logging with debug support for requests/responses
    log_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    log_level = getattr(logging, args.log_level.upper(), logging.INFO)

    # Main logger
    logging.basicConfig(level=log_level, format=log_format)

    # Request/Response debug loggers
    if log_level == logging.DEBUG:
        logging.getLogger("mcp_postgresql.requests").setLevel(logging.DEBUG)
        logging.getLogger("mcp_postgresql.responses").setLevel(logging.DEBUG)
        # Use separate handlers to avoid mixing with main log
        requests_logger = logging.getLogger("mcp_postgresql.requests")
        responses_logger = logging.getLogger("mcp_postgresql.responses")
        for handler in logging.getLogger("").handlers:
            if requests_logger.handlers:
                break
            requests_logger.addHandler(handler)
            responses_logger.addHandler(handler)
            requests_logger.propagate = False
            responses_logger.propagate = False

    logger.info("Starting PostgreSQL MCP server on %s:%d (log level: %s)", args.host, args.port, args.log_level)

    # Initialize database
    try:
        config = load_config()
    except ValueError as e:
        logger.error("Failed to load config: %s", e)
        sys.exit(1)

    init_db(config)

    # Run the MCP server with uvicorn
    app = mcp.streamable_http_app()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()