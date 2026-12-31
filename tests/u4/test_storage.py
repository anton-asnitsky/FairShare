"""The three new records in every store, the new history lines, and backups of part 1 (step 5)."""

import json
import sqlite3
from dataclasses import replace
from datetime import date

import pytest

from fairshare.model import (
    ENTITIES,
    AwaitedInput,
    CaseEvent,
    ClosingNotice,
    IncomingText,
    Notice,
    NoticeStatus,
    Proposal,
    Question,
    ReminderDay,
    StoreName,
)
from fairshare.record_store import Conflict, RecordStore
from fairshare.record_store.backup import BackupProblem, backup, restore
from fairshare.record_store.memory import MemoryStore
from fairshare.record_store.private import SqliteStore
from tests.u1.helpers import START, account, loaded_store
from tests.u1.samples import ODD_TEXT
from tests.u3.world import World

NEW_IN_PART_2 = (Notice, ClosingNotice, ReminderDay)
DRAFT = Notice(noticeId=1, version=1, caseId=1, source="ai", originKey="tg-1", basis="p-1-1:open", createdAt=START)
OWN = replace(DRAFT, version=2, source="own", originKey="tg-2", status="unsent", text=ODD_TEXT)
SEND = {"recipients": ("res-01", "res-02"), "sentAt": START, "endKey": "tg-3"}


# --- Saving and listing --------------------------------------------------------------------------


def test_nfr28_a_notice_is_saved_once_changed_and_listed(private):
    private.insert_once(DRAFT)
    assert private.insert_once(DRAFT) == DRAFT
    with pytest.raises(Conflict):
        private.insert_once(replace(DRAFT, basis="p-1-2:open"))
    private.update(DRAFT.moved(NoticeStatus.NO_DRAFT))
    private.insert_once(OWN)
    sent = private.update(OWN.moved(NoticeStatus.SENDING, **SEND))
    private.insert_once(replace(DRAFT, noticeId=2, caseId=2, originKey="tg-4"))
    assert private.get(Notice, noticeId=1, version=2) == sent and sent.text == ODD_TEXT
    assert private.get(Notice, originKey="tg-2") == private.get(Notice, endKey="tg-3") == sent
    assert [(notice.version, notice.status) for notice in private.find(Notice, caseId=1)] == [
        (1, "noDraft"),
        (2, "sending"),
    ]


def test_br17_11_one_press_makes_or_ends_one_version_only(private):
    private.insert_once(OWN.moved(NoticeStatus.SENDING, **SEND))
    with pytest.raises(Conflict):
        private.insert_once(replace(OWN, version=3))  # the same text
    with pytest.raises(Conflict):
        private.insert_once(replace(OWN, version=3, originKey="tg-9").moved(NoticeStatus.SENDING, **SEND))


def test_nfr28_a_case_has_one_closing_notice_and_a_day_one_reminder(private):
    private.insert_once(ClosingNotice(caseId=1, dueAt=START))
    with pytest.raises(Conflict):
        private.insert_once(ClosingNotice(caseId=1, dueAt=START.replace(hour=9)))
    private.update(ClosingNotice(caseId=1, dueAt=START, finishedAt=START))
    private.insert_once(ClosingNotice(caseId=2, dueAt=START))
    assert [closing.caseId for closing in private.find(ClosingNotice, finishedAt=None)] == [2]

    private.insert_once(ReminderDay(day=date(2026, 12, 31), result="sent", doneAt=START))
    private.insert_once(ReminderDay(day=date(2027, 1, 1), result="nothingDue", doneAt=START))
    with pytest.raises(Conflict):
        private.insert_once(ReminderDay(day=date(2027, 1, 1), result="sent", doneAt=START))
    assert private.get(ReminderDay, day=date(2027, 1, 1)).result == "nothingDue"


def test_nfr31_the_new_history_lines_fit_the_tables_as_they_are(tables):
    lines = [
        CaseEvent(
            eventId=f"1:{action}",
            caseId=1,
            action=action,
            actorRole="committeeHead",
            reason="9 residents",
            occurredAt=START,
        )
        for action in ("noticeSent", "noticeDiscarded", "closingSent")
    ]
    for line in lines:
        tables.insert_once(line)
    assert tables.find(CaseEvent, caseId=1) == lines


