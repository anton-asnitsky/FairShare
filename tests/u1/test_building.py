"""Building, documents, rules, people and loading."""

import json
import shutil
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from fairshare.building_records import BuildingRecords
from fairshare.identity import Identity
from fairshare.load import DATA, LoadProblem, load, read_building_data, read_links
from fairshare.model import Clause, Document, Rule, TelegramLink, UnclearReason
from tests.u1.helpers import HEAD, START, STRANGER, account, links, loaded_store


@pytest.fixture
def store():
    return loaded_store()


@pytest.fixture
def records(store):
    return BuildingRecords(store)


# --- Rules ---------------------------------------------------------------------------------------

TABLE = [  # as in rules.md
    ("R01", "roof", "leak", "shared", "Bylaws, clause 3.1"),
    ("R03", "lift", "routineLiftFault", "covered", "Lift service contract, clause 4.1"),
    ("R04", "lift", "liftRepairOutsideContract", "shared", "Bylaws, clause 5.2"),
    ("R05", "insideApartment", "burstPipe", "privateOwner", "Bylaws, clause 6.1"),
    ("R06", "insideApartment", "blockedDrain", "privateOwner", "Bylaws, clause 6.2"),
    ("R07", "mainPipes", "burstPipe", "shared", "Bylaws, clause 4.1"),
    ("R08", "mainPipes", "blockedDrain", "shared", "Bylaws, clause 4.2"),
    ("R09", "stairwell", "brokenLight", "shared", "Bylaws, clause 7.1"),
    ("R10", "lobby", "brokenLight", "shared", "Bylaws, clause 7.1"),
    ("R11", "parking", "brokenLight", "shared", "Bylaws, clause 7.2"),
    ("R12", "lobby", "brokenDoorOrGate", "shared", "Bylaws, clause 7.3"),
    ("R13", "outsideWalls", "wallCrack", "shared", "Minutes of the first meeting, clause 2"),
]


@pytest.mark.parametrize(("rule_id", "place", "fault", "payer", "clause"), TABLE)
def test_br2_3_each_active_rule_is_found_by_place_and_fault(records, rule_id, place, fault, payer, clause):
    rule = records.look_up(place, fault, START)
    assert (rule.ruleId, rule.payer) == (rule_id, payer)
    assert records.citation(rule.clauseId).label == clause


def test_fr2_1_the_fifteen_rules_have_all_four_statuses(store):
    rules = store.find(Rule)
    assert {r.ruleId for r in rules} == {f"R{n:02d}" for n in range(1, 16)}
    assert {r.status for r in rules} == {"draft", "active", "needsReview", "superseded"}
    assert [r.exemptApartments for r in rules if r.exemptApartments] == [(1, 2)]


@pytest.mark.parametrize(
    ("place", "fault"),
    [
        ("garden", "burstPipe"),  # R14 is a draft
        ("parking", "brokenDoorOrGate"),  # R15 needs review, its older version is superseded
        ("insideApartment", "leak"),  # BR7.2: the source is unknown
        ("lobby", "pests"),
        ("stairwell", "noise"),
    ],
)
def test_ac10_br2_2_without_an_active_rule_there_is_none(records, place, fault):
    assert records.look_up(place, fault, START) == UnclearReason.NO_RULE


def test_br1_3_br2_5_the_roof_warranty_counts_until_the_end_of_its_last_day(records):
    # Midnight in Israel is 22:00 UTC in winter.
    last_day = datetime(2025, 12, 31, 21, 59, tzinfo=UTC)
    assert records.look_up("roof", "leak", last_day) == UnclearReason.CONFLICTING_RULES
    assert records.look_up("roof", "leak", last_day + timedelta(minutes=1)).ruleId == "R01"


def test_br1_4_a_rule_of_an_older_version_is_not_used(store, records):
    old = store.get(Document, documentId="bylaws", version=2)
    store.update(replace(old, isLatest=False))
    assert records.look_up("roof", "leak", START) == UnclearReason.NO_RULE
    assert records.citation("bylaws:1:3.1").clause.text  # still readable


def test_br2_5_rules_that_agree_give_the_lowest_number(store, records):
    first = store.get(Rule, ruleId="R04", version=1)
    store.insert_once(replace(first, ruleId="R00"))
    assert records.look_up(first.place, first.fault, START).ruleId == "R00"
    store.insert_once(replace(first, ruleId="R99", exemptApartments=(1,)))
    assert records.look_up(first.place, first.fault, START) == UnclearReason.CONFLICTING_RULES


