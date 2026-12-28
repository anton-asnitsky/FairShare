"""The private store: one SQLite file on this PC, outside NocoDB (ADR-007)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any

from fairshare.model import SCHEMA_VERSION, Kind, StoreName, Table
from fairshare.record_store.base import (
    OTHER_VERSION,
    Conflict,
    Row,
    Store,
    StoreUnavailable,
    WrongTables,
)

SQL_TYPES = {Kind.INTEGER: "INTEGER", Kind.BOOLEAN: "INTEGER"}  # everything else is TEXT


class SqliteStore(Store):
    def __init__(self, path: Path) -> None:
        super().__init__(StoreName.PRIVATE)
        self._lock = Lock()
        with self._errors():
            self._db = sqlite3.connect(path, check_same_thread=False, autocommit=True, timeout=5)

    def close(self) -> None:
        self._db.close()

    def prepare(self) -> None:
        self._check_version()
        for entity in self.entities:
            table = entity.table
            expected = {n: SQL_TYPES.get(c.kind, "TEXT") for n, c in table.columns.items()}
            found = {row[1]: row[2] for row in self._run(f'PRAGMA table_info("{table.name}")')}
            if not found:
                self._create(table, expected)
            elif found != expected:
                raise WrongTables(f"The private table {table.name} does not match this version.")

    def _check_version(self) -> None:
        """Before anything is made, so that data of piece 1 stays as it was (BR11.9). Piece 1 wrote no number."""
        if not self._run("SELECT name FROM sqlite_schema LIMIT 1"):
            self._run(f"PRAGMA user_version = {SCHEMA_VERSION}")  # first, so that a stop does no harm
        elif self._run("PRAGMA user_version") != [(SCHEMA_VERSION,)]:
            raise WrongTables(OTHER_VERSION)

    def _create(self, table: Table, types: dict[str, str]) -> None:
        parts = [f'"{n}" {t}{" NOT NULL" if table.columns[n].required else ""}' for n, t in types.items()]
        parts.append(f"UNIQUE ({_names(table.key)})")
        parts += [f'UNIQUE ("{name}")' for name in table.unique]
        self._run(f'CREATE TABLE "{table.name}" ({", ".join(parts)}) STRICT')

    def check(self) -> None:
        self._run("SELECT 1")

    # Table and column names come from model.py; all values are passed separately.

    def _rows(self, table: Table, wanted: Row) -> list[tuple[Any, Row]]:
        where = " AND ".join(f'"{name}" IS ?' for name in wanted) or "1"
        sql = f'SELECT rowid, {_names(table.columns)} FROM "{table.name}" WHERE {where} ORDER BY rowid'  # noqa: S608
        rows = self._run(sql, *wanted.values())
        return [(row[0], dict(zip(table.columns, row[1:], strict=True))) for row in rows]

    def _insert(self, table: Table, row: Row) -> None:
        marks = ", ".join("?" for _ in row)
        self._run(f'INSERT INTO "{table.name}" ({_names(row)}) VALUES ({marks})', *row.values())  # noqa: S608

    def _update(self, table: Table, row_id: Any, row: Row) -> None:
        changes = ", ".join(f'"{name}" = ?' for name in row)
        self._run(f'UPDATE "{table.name}" SET {changes} WHERE rowid = ?', *row.values(), row_id)  # noqa: S608

    def _delete(self, table: Table, row_id: Any) -> None:
        self._run(f'DELETE FROM "{table.name}" WHERE rowid = ?', row_id)  # noqa: S608

    def _run(self, sql: str, *values: Any) -> list[tuple[Any, ...]]:
        with self._lock, self._errors():
            return self._db.execute(sql, values).fetchall()

    @contextmanager
    def _errors(self) -> Iterator[None]:
        # SQLite saves a statement completely or not at all, so a failure means "not saved".
        try:
            yield
        except sqlite3.IntegrityError as error:
            raise Conflict("A private record already has this key.") from error
        except sqlite3.Error as error:
            raise StoreUnavailable("The private store does not answer.") from error


def _names(names: Any) -> str:
    return ", ".join(f'"{name}"' for name in names)