def test_nfr28_a_private_store_of_part_1_gets_the_three_tables_and_keeps_its_data(tmp_path):
    path = tmp_path / "p.sqlite3"
    store = SqliteStore(path)
    store.prepare()
    asked = AwaitedInput(telegramAccount="1", kind="price", caseId=1, askedAt=START, expiresAt=START)
    store.insert_once(asked)
    store.close()
    with sqlite3.connect(path) as db:
        for entity in NEW_IN_PART_2:
            db.execute(f"DROP TABLE {entity.__name__}")
    db.close()
    again = SqliteStore(path)
    again.prepare()
    again.insert_once(DRAFT)
    assert again.find(AwaitedInput) == [asked] and again.find(Notice) == [DRAFT]
    again.close()


# --- Backups (BR20.1) ----------------------------------------------------------------------------


@pytest.fixture(params=["memory", pytest.param("nocodb", marks=pytest.mark.nocodb)])
def copies(request, tmp_path):
    """A copy with a decided case and a question, and an empty one."""
    made = []

    def make(name):
        if request.param == "memory":
            tables = MemoryStore()
        else:
            nocodb = request.getfixturevalue("nocodb")
            tables = nocodb.store(nocodb.new_base())
        private = SqliteStore(tmp_path / f"{name}.sqlite3")
        tables.prepare()
        private.prepare()
        made.append(private)
        return tables, private

    full = World(loaded_store(*make("full")))
    full.decided_roof(account(4))
    full.ask("Tell me a joke")
    yield full, RecordStore(*make("empty"))
    for private in made:
        private.close()


def without(path, *entities):
    """The same backup as a program made it that did not have these tables."""
    content = json.loads(path.read_text(encoding="utf-8"))
    for entity in entities:
        del content["tables"][entity.__name__], content["summary"]["records"][entity.__name__]
    changed = path.with_name("older.json")
    changed.write_text(json.dumps(content), encoding="utf-8")
    return changed


def test_br20_1_a_backup_of_part_1_is_restored_whole(copies, tmp_path):
    world, empty = copies
    made = backup(world.store, tmp_path / "b.json")
    assert restore(empty, without(tmp_path / "b.json", *NEW_IN_PART_2)) == made
    assert made["chargeTotal"] == 440_000 and made["records"]["Question"] == made["records"]["IncomingText"] - 1 == 1
    assert [made["records"][entity.__name__] for entity in NEW_IN_PART_2] == [0, 0, 0]
    for entity in ENTITIES:
        assert empty.find(entity) == world.all(entity)
    again = World(empty)  # the service goes on with it
    again.keys = 100
    assert again.press("close:1") == "done" and len(again.messages("closing")) == 1


def empty_store():
    store = RecordStore(MemoryStore(), MemoryStore(StoreName.PRIVATE))
    store.tables.prepare()
    store.private.prepare()
    return store


def test_br20_1_all_five_newer_tables_may_be_missing(tmp_path):
    backup(World().store, tmp_path / "b.json")
    counts = restore(empty_store(), without(tmp_path / "b.json", IncomingText, Question, *NEW_IN_PART_2))["records"]
    assert [counts[entity.__name__] for entity in (IncomingText, Question, *NEW_IN_PART_2)] == [0] * 5


@pytest.mark.parametrize("missing", [CaseEvent, Proposal])
def test_br20_1_any_other_missing_table_is_refused_and_nothing_restored(tmp_path, missing):
    backup(World().store, tmp_path / "b.json")
    copy = empty_store()
    with pytest.raises(BackupProblem, match="not a complete backup"):
        restore(copy, without(tmp_path / "b.json", missing, *NEW_IN_PART_2))
    assert copy.writes == 0


def test_br20_1_the_new_tables_are_part_of_a_new_backup_and_their_number_is_checked(tmp_path):
    world = World()
    records = (
        OWN,
        ClosingNotice(caseId=1, dueAt=START),
        ReminderDay(day=date(2027, 1, 1), result="sent", doneAt=START),
    )
    for record in records:
        world.store.insert_once(record)
    backup(world.store, tmp_path / "b.json")
    copy = empty_store()
    restore(copy, tmp_path / "b.json")
    assert [copy.find(type(record)) for record in records] == [[record] for record in records]

    content = json.loads((tmp_path / "b.json").read_text(encoding="utf-8"))
    del content["tables"]["Notice"]  # cut out, but the summary still counts one
    (tmp_path / "cut.json").write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(BackupProblem, match="differs"):
        restore(empty_store(), tmp_path / "cut.json")
