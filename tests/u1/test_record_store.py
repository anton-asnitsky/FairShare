"""Storage (step 6): the same tests against memory, SQLite and a real NocoDB."""

import json
from dataclasses import replace

import httpx
import pytest

from fairshare.model import Charge, Report, StoreName, TelegramLink
from fairshare.record_store import (
    Conflict,
    DamagedData,
    OutcomeUnknown,
    RecordStore,
    StoreUnavailable,
    WrongTables,
    claim,
    only_writer,
)
from fairshare.record_store.backup import BackupProblem, backup, restore
from fairshare.record_store.base import to_row
from fairshare.record_store.memory import MemoryStore
from fairshare.record_store.nocodb import PAGE, NocoDbStore
from fairshare.record_store.private import SqliteStore
from tests.u1.samples import FULL, MINIMAL, NOW

LINK = TelegramLink(telegramAccount="100000001", residentId="res-01", linkedAt=NOW)
CHARGE = Charge(caseId=1, apartmentNumber=1, splitId="s-1-1", amount=35000)


# --- Written once under a key --------------------------------------------------------------------


def check_written_once(store, record, changed):
    assert store.insert_once(record) == record
    assert store.insert_once(record) == record  # a repeat adds nothing
    assert store.writes == 1
    with pytest.raises(Conflict):
        store.insert_once(changed)
    assert store.find(type(record)) == [record]
    assert store.update(changed) == changed
    assert store.update(changed) == changed  # no change, no write
    assert store.writes == 2
    assert store.find(type(record)) == [changed]
    store.remove(changed)
    assert store.find(type(record)) == []
    with pytest.raises(DamagedData):
        store.update(changed)


def test_br11_3_a_charge_is_written_once(tables):
    check_written_once(tables, CHARGE, replace(CHARGE, amount=0))


def test_br11_3_a_link_is_written_once(private):
    check_written_once(private, LINK, replace(LINK, residentId="res-02"))


def test_nfr8_a_second_record_with_the_same_message_key_is_refused(tables):
    report = next(r for r in FULL if isinstance(r, Report))
    tables.insert_once(report)
    with pytest.raises(Conflict):
        tables.insert_once(replace(report, reportId="another", answerMessageKey="tg-7"))
    with pytest.raises(Conflict):
        tables.insert_once(replace(report, reportId="another", messageKey="tg-7"))


def test_find_returns_all_matching_records_oldest_first(tables):
    for case_id, apartment in ((2, 1), (1, 3), (1, 1), (1, 2)):
        tables.insert_once(replace(CHARGE, caseId=case_id, apartmentNumber=apartment))
    assert [c.apartmentNumber for c in tables.find(Charge, caseId=1)] == [3, 1, 2]
    assert len(tables.find(Charge)) == 4
    assert tables.find(Charge, caseId=1, apartmentNumber=9) == []


def test_find_by_no_value(tables):
    unlinked = next(r for r in MINIMAL if isinstance(r, Report))
    linked = next(r for r in FULL if isinstance(r, Report))
    tables.insert_once(linked)
    tables.insert_once(unlinked)
    assert tables.find(Report, caseId=None) == [unlinked]


def test_nfr8_two_records_with_one_key_are_an_error():
    store = MemoryStore()
    store.prepare()
    for _ in range(2):
        store._insert(Charge.table, to_row(CHARGE))
    with pytest.raises(DamagedData):
        store.get(Charge, caseId=1, apartmentNumber=1)


def test_nfr11_the_private_store_survives_a_restart(tmp_path):
    first = SqliteStore(tmp_path / "p.sqlite3")
    first.prepare()
    first.insert_once(LINK)
    first.close()
    second = SqliteStore(tmp_path / "p.sqlite3")
    second.prepare()
    assert second.get(TelegramLink, telegramAccount="100000001") == LINK


# --- One writer (BR11.9) -------------------------------------------------------------------------


