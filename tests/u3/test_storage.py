"""The two new tables in every store and in backups, and the new document (steps 6 and 7)."""

import json
import shutil
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from fairshare.building_records import ONLY_PROPOSED, BuildingRecords
from fairshare.load import DATA, LoadProblem, load, read_building_data
from fairshare.model import (
    ENTITIES,
    MAY_BE_MISSING,
    Charge,
    Clause,
    IncomingText,
    Question,
    Report,
    Rule,
    StoreName,
    TextStatus,
)
from fairshare.record_store import Conflict, RecordStore
from fairshare.record_store.backup import BackupProblem, backup, restore
from fairshare.record_store.memory import MemoryStore
from fairshare.record_store.private import SqliteStore
from tests.u1.helpers import START, account, loaded_store
from tests.u1.world import World

TEXT = IncomingText(
    messageKey="tg-1", residentId="res-04", telegramAccount=account(4), text="Who pays for the gate?", receivedAt=START
)


def question(number, resident="res-04", minutes=0, **changes):
    asked_at = START + timedelta(minutes=minutes)
    return Question(messageKey=f"tg-{number}", residentId=resident, kind="document", askedAt=asked_at, **changes)


# --- Saving and listing --------------------------------------------------------------------------


def test_br12_2_a_text_is_saved_once_changed_and_listed(private):
    private.insert_once(TEXT)
    assert private.insert_once(TEXT) == TEXT
    with pytest.raises(Conflict):
        private.insert_once(replace(TEXT, text="Other words"))
    decided = TEXT.moved(TextStatus.DECIDED, route="question", questionKind="document", priceWords="4400")
    private.update(decided)
    private.insert_once(replace(TEXT, messageKey="tg-2"))
    assert private.find(IncomingText, status="new") == [replace(TEXT, messageKey="tg-2")]
    private.update(decided.moved(TextStatus.DONE))
    assert private.get(IncomingText, messageKey="tg-1").text is None


def test_br13_2_the_questions_of_one_resident_are_listed(private):
    mine = [question(1), question(3, minutes=61, result="refused")]
    for record in (mine[0], question(2, "res-05"), mine[1]):
        private.insert_once(record)
    assert private.find(Question, residentId="res-04") == mine


# --- Backup (BR16.3) -----------------------------------------------------------------------------


@pytest.fixture(params=["memory", pytest.param("nocodb", marks=pytest.mark.nocodb)])
def copies(request, tmp_path):
    """A copy with a decided case, and an empty one."""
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
    full.shown_shares(account(4))
    full.press("confirm:1:1")
    yield full, RecordStore(*make("empty"))
    for private in made:
        private.close()


def older(path, name="older.json", *, without=MAY_BE_MISSING):
    """The same backup as the program of 30 December made it: without the tables that it did not have."""
    content = json.loads(path.read_text(encoding="utf-8"))
    for entity in without:
        del content["tables"][entity.__name__], content["summary"]["records"][entity.__name__]
    changed = path.with_name(name)
    changed.write_text(json.dumps(content), encoding="utf-8")
    return changed


def test_br16_3_a_backup_of_the_present_version_is_restored_whole(copies, tmp_path):
    world, empty = copies
    for text in world.all(IncomingText):
        world.store.remove(text)
    made = backup(world.store, tmp_path / "b.json")
    assert restore(empty, older(tmp_path / "b.json")) == made
    assert made["chargeTotal"] == 440_000 and made["records"]["IncomingText"] == made["records"]["Question"] == 0
    for entity in ENTITIES:
        assert empty.find(entity) == world.all(entity)
    assert World(empty).case().state == "decided"  # the service goes on with it


def test_br16_3_the_new_document_is_loaded_into_a_restored_copy(copies, tmp_path):
    """Workflow 28, step 3.4: the present copy does not have the House rules yet."""
    world, empty = copies
    for clause in world.all(Clause, documentId="house"):
        world.store.remove(clause)
    backup(world.store, tmp_path / "b.json")
    restore(empty, tmp_path / "b.json")
    before = empty.find(Charge), empty.find(Rule)
    load(empty, read_building_data(), [])
    assert len(empty.find(Clause, documentId="house")) == 5
    assert (empty.find(Charge), empty.find(Rule)) == before


def empty_store():
    store = RecordStore(MemoryStore(), MemoryStore(StoreName.PRIVATE))
    store.tables.prepare()
    store.private.prepare()
    return store


