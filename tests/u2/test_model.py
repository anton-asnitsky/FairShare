"""Records of piece 2 (step 4): the constraints of entities.md, and copies with old tables."""

import sqlite3
from dataclasses import replace

import pytest

from fairshare.model import (
    MAX_REASON,
    AwaitedInput,
    ButtonAction,
    Case,
    Draft,
    HandledMessage,
    InvalidRecord,
    OutgoingMessage,
    Proposal,
    ServiceInfo,
    SignInCode,
)
from fairshare.record_store import WrongTables, claim
from fairshare.record_store.private import SqliteStore
from tests.u1.samples import FULL, NOW, ODD_TEXT, SHARES

DRAFT = Draft(caseId=1, kind="correction", basedOn=1, lastKey="tg-1", expiresAt=NOW)
PLACED = replace(DRAFT, place="roof", fault="leak")
INSIDE = replace(DRAFT, place="insideApartment", placeApartment=6, fault="leak")
CHOSEN = replace(DRAFT, payer="privateOwner", responsibleApartment=6)
FOR_SHARES = replace(DRAFT, kind="shares", shares=SHARES)
CASE = Case(caseId=1, originKey="r", place="roof", fault="leak", urgency="normal", openedAt=NOW)
PROPOSAL = next(r for r in FULL if isinstance(r, Proposal))
AI = replace(PROPOSAL, source="aiSuggestion", ruleId=None, ruleVersion=None)
MESSAGE = next(r for r in FULL if isinstance(r, OutgoingMessage))


def buttons(count):
    return tuple(tuple(("Label", f"value-{n}") for n in range(row, min(row + 3, count))) for row in range(0, count, 3))


def test_fr8_3_a_draft_knows_when_its_choices_are_complete():
    for draft in (PLACED, INSIDE, CHOSEN, FOR_SHARES, replace(DRAFT, payer="covered")):
        assert draft.complete
    halves = [DRAFT, replace(DRAFT, place="roof"), replace(DRAFT, fault="leak"), replace(INSIDE, placeApartment=None)]
    halves += [replace(CHOSEN, responsibleApartment=None), replace(DRAFT, kind="shares")]
    for draft in halves:
        assert not draft.complete


@pytest.mark.parametrize(
    ("draft", "changes"),
    [
        (DRAFT, {"basedOn": 0}),
        (DRAFT, {"kind": "other"}),
        (DRAFT, {"place": "unknown"}),
        (DRAFT, {"fault": "unknown"}),
        (DRAFT, {"payer": "unclear"}),
        (DRAFT, {"payer": "shared", "place": "roof"}),
        (DRAFT, {"payer": "shared", "fault": "leak"}),
        (PLACED, {"placeApartment": 6}),
        (INSIDE, {"placeApartment": 11}),
        (DRAFT, {"payer": "shared", "responsibleApartment": 6}),
        (DRAFT, {"shares": SHARES}),
        (DRAFT, {"reason": "A reason before the choices"}),
        (DRAFT, {"decidedAt": NOW}),
        (CHOSEN, {"decidedAt": NOW}),  # a chosen payer needs a reason (BR8.16)
        (FOR_SHARES, {"place": "roof"}),
        (FOR_SHARES, {"payer": "shared"}),
        (FOR_SHARES, {"shares": SHARES[1:]}),
        (FOR_SHARES, {"shares": None, "reason": "A reason before the shares"}),
        (FOR_SHARES, {"decidedAt": NOW}),
        (PLACED, {"reason": ""}),
        (PLACED, {"reason": "x" * (MAX_REASON + 1)}),
        (CASE, {"state": "joined", "closedAt": NOW}),
        (CASE, {"joinedToCaseId": 2}),
        (CASE, {"state": "joined", "closedAt": NOW, "joinedToCaseId": 1}),
        (AI, {"ruleId": "R01"}),
        (AI, {"quote": None}),
        (AI, {"clauseId": None}),
        (AI, {"payer": "unclear", "responsibleApartment": None, "unclearReason": "noDocument"}),
        (PROPOSAL, {"source": "none"}),
        (MESSAGE, {"buttons": buttons(13)}),
    ],
)
def test_nfr14_a_record_of_piece_2_that_breaks_the_design_cannot_be_made(draft, changes):
    with pytest.raises(InvalidRecord):
        replace(draft, **changes)