def test_br11_9_a_second_process_on_the_same_data_is_refused(tmp_path):
    with only_writer(tmp_path) as owner:
        with pytest.raises(WrongTables, match="Another FairShare process"), only_writer(tmp_path):
            pytest.fail("two writers at once")
    with only_writer(tmp_path) as again:
        assert again == owner


def test_br11_9_another_copy_cannot_use_the_same_tables(tables):
    claim(tables, "copy-a")
    claim(tables, "copy-a")
    with pytest.raises(WrongTables, match="another copy"):
        claim(tables, "copy-b")


# --- When NocoDB fails ---------------------------------------------------------------------------


class FakeNocoDb:
    """Answers like the real one for one table; `fail` decides about each change."""

    def __init__(self):
        self.rows, self.calls, self.fail = [], [], lambda request: None

    def __call__(self, request):
        path = request.url.path
        if path.endswith("/signin"):
            return httpx.Response(200, json={"token": "t"})
        if path.endswith("/tokens"):
            return httpx.Response(200, json={"list": [], "token": "t"})
        self.calls.append(request.method)
        failure = self.fail(request)
        if failure == "before":
            raise httpx.ConnectError("no connection")
        if request.method == "POST":
            self.rows.append({"Id": len(self.rows) + 1, **json.loads(request.content)})
        if failure == "after":
            raise httpx.ReadTimeout("no answer")
        if failure:
            return httpx.Response(failure, json={})
        return httpx.Response(200, json={"list": self.rows, "pageInfo": {"isLastPage": True}})


@pytest.fixture
def fake():
    server = FakeNocoDb()
    server.store = NocoDbStore("http://fake", "e", "p", "b", transport=httpx.MockTransport(server))
    server.store._table_ids = {"Charge": "c"}
    return server


def on_change(failure):
    return lambda request: failure if request.method == "POST" else None


def test_nfr10_no_connection_means_not_saved(fake):
    fake.fail = on_change("before")
    with pytest.raises(StoreUnavailable):
        fake.store.insert_once(CHARGE)
    assert fake.rows == []


@pytest.mark.parametrize("failure", ["after", 500])
def test_br11_3_an_unknown_result_is_looked_up_before_writing_again(fake, failure):
    fake.fail = on_change(failure)
    assert fake.store.insert_once(CHARGE) == CHARGE  # it was saved, and the look-up found it
    assert fake.calls == ["GET", "POST", "GET"]
    assert len(fake.rows) == 1


def test_br11_3_an_unknown_result_that_cannot_be_looked_up_is_reported(fake):
    fake.fail = lambda request: "after" if request.method == "POST" else 500 if fake.rows else None
    with pytest.raises(OutcomeUnknown):
        fake.store.insert_once(CHARGE)
    fake.fail = lambda request: None
    assert fake.store.insert_once(CHARGE) == CHARGE
    assert len(fake.rows) == 1


@pytest.mark.nocodb
def test_nfr8_every_page_of_a_long_list_is_read(nocodb):
    store = nocodb.store(nocodb.new_base())
    rows = [to_row(replace(CHARGE, caseId=n)) for n in range(1, PAGE * 2 + 2)]
    store._change("POST", store._records(Charge.table), rows)
    assert [c.caseId for c in store.find(Charge)] == list(range(1, PAGE * 2 + 2))


@pytest.mark.nocodb
def test_nfr10_a_token_that_was_removed_is_renewed_without_a_second_record(nocodb):
    """An empty answer without a sign-in would look like "no records"; it must never be believed."""
    base = nocodb.new_base()
    store = nocodb.store(base)
    store.insert_once(CHARGE)
    remove_token(nocodb, base)
    assert store.find(Charge) == [CHARGE]
    remove_token(nocodb, base)
    other = replace(CHARGE, apartmentNumber=2)
    store._change("POST", store._records(Charge.table), to_row(other))
    assert store.find(Charge) == [CHARGE, other]


