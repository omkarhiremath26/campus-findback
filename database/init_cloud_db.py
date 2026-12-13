"""
Initialize FINDBACK tables, indexes, and triggers on a managed cloud MySQL/MariaDB database
(e.g., Aiven, Railway, TiDB Cloud) using the active environment variables.
"""

import os
import sys
import pymysql

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.db_connection import get_db_connection


def load_table_statements(schema_path):
    """Parse schema.sql into executable DDL/trigger statements, respecting DELIMITER directives."""
    with open(schema_path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()

    delimiter = ";"
    buffer = []
    statements = []

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("--"):
            continue

        if stripped.upper().startswith("DELIMITER "):
            delimiter = stripped.split(None, 1)[1].strip()
            continue

        buffer.append(raw_line)
        joined = "".join(buffer).rstrip()

        if joined.endswith(delimiter):
            stmt = joined[: -len(delimiter)].strip()
            buffer = []
            if not stmt:
                continue

            upper = stmt.upper()
            if (
                upper.startswith("DROP DATABASE")
                or upper.startswith("CREATE DATABASE")
                or upper.startswith("USE ")
            ):
                continue

            if upper.startswith("CREATE TABLE ") and not upper.startswith("CREATE TABLE IF NOT EXISTS "):
                stmt = "CREATE TABLE IF NOT EXISTS " + stmt[len("CREATE TABLE "):]

            statements.append(stmt)

    if buffer:
        leftover = "".join(buffer).strip()
        if leftover:
            statements.append(leftover)

    return statements


def init_cloud_schema():
    schema_path = os.path.join(PROJECT_ROOT, "schema.sql")
    statements = load_table_statements(schema_path)

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            for stmt in statements:
                try:
                    cursor.execute(stmt)
                except pymysql.err.OperationalError as exc:
                    # 1061 = Duplicate key name (index already exists)
                    # 1359 = Trigger already exists
                    if exc.args and exc.args[0] in (1061, 1359):
                        continue
                    raise
        conn.commit()
        print(f"Successfully initialized {len(statements)} schema statements.")
    finally:
        conn.close()


if __name__ == "__main__":
    init_cloud_schema()
