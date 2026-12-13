"""MariaDB / MySQL connection and query helpers using PyMySQL."""

from contextlib import contextmanager
import ssl
import pymysql
import pymysql.cursors
from config import Config


def _build_ssl_context():
    """Return a TLS context when DB_SSL=true for managed cloud databases."""
    if not Config.DB_SSL:
        return None
    ctx = ssl.create_default_context()
    if not Config.DB_SSL_VERIFY:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def get_db_connection():
    """Create and return a new MariaDB/MySQL connection with DictCursor and manual commits."""
    kwargs = {
        "host": Config.DB_HOST,
        "port": Config.DB_PORT,
        "user": Config.DB_USER,
        "password": Config.DB_PASSWORD,
        "database": Config.DB_NAME,
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }
    ssl_ctx = _build_ssl_context()
    if ssl_ctx is not None:
        kwargs["ssl"] = ssl_ctx
    return pymysql.connect(**kwargs)


@contextmanager
def db_transaction():
    """
    Context manager for safe multi-step database transactions.
    Automatically commits on success and rolls back if any error occurs.
    """
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_one(query, params=None):
    """Execute a SELECT query and return a single row as a dict (or None)."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchone()
    finally:
        conn.close()


def fetch_all(query, params=None):
    """Execute a SELECT query and return all rows as a list of dicts."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())
            return list(cursor.fetchall())
    finally:
        conn.close()


def execute_write(query, params=None):
    """Execute an INSERT, UPDATE, or DELETE query inside a committed transaction."""
    with db_transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.lastrowid


def test_db_connection():
    """Verify MariaDB/MySQL connectivity and return the active database name."""
    row = fetch_one("SELECT DATABASE() AS db_name, VERSION() AS db_version")
    return row
