"""A copy in memory, for tests. It keeps rows, so it checks the same values as the real stores."""

from itertools import count
from typing import Any

from fairshare.model import StoreName, Table
from fairshare.record_store.base import Row, Store


class MemoryStore(Store):
    def __init__(self, name: StoreName = StoreName.TABLES) -> None:
        super().__init__(name)
        self.tables: dict[str, dict[int, Row]] = {}
        self._ids = count(1)

    def prepare(self) -> None:
        for entity in self.entities:
            self.tables.setdefault(entity.table.name, {})

    def check(self) -> None:
        """Memory always answers."""

    def _rows(self, table: Table, wanted: Row) -> list[tuple[Any, Row]]:
        return [(row_id, dict(row)) for row_id, row in self.tables[table.name].items()]

    def _insert(self, table: Table, row: Row) -> None:
        self.tables[table.name][next(self._ids)] = dict(row)

    def _update(self, table: Table, row_id: Any, row: Row) -> None:
        self.tables[table.name][row_id] = dict(row)

    def _delete(self, table: Table, row_id: Any) -> None:
        del self.tables[table.name][row_id]