# --- Loading -------------------------------------------------------------------------------------


def test_br1_1_br1_5_loading_twice_changes_nothing(store):
    before = store.writes
    assert load(store, read_building_data(), links(START + timedelta(days=1))) == 0
    assert store.writes == before
    assert sum(BuildingRecords(store).floor_areas().values()) == 880


def test_br1_5_other_content_stops_loading_before_anything_is_written(store):
    clause = store.get(Clause, clauseId="bylaws:2:3.1")
    store.update(replace(clause, text="Changed by hand"))
    store.remove(store.get(Rule, ruleId="R01", version=1))
    before = store.writes
    with pytest.raises(LoadProblem, match="Clause bylaws:2:3.1"):
        load(store, read_building_data(), [])
    assert store.writes == before


@pytest.mark.parametrize(
    ("file", "find", "change", "named"),
    [
        ("building.json", '9, "floorArea": 120', '9, "floorArea": 121', "Apartment 9"),
        ("building.json", '"isGroundFloor": true', '"isGroundFloor": false', "Apartment 1"),
        ("documents.json", "The committee keeps a service contract", "Nobody keeps a service contract", "clause 5.1"),
        ("documents.json", '"documentId": "minutes-2"', '"documentId": "minutes-3"', "documents"),
        ("rules.json", '"clauseId": "minutes-1:1:2"', '"clauseId": "minutes-1:1:9"', "Rule R13 1"),
        ("rules.json", '"fault": "wallCrack"', '"fault": "crack"', "Rule R13 1"),
        ("rules.json", '"payer": "covered", "clauseId": "lift', '"clauseId": "lift', "Rule R03 1"),
        ("rules.json", '"ruleId": "R02"', '"ruleId": "R01"', "Rule R01 1"),
    ],
)  # fmt: skip
def test_br1_1_br1_2_br2_1_wrong_data_is_refused_and_named(tmp_path, file, find, change, named):
    shutil.copytree(DATA, tmp_path / "data")
    path = tmp_path / "data" / file
    content = path.read_text(encoding="utf-8")
    assert find in content
    path.write_text(content.replace(find, change, 1), encoding="utf-8")
    with pytest.raises(LoadProblem, match=named):
        read_building_data(tmp_path / "data")


def test_br3_3_links_come_from_a_private_file(tmp_path, store):
    residents = read_building_data().residents
    path = tmp_path / "links.json"

    def read(content):
        path.write_text(json.dumps(content), encoding="utf-8")
        return read_links(path, residents, START)

    one = {"telegramAccount": STRANGER, "residentId": "res-04"}
    assert load(store, read_building_data(), read([one])) == 1
    for wrong in (
        [{**one, "residentId": "res-11"}],
        [one, {**one, "residentId": "res-05"}],
        [{**one, "telegramAccount": 5}],
        [{"telegramAccount": STRANGER}],
        {"a": 1},
    ):
        with pytest.raises(LoadProblem) as error:
            read(wrong)
        assert STRANGER not in str(error.value)
    with pytest.raises(LoadProblem, match="another resident") as error:
        load(store, read_building_data(), read([{**one, "residentId": "res-05"}]))
    assert STRANGER not in str(error.value)
    assert store.get(TelegramLink, telegramAccount=STRANGER).residentId == "res-04"


# --- People --------------------------------------------------------------------------------------


def test_br8_5_only_the_set_account_is_the_committee_head(store):
    identity = Identity(store, HEAD)
    assert identity.is_committee_head(HEAD)
    assert not identity.is_committee_head(account(1))
    assert not identity.is_committee_head("")
    nobody = Identity(store, "")
    assert not nobody.is_committee_head("")
    assert not nobody.is_committee_head(HEAD)
    assert nobody.committee_head_chat is None


def test_br3_1_an_account_belongs_to_one_resident_or_to_nobody(store):
    identity = Identity(store, HEAD)
    assert identity.resident_of(account(6)) == "res-06"
    assert identity.apartment_of("res-06") == 6
    assert identity.account_of("res-06") == account(6)
    assert identity.resident_of(STRANGER) is None
    assert identity.account_of("res-99") is None
    store.insert_once(TelegramLink(telegramAccount=STRANGER, residentId="res-06", linkedAt=START + timedelta(1)))
    assert identity.account_of("res-06") == STRANGER  # the one linked last (BR3.8)
