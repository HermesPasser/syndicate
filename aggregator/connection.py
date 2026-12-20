from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

sqlite3.register_adapter(datetime, lambda date: date.isoformat())
sqlite3.register_converter(
    "datetime", lambda date_bytes: datetime.fromisoformat(date_bytes.decode("utf8"))
)

Row = dict[str, Any]


class Connection:
    """Thin wrapper around sqlite3.

    Statements outside of `transaction()` are committed right away
    (autocommit). Inside it everything is committed (or rolled back) at once.
    """

    def __init__(self, database_file: str = ":memory:"):
        self._conn = sqlite3.connect(
            database_file,
            detect_types=sqlite3.PARSE_DECLTYPES,
            isolation_level=None,
        )
        self._conn.row_factory = Connection._dict_factory
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._transaction_depth = 0

    def execute(self, query: str, args: tuple | dict = ()) -> sqlite3.Cursor:
        return self._conn.execute(query, args)

    def execut_emany(self, query: str, args: Iterable[tuple | dict]) -> sqlite3.Cursor:
        return self._conn.executemany(query, args)

    def fetch_one(self, query: str, args: tuple | dict = ()) -> Row | None:
        return self._conn.execute(query, args).fetchone()

    def fetch_all(self, query: str, args: tuple | dict = ()) -> list[Row]:
        return self._conn.execute(query, args).fetchall()

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        """Groups statements in one transaction. Nested calls join the outer one."""
        if self._transaction_depth > 0:
            self._transaction_depth += 1
            try:
                yield self
            finally:
                self._transaction_depth -= 1
            return

        self._conn.execute("BEGIN")
        self._transaction_depth = 1
        try:
            yield self
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")
        finally:
            self._transaction_depth = 0

    def close(self):
        self._conn.close()

    @staticmethod
    def _dict_factory(cursor: sqlite3.Cursor, row: tuple) -> Row:
        fields = [column[0] for column in cursor.description]
        return dict(zip(fields, row, strict=True))

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn
