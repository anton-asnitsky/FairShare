"""RecordStore: the only code that reads and writes stored data."""

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from fairshare.model import SCHEMA_VERSION, Record, ServiceInfo, StoreName
from fairshare.record_store.base import (
    Conflict,
    DamagedData,
    OutcomeUnknown,
    Store,
    StoreError,
    StoreUnavailable,
    WrongTables,
)
from fairshare.record_store.nocodb import NocoDbStore
from fairshare.record_store.private import SqliteStore
from fairshare.settings import StoreSettings

__all__ = [
    "Conflict", "DamagedData", "OutcomeUnknown", "RecordStore", "StoreError", "StoreUnavailable",
    "WrongTables", "open_record_store",
]  # fmt: skip

INFO_KEY = "service"


class RecordStore:
    """Sends each record to its store, and lets one change happen at a time (BR11.3)."""

    def __init__(self, tables: Store, private: Store) -> None:
        self.tables = tables
        self.private = private
        self._change = RLock()

    @contextmanager
    def one_change(self) -> Iterator[None]:
        """Never hold this while waiting for an AI model."""
        with self._change:
            yield

    @property
    def writes(self) -> int:
        return self.tables.writes + self.private.writes

    def store_of(self, entity: type[Record] | Record) -> Store:
        return self.tables if entity.table.store is StoreName.TABLES else self.private

    def get[R: Record](self, entity: type[R], **key: Any) -> R | None:
        return self.store_of(entity).get(entity, **key)

    def find[R: Record](self, entity: type[R], **equals: Any) -> list[R]:
        return self.store_of(entity).find(entity, **equals)

    def insert_once[R: Record](self, record: R) -> R:
        return self.store_of(record).insert_once(record)

    def update[R: Record](self, record: R) -> R:
        return self.store_of(record).update(record)

    def remove(self, record: Record) -> None:
        self.store_of(record).remove(record)


def claim(tables: Store, owner_id: str) -> None:
    """Marks the tables as belonging to this copy, or refuses those of another one (BR11.9)."""
    mine = ServiceInfo(infoKey=INFO_KEY, ownerId=owner_id, schemaVersion=SCHEMA_VERSION)
    found = tables.get(ServiceInfo, infoKey=INFO_KEY)
    if found is None:
        tables.insert_once(mine)
        found = tables.get(ServiceInfo, infoKey=INFO_KEY)  # finds a second copy that started at once
    if found is None or found.ownerId != owner_id:
        raise WrongTables("The tables belong to another copy of FairShare.")
    if found.schemaVersion != SCHEMA_VERSION:
        raise WrongTables("The tables belong to another version of FairShare.")


@contextmanager
def only_writer(data_dir: Path) -> Iterator[str]:
    """Holds the lock on the private store and gives the name of this copy (BR11.9)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / "owner").open("a+") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)  # ends with the process, also after a crash
        except BlockingIOError as error:
            raise WrongTables("Another FairShare process is using this data.") from error
        file.seek(0)
        owner_id = file.read().strip()
        if not owner_id:
            owner_id = uuid4().hex
            file.write(owner_id)
            file.flush()
        yield owner_id


@contextmanager
def open_record_store(settings: StoreSettings) -> Iterator[RecordStore]:
    """Both stores, checked and owned. They stay open for the length of the block."""
    with only_writer(settings.data_dir) as owner_id:
        private = SqliteStore(settings.data_dir / "private.sqlite3")
        tables = NocoDbStore(settings.nocodb_url, settings.nocodb_email, settings.nocodb_password, settings.base)
        try:
            private.prepare()
            tables.prepare()
            claim(tables, owner_id)
            yield RecordStore(tables, private)
        finally:
            private.close()
            tables.close()
