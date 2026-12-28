"""Things most tests need: a clock to move, invented accounts, and a loaded building."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from fairshare.load import load, read_building_data
from fairshare.model import StoreName, TelegramLink
from fairshare.record_store import RecordStore
from fairshare.record_store.base import Store
from fairshare.record_store.memory import MemoryStore
from fairshare.record_store.private import SqliteStore

START = datetime(2026, 12, 28, 8, 0, tzinfo=UTC)

# Clearly not real Telegram numbers.
HEAD = "900000000"  # the committee head has no apartment here
STRANGER = "999999999"


def account(apartment: int) -> str:
    """The invented account of the resident of this apartment."""
    return f"9000000{apartment:02d}"


class MovedClock:
    def __init__(self, now: datetime = START) -> None:
        self.time = now

    def now(self) -> datetime:
        return self.time

    def move(self, **step: float) -> None:
        self.time += timedelta(**step)


def links(now: datetime = START) -> list[TelegramLink]:
    return [TelegramLink(telegramAccount=account(n), residentId=f"res-{n:02d}", linkedAt=now) for n in range(1, 11)]


def loaded_store(tables: Store | None = None, private: Store | Path | None = None) -> RecordStore:
    """The invented building and one linked account for each apartment."""
    tables = tables or MemoryStore()
    if isinstance(private, Path):
        private = SqliteStore(private)
    private = private or MemoryStore(StoreName.PRIVATE)
    tables.prepare()
    private.prepare()
    store = RecordStore(tables, private)
    load(store, read_building_data(), links())
    return store
