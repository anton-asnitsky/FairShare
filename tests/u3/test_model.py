"""The two new records and the new list values: every constraint of entities.md (step 4)."""

import sqlite3
from dataclasses import replace

import pytest

from fairshare.model import HandledMessage, IncomingText, InvalidRecord, OutgoingMessage, Question, TextStatus
from fairshare.record_store.base import to_row
from fairshare.record_store.private import SqliteStore
from tests.u1.samples import FULL, NOW

NEW = IncomingText(messageKey="tg-1", residentId="res-04", telegramAccount="1", text="My words", receivedAt=NOW)
ASKED = replace(NEW, status="asked", expiresAt=NOW)
DECIDED = replace(NEW, status="decided", route="fault")
QUESTION = replace(NEW, status="decided", route="question", questionKind="document", priceWords="4400")
DONE = replace(NEW, status="done", route="fault", text=None)
ASKED_SOMETHING = Question(messageKey="tg-1", residentId="res-04", kind="document", askedAt=NOW)


def test_fr12_15_a_new_text_knows_nothing_but_who_wrote_what_and_when():
    assert (NEW.status, NEW.route, NEW.place, NEW.fault) == ("new", None, "unknown", "unknown")
    assert (NEW.sortAttempts, NEW.answerAttempts, NEW.awaitedReportId, NEW.expiresAt) == (0, 0, None, None)


@pytest.mark.parametrize(
    ("record", "changes"),
    [
        (NEW, {"text": None}),
        (NEW, {"status": "read"}),
        (NEW, {"route": "fault"}),  # the route is saved together with the decision
        (NEW, {"pressKey": "tg-2"}),
        (NEW, {"sortAttempts": 4}),
        (NEW, {"answerAttempts": -1}),
        (NEW, {"place": "roof", "placeApartment": 4}),
        (NEW, {"place": "insideApartment", "placeApartment": 11}),
        (NEW, {"questionKind": "money"}),
        (NEW, {"liftRepair": "maybe"}),
        (ASKED, {"expiresAt": None}),
        (DECIDED, {"route": None}),
        (DECIDED, {"route": "question"}),  # of which kind?
        (DECIDED, {"status": "done"}),  # BR12.12: it must be empty then
        (QUESTION, {"status": "done", "text": None}),  # the price words too
        (ASKED_SOMETHING, {"kind": "price"}),
        (ASKED_SOMETHING, {"result": "maybe"}),
    ],
)
def test_br12_12_a_record_that_breaks_the_design_cannot_be_made(record, changes):
    with pytest.raises(InvalidRecord) as error:
        replace(record, **changes)
    assert "My words" not in str(error.value) and "4400" not in str(error.value)


def test_br12_12_the_last_step_empties_a_text_and_no_step_goes_back():
    done = QUESTION.moved(TextStatus.DONE)
    assert (done.status, done.text, done.priceWords, done.questionKind) == ("done", None, None, "document")
    assert NEW.moved(TextStatus.DECIDED, route="unread").route == "unread"  # asked can be left out
    order = [NEW, ASKED, DECIDED, DONE]
    for at, record in enumerate(order):
        for earlier in list(TextStatus)[: at + 1]:
            with pytest.raises(InvalidRecord, match="go back"):
                record.moved(earlier)


def test_fr12_9_a_place_inside_an_apartment_is_known_without_its_number():
    assert replace(NEW, place="insideApartment").placeApartment is None


def test_br13_2_a_question_holds_no_text():
    assert set(to_row(ASKED_SOMETHING)) == {"messageKey", "residentId", "kind", "result", "askedAt"}


def test_br12_6_a_choice_names_its_action_and_its_text():
    choice = HandledMessage(messageKey="tg-2", meaning="choice", action="fault", targetNumber=1, receivedAt=NOW)
    for changes in ({"action": None}, {"targetNumber": None}, {"action": "approve"}, {"caseId": 1}):
        with pytest.raises(InvalidRecord):
            replace(choice, **changes)
    button = next(r for r in FULL if isinstance(r, HandledMessage))
    with pytest.raises(InvalidRecord):
        replace(button, action="question")  # never a button of the committee head
    with pytest.raises(InvalidRecord):
        HandledMessage(messageKey="tg-2", meaning="text", reportId="report-tg-2", receivedAt=NOW)


def test_br12_5_only_the_two_buttons_go_to_a_resident_and_no_question_has_a_case():
    message = OutgoingMessage(
        messageId="chooseKind:tg-1", kind="chooseKind", audience="resident", recipientChat="1", text="",
        buttons=((("Question", "question:tg-1"), ("Fault", "fault:tg-1")),), nextAttemptAt=NOW, createdAt=NOW,
    )  # fmt: skip
    for changes in ({"kind": "answer"}, {"kind": "decision"}, {"caseId": 1}):
        with pytest.raises(InvalidRecord):
            replace(message, **changes)
    for kind in ("answer", "questionRefused", "questionLimit"):
        assert replace(message, kind=kind, buttons=()).kind == kind


def test_nfr28_an_older_private_store_gets_the_two_tables(tmp_path):
    """The table version stays the same, so a copy of the first release opens without a change of its data."""
    path = tmp_path / "p.sqlite3"
    store = SqliteStore(path)
    store.prepare()
    store.close()
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE IncomingText")
        db.execute("DROP TABLE Question")
    db.close()
    again = SqliteStore(path)
    again.prepare()
    again.insert_once(NEW)
    assert again.find(IncomingText) == [NEW]
    again.close()
