"""Stores for the tests: memory, SQLite in a temporary folder, and the throwaway NocoDB."""

import io
import logging
import os
from uuid import uuid4

import httpx
import pytest

from fairshare.model import StoreName
from fairshare.record_store.memory import MemoryStore
from fairshare.record_store.nocodb import NocoDbStore
from fairshare.record_store.private import SqliteStore


class TestTables:
    """Makes stores on bases of the throwaway NocoDB, and throws the bases away."""

    __test__ = False

    def __init__(self) -> None:
        self.url = os.environ["TEST_NOCODB_URL"]
        self.login = {
            "email": os.environ["TEST_NOCODB_EMAIL"],
            "password": os.environ["TEST_NOCODB_PASSWORD"],
        }
        self.bases: set[str] = set()

    def new_base(self) -> str:
        name = f"test-{uuid4().hex}"
        self.bases.add(name)
        return name

    def store(self, base: str) -> NocoDbStore:
        store = NocoDbStore(self.url, self.login["email"], self.login["password"], base)
        store.prepare()
        return store

    def client(self) -> httpx.Client:
        token = httpx.post(f"{self.url}/api/v1/auth/user/signin", json=self.login, timeout=30).json()["token"]
        return httpx.Client(base_url=self.url, timeout=30, headers={"xc-auth": token})

    def throw_away(self) -> None:
        with self.client() as client:
            for base in client.get("/api/v2/meta/bases/", params={"limit": 1000}).json()["list"]:
                if base["title"] in self.bases:
                    client.delete(f"/api/v2/meta/bases/{base['id']}")


@pytest.fixture
def capture_logs():
    """Everything the service logs, as one text."""
    lines = io.StringIO()
    handler = logging.StreamHandler(lines)
    logger = logging.getLogger("fairshare")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    yield lines.getvalue
    logger.removeHandler(handler)


@pytest.fixture
def nocodb():
    tables = TestTables()
    yield tables
    tables.throw_away()


@pytest.fixture(params=["memory", pytest.param("nocodb", marks=pytest.mark.nocodb)])
def tables(request):
    """The same tests run against both, so the memory copy cannot be more forgiving."""
    if request.param == "memory":
        store = MemoryStore()
        store.prepare()
        return store
    nocodb = request.getfixturevalue("nocodb")
    return nocodb.store(nocodb.new_base())


@pytest.fixture(params=["memory", "sqlite"])
def private(request, tmp_path):
    store = MemoryStore(StoreName.PRIVATE) if request.param == "memory" else SqliteStore(tmp_path / "p.sqlite3")
    store.prepare()
    yield store
    if request.param == "sqlite":
        store.close()
