"""Records and tables (step 4): every column type survives, and a wrong value is refused."""

import sqlite3
from dataclasses import replace

import pytest

from fairshare.model import (
    ENTITIES,
    PRIVATE,
    SCHEMA_VERSION,
    TABLES,
    Fault,
    InvalidRecord,
    Kind,
    Place,
    ServiceInfo,
    entities_of,
)
from fairshare.record_store import WrongTables
from fairshare.record_store.base import DamagedData, from_row, to_row
from fairshare.record_store.private import SqliteStore
from tests.u1.samples import ALL, FULL, NOW, ODD_TEXT


def sample(name, records=FULL):
    return next(r for r in records if type(r).__name__ == name)


def test_fr1_1_the_entities_and_their_stores():
    # The seventeen of piece 1, Draft, and IncomingText, Question, Notice, ClosingNotice and ReminderDay of the
    # full version.
    assert len(ENTITIES) == 23
    assert {type(r) for r in FULL} == {*ENTITIES, ServiceInfo}
    private = {e.__name__ for e in entities_of(PRIVATE)}
    assert private == {
        "TelegramLink", "SignInCode", "AwaitedInput", "HandledMessage", "IncomingText", "Question", "Draft",
        "OutgoingMessage", "Notice", "ClosingNotice", "ReminderDay",
    }  # fmt: skip


def test_fr2_1_the_lists_are_those_of_the_design():
    assert [*Place] == (
        "roof lobby stairwell lift parking garden outsideWalls mainPipes insideApartment unknown".split()
    )
    assert [*Fault] == (
        "leak burstPipe blockedDrain brokenLight brokenDoorOrGate wallCrack routineLiftFault "
        "liftRepairOutsideContract pests noise unknown".split()
    )


def save_and_compare(store, records):
    for record in records:
        store.insert_once(record)
    for record in records:
        key = {name: getattr(record, name) for name in record.table.key}
        assert store.get(type(record), **key) == record


def test_nfr8_every_value_survives_in_the_tables(tables):
    save_and_compare(tables, [r for r in ALL if type(r) in entities_of(TABLES)])


def test_nfr8_every_value_survives_in_the_private_store(private):
    save_and_compare(private, [r for r in ALL if type(r) in entities_of(PRIVATE)])


def test_the_samples_cover_every_kind_of_column_with_and_without_a_value():
    seen = {(c.kind, getattr(r, n) is None) for r in ALL for n, c in r.table.columns.items()}
    assert {kind for kind, missing in seen if not missing} == set(Kind)
    assert {kind for kind, missing in seen if missing} == set(Kind) - {Kind.BOOLEAN}


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("Apartment", {"floorArea": True}),
        ("Apartment", {"floorArea": 70.0}),
        ("Apartment", {"apartmentNumber": 11}),
        ("Rule", {"place": "unknown"}),
        ("Rule", {"payer": "covered"}),
        ("Rule", {"exemptionReason": None}),
        ("Rule", {"exemptApartments": tuple(range(1, 11))}),
        ("Report", {"placeApartment": None}),
        ("Report", {"receivedAt": NOW.replace(tzinfo=None)}),
        ("Proposal", {"quote": None}),
        ("Proposal", {"payer": "shared"}),
        ("Split", {"price": 1001}),
        ("Split", {"shares": ((1, 1000),)}),
        ("Case", {"closedAt": None}),
        ("Charge", {"amount": -1}),
        ("HandledMessage", {"action": None}),
        ("OutgoingMessage", {"buttons": ((("Label", "x" * 65),),)}),
    ],
)
def test_nfr14_a_record_that_breaks_the_design_cannot_be_made(name, changes):
    with pytest.raises(InvalidRecord) as error:
        replace(sample(name), **changes)
    assert ODD_TEXT not in str(error.value)


@pytest.mark.parametrize("wrong", [True, "1000", 1000.0, None])
def test_nfr8_a_stored_amount_that_is_not_a_whole_number_is_refused(wrong):
    row = {**to_row(sample("Split")), "price": wrong}
    with pytest.raises(DamagedData):
        from_row(type(sample("Split")), row)


def test_br11_9_the_start_is_refused_if_a_private_table_does_not_match(tmp_path):
    with sqlite3.connect(tmp_path / "p.sqlite3") as db:
        db.execute("CREATE TABLE TelegramLink (telegramAccount TEXT)")
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    db.close()
    with pytest.raises(WrongTables, match="TelegramLink"):
        SqliteStore(tmp_path / "p.sqlite3").prepare()


@pytest.mark.nocodb
def test_br11_9_the_start_is_refused_if_a_nocodb_table_does_not_match(nocodb):
    base = nocodb.new_base()
    nocodb.store(base)
    nocodb.store(base)  # a second start changes nothing
    with nocodb.client() as client:
        bases = client.get("/api/v2/meta/bases/", params={"limit": 1000}).json()["list"]
        base_id = next(b["id"] for b in bases if b["title"] == base)
        found = client.get(f"/api/v2/meta/bases/{base_id}/tables").json()["list"]
        assert {t["title"] for t in found} == {e.__name__ for e in entities_of(TABLES)}
        charge = next(t["id"] for t in found if t["title"] == "Charge")
        columns = client.get(f"/api/v2/meta/tables/{charge}").json()["columns"]
        amount = next(c["id"] for c in columns if c["title"] == "amount")
        client.delete(f"/api/v2/meta/columns/{amount}").raise_for_status()
    with pytest.raises(WrongTables, match="amount"):
        nocodb.store(base)
