"""The private records of piece 2 in every store, and in a backup (steps 6 and 7)."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fairshare.conversation_router import Result
from fairshare.model import AwaitedInput, Draft, SignInCode, StoreName, TelegramLink
from fairshare.record_store import RecordStore
from fairshare.record_store.backup import BackupProblem, backup, restore
from fairshare.record_store.base import Conflict
from fairshare.record_store.memory import MemoryStore
from fairshare.record_store.private import SqliteStore
from tests.u1.helpers import HEAD, START, account, loaded_store
from tests.u1.samples import SHARES
from tests.u2.world import World

ME = account(4)
DRAFT = Draft(caseId=1, kind="correction", basedOn=1, lastKey="tg-1", expiresAt=START)


def code(name, minutes=0, who=ME, **changes):
    values = {"codeFingerprint": "f", "status": "valid", "issuedAt": START + timedelta(minutes=minutes), **changes}
    return SignInCode(codeId=name, telegramAccount=who, **values)


# --- Saving, removing and listing ----------------------------------------------------------------


def test_br11_15_a_draft_is_saved_changed_listed_and_removed(private):
    private.insert_once(DRAFT)
    private.insert_once(replace(DRAFT, caseId=2))
    chosen = replace(DRAFT, place="insideApartment", placeApartment=6, fault="leak", reason="ש", decidedAt=START)
    private.update(chosen)
    assert private.get(Draft, caseId=1) == chosen
    assert [d.caseId for d in private.find(Draft, decidedAt=None)] == [2]
    private.remove(chosen)
    private.remove(chosen)  # a repeat finds nothing to remove
    assert [d.caseId for d in private.find(Draft)] == [2]


def test_br11_15_a_case_has_one_draft(private):
    private.insert_once(DRAFT)
    assert private.insert_once(DRAFT) == DRAFT
    with pytest.raises(Conflict):
        private.insert_once(replace(DRAFT, basedOn=2))


def test_br9_8_the_ten_shares_of_a_draft_come_back_as_they_were(private):
    draft = Draft(caseId=1, kind="shares", basedOn=2, shares=SHARES, lastKey="tg-1", expiresAt=START)
    private.insert_once(draft)
    assert private.get(Draft, caseId=1) == draft


def test_br3_6_br3_7_the_codes_of_one_account_are_listed_oldest_first(private):
    """Counting the last hour and finding the newest code need this order."""
    for saved in (code("c1"), code("c2", 1, account(5)), code("c3", 2, residentId="res-04")):
        private.insert_once(saved)
    private.update(code("c1", status="cancelled", attempts=2))
    assert [(c.codeId, c.status) for c in private.find(SignInCode, telegramAccount=ME)] == [
        ("c1", "cancelled"),
        ("c3", "valid"),
    ]
    assert private.get(SignInCode, codeId="c1").residentId is None


def test_br3_8_a_resident_can_have_several_accounts(private):
    links = [TelegramLink(telegramAccount=a, residentId="res-04", linkedAt=START) for a in (ME, account(5))]
    for link in links:
        private.insert_once(link)
    assert private.find(TelegramLink, residentId="res-04") == links
    private.remove(links[0])
    assert private.find(TelegramLink) == links[1:]


def test_nfr9_a_draft_survives_a_restart(tmp_path):
    first = SqliteStore(tmp_path / "p.sqlite3")
    first.prepare()
    first.insert_once(DRAFT)
    first.close()
    second = SqliteStore(tmp_path / "p.sqlite3")
    second.prepare()
    assert second.find(Draft) == [DRAFT]
    second.close()


# --- Drafts that were left -----------------------------------------------------------------------


@pytest.fixture
def waiting():
    """The committee head was asked for the reason of a correction."""
    world = World()
    world.write(ME, "The roof is leaking")
    world.choose_place("lobby", "leak")
    assert [a.kind for a in world.awaited()] == ["reason"]
    return world


def test_br8_21_a_draft_that_was_left_ends_two_minutes_after_its_time(waiting):
    messages = len(waiting.messages())
    waiting.clock.move(minutes=32)
    waiting.timer()
    assert waiting.draft() and waiting.awaited()
    waiting.clock.move(seconds=1)
    waiting.timer()
    assert waiting.draft() is None and waiting.awaited() == []
    assert len(waiting.messages()) == messages  # it ends without a message
    assert waiting.press("approve:1:1") is Result.DONE


def test_br8_21_right_after_a_start_no_draft_is_ended(waiting):
    waiting.clock.move(hours=5)
    waiting.restart()
    waiting.clock.move(seconds=119)
    waiting.timer()
    assert waiting.draft()
    waiting.clock.move(seconds=1)
    waiting.timer()
    assert waiting.draft() is None and waiting.awaited() == []


def test_br8_21_an_awaited_reason_without_its_draft_is_removed(waiting):
    waiting.store.remove(waiting.draft())
    waiting.timer()
    assert waiting.awaited() == []


def test_br8_15_a_draft_that_its_case_no_longer_allows_is_removed(waiting):
    """As after a stop between closing the case and ending the change."""
    waiting.store.update(replace(waiting.case(), state="decided"))
    waiting.timer()
    assert waiting.draft() is None and waiting.all(AwaitedInput) == []


# --- Backup (BR11.10, NFR11) ---------------------------------------------------------------------


@pytest.fixture(params=["memory", pytest.param("nocodb", marks=pytest.mark.nocodb)])
def empty_copies(request, tmp_path):
    """Makes empty copies: first the working one, then the one to restore into."""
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
        return RecordStore(tables, private)

    yield make
    for private in made:
        private.close()


def test_nfr11_a_decided_change_goes_on_after_a_restore_into_an_empty_copy(empty_copies, tmp_path):
    working = empty_copies("working")
    world = World(loaded_store(working.tables, working.private))
    world.write(ME, "The roof is leaking")
    world.choose_payer("covered")
    assert world.submit(HEAD, "Agreed in the meeting") is Result.MORE_WORK  # decided, not applied
    assert world.draft().decidedAt
    saved = backup(world.store, tmp_path / "b.json")
    assert saved["records"]["Draft"] == 1

    copy = empty_copies("copy")
    assert restore(copy, tmp_path / "b.json") == saved
    assert copy.find(Draft) == world.store.find(Draft)
    restored = World(copy)  # the start completes it
    assert (restored.proposal().payer, restored.draft()) == ("covered", None)


def test_br11_10_a_backup_of_piece_1_is_refused_with_a_clear_reason(tmp_path):
    world = World()
    backup(world.store, tmp_path / "b.json")
    content = json.loads((tmp_path / "b.json").read_text(encoding="utf-8"))
    del content["tables"]["Draft"]
    (tmp_path / "old.json").write_text(json.dumps({**content, "schemaVersion": 1}), encoding="utf-8")
    empty = RecordStore(MemoryStore(), MemoryStore(StoreName.PRIVATE))
    empty.tables.prepare()
    empty.private.prepare()
    with pytest.raises(BackupProblem, match="piece 1 fits only piece 1"):
        restore(empty, tmp_path / "old.json")
    assert empty.find(TelegramLink) == []