def remove_token(nocodb, base):
    with nocodb.client() as client:
        for token in client.get("/api/v1/tokens", params={"limit": 1000}).json()["list"]:
            if token["description"].endswith(base):
                client.delete(f"/api/v1/tokens/{token['id']}").raise_for_status()


@pytest.mark.nocodb
def test_nfr10_a_person_who_signs_in_does_not_end_the_work_of_the_service(nocodb):
    store = nocodb.store(nocodb.new_base())
    token = store._token
    with nocodb.client() as person:
        store.insert_once(CHARGE)
        assert person.get("/api/v2/meta/bases/").status_code == 200  # nor the other way round
    assert store._token == token


@pytest.mark.nocodb
def test_old_tokens_of_the_service_do_not_pile_up(nocodb):
    base = nocodb.new_base()
    for _ in range(5):
        nocodb.store(base)
    with nocodb.client() as client:
        tokens = client.get("/api/v1/tokens", params={"limit": 1000}).json()["list"]
    assert len([token for token in tokens if token["description"].endswith(base)]) == 3


@pytest.mark.nocodb
def test_a_table_that_was_made_anew_is_found_again(nocodb):
    store = nocodb.store(nocodb.new_base())
    store.insert_once(CHARGE)
    store._table_ids["Charge"] = "mxxxxxxxxxxxxxx"
    assert store.find(Charge) == [CHARGE]


# --- Backup and restore (BR11.10) ----------------------------------------------------------------


@pytest.fixture
def two_copies(tables, tmp_path, request):
    """A filled copy and an empty one, of the same kind."""

    def private_store(name):
        store = SqliteStore(tmp_path / name)
        request.addfinalizer(store.close)
        store.prepare()
        return store

    if isinstance(tables, NocoDbStore):
        nocodb = request.getfixturevalue("nocodb")
        other = nocodb.store(nocodb.new_base())
    else:
        other = MemoryStore()
        other.prepare()
    full = RecordStore(tables, private_store("full"))
    empty = RecordStore(other, private_store("empty"))
    claim(full.tables, "full")
    claim(empty.tables, "empty")
    for record in FULL[:-1] + MINIMAL:  # all but the mark of the owner
        full.insert_once(record)
    return full, empty


def test_br11_10_a_backup_restores_into_an_empty_copy(two_copies, tmp_path):
    full, empty = two_copies
    made = backup(full, tmp_path / "b.json")
    assert restore(empty, tmp_path / "b.json") == made
    assert made["records"]["Report"] == 2
    for record in FULL[:-1] + MINIMAL:
        assert record in empty.find(type(record))


def test_br11_10_a_copy_that_is_not_empty_is_never_overwritten(two_copies, tmp_path):
    full, empty = two_copies
    backup(full, tmp_path / "b.json")
    empty.insert_once(LINK)
    with pytest.raises(BackupProblem, match="not empty"):
        restore(empty, tmp_path / "b.json")
    assert empty.writes == 2  # the mark of the owner and the link
    with pytest.raises(BackupProblem, match="already exists"):
        backup(full, tmp_path / "b.json")


def test_br11_10_a_cut_off_backup_is_refused(two_copies, tmp_path):
    full, empty = two_copies
    backup(full, tmp_path / "b.json")
    content = (tmp_path / "b.json").read_text(encoding="utf-8")
    (tmp_path / "cut.json").write_text(content[:-20], encoding="utf-8")
    changed = json.loads(content)
    changed["tables"]["Charge"] = []
    (tmp_path / "less.json").write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(BackupProblem, match="not a complete backup"):
        restore(empty, tmp_path / "cut.json")
    with pytest.raises(BackupProblem, match="differs"):
        restore(empty, tmp_path / "less.json")


def test_adr_007_no_private_table_is_in_nocodb(tables):
    names = {entity.__name__ for entity in tables.entities}
    assert tables.name is StoreName.TABLES
    assert not names & {"TelegramLink", "SignInCode", "AwaitedInput", "HandledMessage", "Draft", "OutgoingMessage"}
