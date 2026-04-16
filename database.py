"""
core/database.py
----------------
Handles the SQLite connection and basic query helpers.
No ORM — every query is written by hand.
"""

import sqlite3
import logging
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


class DatabaseError(Exception):
    """Raised for all database-level errors."""


class Database:
    """Thin wrapper around sqlite3. Handles connection, transactions, and basic queries."""

    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self._conn = None

    def connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._apply_schema()
        logger.info("Connected to %s", self.db_path)

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.close()

    def _apply_schema(self):
        schema_path = Path(__file__).parent / "schema.sql"
        if not schema_path.exists():
            raise DatabaseError(f"Schema file not found: {schema_path}")
        sql = schema_path.read_text(encoding="utf-8")
        with self.transaction():
            self._conn.executescript(sql)

    @property
    def conn(self):
        if self._conn is None:
            raise DatabaseError("Not connected. Call .connect() first.")
        return self._conn

    @contextmanager
    def transaction(self):
        """Run a block inside a transaction. Rolls back automatically on error."""
        try:
            yield
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def execute(self, sql, params=()):
        try:
            cursor = self.conn.execute(sql, params)
            self.conn.commit()
            return cursor
        except sqlite3.IntegrityError as e:
            raise DatabaseError(f"Integrity error: {e}") from e
        except sqlite3.OperationalError as e:
            raise DatabaseError(f"Operational error: {e}") from e

    def executemany(self, sql, params_seq):
        try:
            cursor = self.conn.executemany(sql, params_seq)
            self.conn.commit()
            return cursor
        except sqlite3.Error as e:
            self.conn.rollback()
            raise DatabaseError(str(e)) from e

    def fetchone(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def fetchall(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def last_insert_id(self):
        row = self.fetchone("SELECT last_insert_rowid() AS id")
        return row["id"]

    def table_exists(self, name):
        row = self.fetchone(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        )
        return row is not None

    def row_count(self, table):
        row = self.fetchone(f"SELECT COUNT(*) AS n FROM {table}")
        return row["n"]