def test_br8_16_a_decided_draft_has_what_it_needs():
    replace(PLACED, decidedAt=NOW)  # only unknown values were filled in, so there is no reason
    replace(PLACED, decidedAt=NOW, reason="x" * MAX_REASON)
    replace(CHOSEN, decidedAt=NOW, reason="x")
    replace(FOR_SHARES, decidedAt=NOW, reason="x")


def test_fr7_2_the_new_kinds_of_proposal_can_be_saved():
    assert AI.clauseId and AI.quote == ODD_TEXT
    by_hand = replace(AI, source="none", clauseId=None, quote=None)  # the committee head chose the payer
    assert by_hand.payer == "privateOwner"
    for reason in ("noDocument", "suggestionRejected", "suggestionUnavailable"):
        replace(by_hand, payer="unclear", responsibleApartment=None, unclearReason=reason)


@pytest.mark.parametrize("kind", ["price", "reason", "shares"])
def test_br8_21_an_awaited_value_of_the_committee_head_names_its_case(kind):
    AwaitedInput(telegramAccount="1", kind=kind, caseId=1, askedAt=NOW, expiresAt=NOW)
    with pytest.raises(InvalidRecord):
        AwaitedInput(telegramAccount="1", kind=kind, reportId="r", askedAt=NOW, expiresAt=NOW)


@pytest.mark.parametrize("meaning", ["reason", "shares"])
def test_br8_20_a_reason_and_shares_are_remembered_with_their_case(meaning):
    HandledMessage(messageKey="tg-1", meaning=meaning, caseId=1, receivedAt=NOW)
    with pytest.raises(InvalidRecord):
        HandledMessage(messageKey="tg-1", meaning=meaning, receivedAt=NOW)


@pytest.mark.parametrize("meaning", ["signInEmail", "signInCode", "alreadySignedIn", "openEmergency"])
def test_br3_4_other_new_meanings_need_no_case(meaning):
    HandledMessage(messageKey="tg-1", meaning=meaning, receivedAt=NOW)
    with pytest.raises(InvalidRecord):
        HandledMessage(messageKey="tg-1", meaning=meaning, caseId=1, receivedAt=NOW)


def test_br3_5_a_code_for_an_unknown_address_has_no_resident():
    code = SignInCode(codeId="c", telegramAccount="1", codeFingerprint="f", issuedAt=NOW, status="valid")
    assert code.residentId is None


def test_fr8_3_every_new_button_fits_into_telegram():
    assert replace(MESSAGE, buttons=buttons(12)).buttons
    longest = max(ButtonAction, key=len)
    assert len(f"{longest}:999999999:999999999:liftRepairOutsideContract") <= 64


# --- Copies with old tables ----------------------------------------------------------------------


def test_br11_9_the_private_data_of_piece_1_is_refused_and_stays_as_it_was(tmp_path):
    path = tmp_path / "p.sqlite3"
    with sqlite3.connect(path) as db:  # piece 1 wrote no number
        db.execute("CREATE TABLE TelegramLink (telegramAccount TEXT, residentId TEXT, linkedAt TEXT)")
    db.close()
    before = path.read_bytes()
    store = SqliteStore(path)
    with pytest.raises(WrongTables, match="another version of FairShare"):
        store.prepare()
    store.close()
    assert path.read_bytes() == before


def test_br11_9_a_start_that_was_cut_off_can_be_repeated(tmp_path):
    first = SqliteStore(tmp_path / "p.sqlite3")
    first.entities = first.entities[:2]  # the stop came after the second table
    first.prepare()
    first.close()
    second = SqliteStore(tmp_path / "p.sqlite3")
    second.prepare()
    second.prepare()
    assert second.find(Draft) == []
    second.close()


def test_br11_9_the_tables_of_piece_1_are_refused(tables):
    tables.insert_once(ServiceInfo(infoKey="service", ownerId="mine", schemaVersion=1))
    with pytest.raises(WrongTables, match="another version of FairShare"):
        claim(tables, "mine")
