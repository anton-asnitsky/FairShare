"""What every store can do, and how a record becomes a stored row.

A row holds only text, whole numbers, true/false and nothing, so NocoDB, SQLite and the memory
copy store the same values: times as fixed UTC text, days as text, lists as JSON text.
"""

import json
from abc import ABC, abstractmethod
from datetime import UTC, date, datetime
from typing import Any

from fairshare.model import Column, InvalidRecord, Kind, Record, StoreName, Table, entities_of

TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

OTHER_VERSION = "The data belongs to another version of FairShare. This version needs its own new, empty tables."

Row = dict[str, Any]


class StoreError(Exception):
    """Anything that went wrong in a store. Messages never hold a stored value."""


class StoreUnavailable(StoreError):
    """Nothing was read or saved."""


class OutcomeUnknown(StoreError):
    """The save may or may not have happened: look the record up by its key first (BR11.3)."""


class Conflict(StoreError):
    """A different record already has this key."""


class DamagedData(StoreError):
    """The stored data breaks a rule: two records with one key, or a wrong value."""


class WrongTables(StoreError):
    """The tables are not the ones this version needs, or belong to another copy."""


# --- Records and rows ----------------------------------------------------------------------------


def encode(column: Column, value: Any) -> Any:
    if value is None:
        return None
    match column.kind:
        case Kind.TIME:
            return value.astimezone(UTC).strftime(TIME_FORMAT)
        case Kind.DATE:
            return value.isoformat()
        case Kind.LIST:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        case Kind.TEXT | Kind.LONG_TEXT:
            return str(value)
    return value


def decode(column: Column, value: Any) -> Any:
    if value is None:
        return None
    match column.kind:
        case Kind.TIME:
            return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=UTC)
        case Kind.DATE:
            return date.fromisoformat(value)
        case Kind.LIST:
            return json.loads(value)
        case Kind.BOOLEAN if type(value) is int and value in (0, 1):  # SQLite and NocoDB
            return bool(value)
    return value


def to_row(record: Record) -> Row:
    return {name: encode(column, getattr(record, name)) for name, column in record.table.columns.items()}


def from_row[R: Record](entity: type[R], row: Row) -> R:
    try:
        return entity(**{name: decode(col, row[name]) for name, col in entity.table.columns.items()})
    except (InvalidRecord, KeyError, TypeError, ValueError) as error:
        raise DamagedData(f"A stored {entity.__name__} has a wrong or missing value.") from error


def key_of(record: Record) -> Row:
    return {name: getattr(record, name) for name in record.table.key}


# --- The interface -------------------------------------------------------------------------------


class Store(ABC):
    """Reads and writes records of the entities that belong to this store."""

    def __init__(self, name: StoreName) -> None:
        self.name = name
        self.entities = entities_of(name)
        self.writes = 0  # changes made so far; tells recovery whether it did anything

    # What the components use

    def get[R: Record](self, entity: type[R], **key: Any) -> R | None:
        found = self.find(entity, **key)
        if len(found) > 1:
            raise DamagedData(f"Two {entity.__name__} records have the same key.")
        return found[0] if found else None

    def find[R: Record](self, entity: type[R], **equals: Any) -> list[R]:
        """All records with these values, oldest first."""
        return [from_row(entity, row) for _, row in self._select(entity.table, equals)]

    def insert_once[R: Record](self, record: R) -> R:
        """Saves the record, or returns the equal one that is already there."""
        table = record.table
        existing = self.get(type(record), **key_of(record))
        if existing is not None:
            if existing != record:
                raise Conflict(f"A different {table.name} already has this key.")
            return existing
        for name in table.unique:
            value = getattr(record, name)
            if value is not None and self._select(table, {name: value}):
                raise Conflict(f"Another {table.name} already has this {name}.")
        self._save(record, lambda: self._insert(table, to_row(record)))
        return record

    def update[R: Record](self, record: R) -> R:
        """Replaces the record with the same key."""
        rows = self._select(record.table, key_of(record))
        if len(rows) != 1:
            raise DamagedData(f"There is not exactly one {record.table.name} to change.")
        row_id, before = rows[0]
        after = to_row(record)
        if {name: before.get(name) for name in after} != after:
            self._save(record, lambda: self._update(record.table, row_id, after))
        return record

    def remove(self, record: Record) -> None:
        for row_id, _ in self._select(record.table, key_of(record)):
            self._delete(record.table, row_id)
            self.writes += 1

    def _save(self, record: Record, write: Any) -> None:
        try:
            write()
        except OutcomeUnknown:
            if not self._is_saved(record):
                raise
        self.writes += 1

    def _is_saved(self, record: Record) -> bool:
        try:
            return self.get(type(record), **key_of(record)) == record
        except StoreError:
            return False

    def _select(self, table: Table, equals: Row) -> list[tuple[Any, Row]]:
        wanted = {name: encode(table.columns[name], value) for name, value in equals.items()}
        rows = self._rows(table, wanted)
        # Checked again here, so no store can answer more loosely than another.
        return [(row_id, row) for row_id, row in rows if all(row.get(n) == v for n, v in wanted.items())]

    # What each store provides

    @abstractmethod
    def prepare(self) -> None:
        """Creates missing tables; raises WrongTables if one does not match."""

    @abstractmethod
    def check(self) -> None:
        """Raises StoreUnavailable if the store does not answer."""

    @abstractmethod
    def _rows(self, table: Table, wanted: Row) -> list[tuple[Any, Row]]: ...

    @abstractmethod
    def _insert(self, table: Table, row: Row) -> None: ...

    @abstractmethod
    def _update(self, table: Table, row_id: Any, row: Row) -> None: ...

    @abstractmethod
    def _delete(self, table: Table, row_id: Any) -> None: ...