def test_br16_3_the_two_new_tables_are_part_of_a_new_backup(tmp_path):
    world = World()
    world.store.insert_once(replace(TEXT, messageKey="tg-90"))
    world.store.insert_once(question(91))
    backup(world.store, tmp_path / "b.json")
    copy = empty_store()
    restore(copy, tmp_path / "b.json")
    assert copy.find(IncomingText) == world.all(IncomingText) and copy.find(Question) == [question(91)]


@pytest.mark.parametrize("missing", [Report, Charge])
def test_br16_3_any_other_missing_table_is_refused_and_nothing_restored(tmp_path, missing):
    backup(World().store, tmp_path / "b.json")
    copy = empty_store()
    with pytest.raises(BackupProblem, match="not a complete backup"):
        restore(copy, older(tmp_path / "b.json", without=[missing]))
    assert copy.writes == 0


def test_br16_3_a_wrong_number_of_records_is_refused(tmp_path):
    """The table of questions was cut out, but the summary still counts one."""
    world = World()
    world.store.insert_once(question(91))
    backup(world.store, tmp_path / "b.json")
    content = json.loads((tmp_path / "b.json").read_text(encoding="utf-8"))
    del content["tables"]["Question"]
    (tmp_path / "cut.json").write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(BackupProblem, match="differs"):
        restore(empty_store(), tmp_path / "cut.json")


# --- The documents -------------------------------------------------------------------------------


def test_br15_2_the_house_rules_are_a_document_without_any_rule():
    store = loaded_store()
    clauses = store.find(Clause, documentId="house")
    assert [c.clauseNumber for c in clauses] == ["1", "2", "3", "4", "5"]
    assert not {c.clauseId for c in clauses} & {rule.clauseId for rule in store.find(Rule)}
    records = BuildingRecords(store)
    for place, fault in (("garden", "brokenLight"), ("stairwell", "wallCrack"), ("insideApartment", "pests")):
        assert records.look_up(place, fault, START) == "noRule"


def test_fr11_1_the_latest_clauses_know_their_document_its_end_and_whether_they_were_decided():
    latest = {citation.clause.clauseId: citation for citation in BuildingRecords(loaded_store()).latest_clauses()}
    assert len(latest) == 24 and not any(clause_id.startswith("bylaws:1:") for clause_id in latest)
    warranty = latest["roof-warranty:1:2.1"]
    assert (warranty.label_with_version, warranty.valid_until) == (
        "Roof warranty, version 1, clause 2.1",
        date(2025, 12, 31),
    )
    # Midnight in Israel is 22:00 UTC in winter.
    assert not warranty.has_ended(datetime(2025, 12, 31, 21, 59, tzinfo=UTC))
    assert warranty.has_ended(datetime(2025, 12, 31, 22, 0, tzinfo=UTC))
    assert {clause_id for clause_id, c in latest.items() if c.is_only_proposed} == ONLY_PROPOSED == {"minutes-2:1:3"}


@pytest.mark.parametrize(
    ("find", "change", "named"),
    [
        ('"onlyProposed": ["minutes-2:1:3"]', '"onlyProposed": []', "minutes-2:1:3"),
        ('["minutes-2:1:3"]', '["minutes-2:1:3", "minutes-2:1:9"]', "minutes-2:1:9"),
        ("The gardening contract covers", "It was proposed that the contract covers", "house:1:5"),
    ],
)
def test_br14_5_every_proposal_must_be_in_the_list(tmp_path, find, change, named):
    shutil.copytree(DATA, tmp_path / "data")
    path = tmp_path / "data" / "documents.json"
    content = path.read_text(encoding="utf-8")
    assert find in content
    path.write_text(content.replace(find, change), encoding="utf-8")
    with pytest.raises(LoadProblem, match=named):
        read_building_data(tmp_path / "data")


def test_br13_10_a_place_alone_names_a_rule_only_if_there_is_exactly_one():
    records = BuildingRecords(loaded_store())
    assert records.single_rule_for("roof", START).ruleId == "R01"
    assert records.single_rule_for("roof", datetime(2025, 6, 1, tzinfo=UTC)) is None  # the warranty counted too
    for place in ("lift", "lobby", "insideApartment", "parking", "garden", "unknown"):
        found = records.single_rule_for(place, START)
        assert (found and found.ruleId) == ("R11" if place == "parking" else None)
