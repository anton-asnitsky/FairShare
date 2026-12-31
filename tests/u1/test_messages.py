"""Outbox and texts."""

from dataclasses import replace
from datetime import timedelta

import pytest

from fairshare import texts
from fairshare.building_records import Citation
from fairshare.model import Clause, MessageKind, OutgoingMessage, Proposal, Split
from fairshare.outbox import About, NotAllowed, Outbox, Outcome
from fairshare.texts import BREAK, LIMIT, SHORTENED, units
from tests.u1.helpers import HEAD, START, MovedClock, account, loaded_store
from tests.u1.samples import FULL, MINIMAL, SHARES

CLAUSE = Clause(
    clauseId="bylaws:2:6.1", documentId="bylaws", documentVersion=2, clauseNumber="6.1", text="The owner pays."
)
CITATION = Citation(CLAUSE, "Bylaws")
CASE = next(r for r in FULL if type(r).__name__ == "Case")
REPORT = replace(next(r for r in FULL if type(r).__name__ == "Report"), text="A pipe burst", placeAnswer="in 6")
PROPOSAL = Proposal(
    proposalId="p-1-1", caseId=1, payer="privateOwner", responsibleApartment=6, reason="It is their pipe.",
    source="rule", ruleId="R05", ruleVersion=3, clauseId=CLAUSE.clauseId, quote=CLAUSE.text,
)  # fmt: skip
UNCLEAR = next(r for r in MINIMAL if type(r).__name__ == "Proposal")


class Desk:
    def __init__(self):
        self.clock = MovedClock()
        self.store = loaded_store()
        self.outbox = Outbox(self.store, self.clock, HEAD)

    def ask(self, cause, chat=None):
        chat = chat or account(1)
        self.outbox.to_resident(MessageKind.ASK_PLACE, About(cause), chat, texts.ask_place())

    def collect(self):
        return [message.messageId for message in self.outbox.collect()]


@pytest.fixture
def desk():
    return Desk()


# --- Keeping and delivering ----------------------------------------------------------------------


def test_nfr8_the_same_cause_makes_one_message_and_a_new_cause_a_new_one(desk):
    for cause in ("a", "a", "b"):
        desk.ask(cause)
    assert [m.messageId for m in desk.store.find(OutgoingMessage)] == ["askPlace:a", "askPlace:b"]


def test_one_message_at_a_time_for_each_chat_in_their_order(desk):
    desk.ask("a")
    desk.ask("b")
    desk.ask("c", chat=account(2))
    assert desk.collect() == ["askPlace:a"]
    assert desk.collect() == ["askPlace:c"]
    assert desk.collect() == []  # both chats have a message on its way
    desk.outbox.report_delivery("askPlace:a", Outcome.DELIVERED)
    assert desk.collect() == ["askPlace:b"]


def test_workflow_10_a_later_message_does_not_overtake_one_that_waits_for_its_next_try(desk):
    desk.ask("a")
    desk.ask("b")
    desk.ask("c", chat=account(2))
    assert desk.collect() == ["askPlace:a"]
    desk.outbox.report_delivery("askPlace:a", Outcome.RETRY)
    assert desk.collect() == ["askPlace:c"]
    assert desk.collect() == []
    desk.clock.move(minutes=1)
    assert desk.collect() == ["askPlace:a"]
    desk.outbox.report_delivery("askPlace:a", Outcome.DELIVERED)
    assert desk.collect() == ["askPlace:b"]


def test_workflow_10_a_message_that_always_fails_does_not_block_its_chat_for_good(desk):
    desk.ask("bad")
    desk.ask("good")
    for minutes in (1, 2, 4):
        assert desk.collect() == ["askPlace:bad"]
        desk.outbox.report_delivery("askPlace:bad", Outcome.RETRY)
        assert desk.collect() == []
        desk.clock.move(minutes=minutes)
    assert desk.collect() == ["askPlace:bad"]
    desk.outbox.report_delivery("askPlace:bad", Outcome.RETRY)
    assert desk.collect() == ["askPlace:good"]
    desk.outbox.report_delivery("askPlace:good", Outcome.DELIVERED)
    desk.clock.move(minutes=8)
    assert desk.collect() == ["askPlace:bad"]  # it is still tried


def test_e5_hands_over_one_message_at_a_time(desk):
    """A quick retry in n8n repeats a step with all its messages, so others would arrive twice."""
    for number in range(3):
        desk.ask(f"r{number}", chat=str(number + 1))
    assert [len(desk.collect()) for _ in range(4)] == [1, 1, 1, 0]


def test_br11_5_without_a_result_it_is_sent_again_after_2_minutes(desk):
    desk.ask("a")
    assert desk.collect() == ["askPlace:a"]
    desk.clock.move(seconds=119)
    assert desk.collect() == []
    desk.clock.move(seconds=1)
    assert desk.collect() == ["askPlace:a"]


def test_br11_5_after_a_failure_the_wait_doubles_up_to_30_minutes(desk):
    desk.ask("a")
    for minutes in (1, 2, 4, 8, 16, 30, 30):
        assert desk.collect() == ["askPlace:a"]
        desk.outbox.report_delivery("askPlace:a", Outcome.RETRY)
        desk.clock.move(minutes=minutes, seconds=-1)
        assert desk.collect() == []
        desk.clock.move(seconds=1)


def test_br11_5_a_chat_that_cannot_be_reached_is_reported_once_with_the_case(desk):
    text = texts.decision(CASE, PROPOSAL, CITATION, None)
    desk.outbox.to_resident(MessageKind.DECISION, About("1:res-01", 1, "p-1-1"), account(1), text)
    desk.collect()
    for _ in range(2):
        desk.outbox.report_delivery("decision:1:res-01", Outcome.UNREACHABLE)
        desk.outbox.report_failures(HEAD)
    problems = [m for m in desk.store.find(OutgoingMessage) if m.kind == "deliveryProblem"]
    assert [(m.recipientChat, m.caseId) for m in problems] == [(HEAD, 1)]
    assert "Case 1" in problems[0].text
    desk.outbox.report_delivery("decision:1:res-01", Outcome.DELIVERED)  # too late, it stays failed
    assert desk.store.get(OutgoingMessage, messageId="decision:1:res-01").status == "failed"


def test_br11_5_a_committee_head_who_cannot_be_reached_is_tried_again(desk):
    text = texts.case_closed(1)
    desk.outbox.to_committee_head(MessageKind.CASE_CLOSED, About("p-1-1", 1), HEAD, text)
    for minutes in (1, 2, 4, 8, 16, 30, 30):
        assert desk.collect() == ["caseClosed:p-1-1"]
        desk.outbox.report_delivery("caseClosed:p-1-1", Outcome.UNREACHABLE)
        desk.outbox.report_failures(HEAD)
        desk.clock.move(minutes=minutes, seconds=-1)
        assert desk.collect() == []
        desk.clock.move(seconds=1)
    assert len(desk.store.find(OutgoingMessage)) == 1


def test_a_message_waits_until_the_committee_head_is_set(desk):
    text = texts.case_closed(1)
    desk.outbox.to_committee_head(MessageKind.CASE_CLOSED, About("p-1-1", 1), None, text)
    assert desk.store.find(OutgoingMessage) == []
    desk.outbox.to_committee_head(MessageKind.CASE_CLOSED, About("p-1-1", 1), HEAD, text)
    assert desk.collect() == ["caseClosed:p-1-1"]


# --- Who may read what ---------------------------------------------------------------------------


FOR_RESIDENTS = (
    *("askPlace", "notRegistered", "codeSent", "tooManyCodes", "wrongCode", "signedIn", "decision"),
    *("chooseKind", "answer", "questionRefused", "questionLimit"),  # BR13.15 replaces BR10.7
    *("closing", "notice"),  # BR18.7 replaces BR13.15
)


@pytest.mark.parametrize("kind", [k for k in MessageKind if k not in FOR_RESIDENTS])
def test_br10_2_br10_7_residents_get_only_the_allowed_kinds(desk, kind):
    with pytest.raises(NotAllowed):
        desk.outbox.to_resident(kind, About("x"), account(1), texts.ask_place())
    assert desk.store.find(OutgoingMessage) == []


def test_br8_8_a_text_for_another_reader_is_not_prepared(desk):
    with pytest.raises(NotAllowed):
        desk.outbox.to_resident(MessageKind.ASK_PLACE, About("x"), account(1), texts.case_closed(1))
    with pytest.raises(NotAllowed):
        desk.outbox.to_committee_head(MessageKind.DECISION, About("x"), HEAD, texts.case_closed(1))


def test_br10_4_a_private_fault_does_not_name_the_apartment():
    text = texts.decision(CASE, PROPOSAL, CITATION, None)
    assert "inside an apartment" in text and "The owner pays." in text and "No share is charged." in text
    assert "6" not in text.replace("clause 6.1", "")
    assert "A pipe burst" not in text


def test_br10_1_a_shared_fault_shows_only_the_own_share():
    shared = replace(PROPOSAL, payer="shared", responsibleApartment=None)
    text = texts.decision(replace(CASE, place="roof", placeApartment=None), shared, CITATION, 45000)
    assert "Your share: ₪450.00" in text
    assert text.count("₪") == 1


# --- What the committee head sees ----------------------------------------------------------------


def test_br8_1_the_proposal_shows_everything():
    text, buttons = texts.proposal_message(CASE, REPORT, PROPOSAL, CITATION)
    for part in (
        "To the committee head", "Case 1", "inside apartment 6", "Fault: leak", "Urgency: normal", '"A pipe burst"',
        '"in 6"', "the owner of apartment 6", "It is their pipe.", 'Bylaws, clause 6.1: "The owner pays."',
        "Source: rule R05, version 3",
    ):  # fmt: skip
        assert part in text
    decide = (("Approve", "approve:1:1"), ("Correct", "correct:1:1"), ("Reject", "reject:1:1"))
    assert buttons == (decide, (("Draft a notice", "notice:1"),))


def test_br8_2_br8_13_br7_3_an_unclear_proposal_shows_unknown_and_no_approve():
    case = next(r for r in MINIMAL if type(r).__name__ == "Case")
    text, buttons = texts.proposal_message(case, replace(REPORT, placeAnswer="no idea"), UNCLEAR, None)
    assert "Place: unknown" in text and "Fault: unknown" in text and "Urgency: unknown" in text
    assert "Source: none, no rule applies" in text
    assert buttons == ((("Correct", "correct:2:1"), ("Reject", "reject:2:1")), (("Draft a notice", "notice:2"),))


def test_br8_1_a_long_report_is_shortened_and_marked():
    long = replace(REPORT, text="\N{SLIGHTLY SMILING FACE}" * 2048, placeAnswer="x" * 4096)
    text, _ = texts.proposal_message(CASE, long, PROPOSAL, CITATION)
    assert units(text) <= LIMIT
    assert text.count(SHORTENED) == 2
    assert "Source: rule R05, version 3" in text


def test_br4_10_report_text_becomes_no_link_and_no_command():
    shown = texts.as_data("see http://evil.example/x or mail a@b.example, /start @someone #tag 3.5 <b>bold</b>")
    for clickable in ("http://", "evil.example", "a@b", "/start", "@someone", "#tag"):
        assert clickable not in shown
    assert shown.replace(BREAK, "") == (
        "see http://evil.example/x or mail a@b.example, /start @someone #tag 3.5 <b>bold</b>"
    )


def test_br9_4_the_shares_show_price_ten_shares_exemptions_and_sum():
    split = Split(
        splitId="s-7-2", caseId=7, sequence=2, priceKey="tg-1", price=1000, shares=SHARES,
        exemptions=((1, "Ground floor"), (2, "Ground floor")),
    )  # fmt: skip
    text, buttons = texts.show_shares(split)
    assert "Price: ₪10.00" in text and "Sum: ₪10.00" in text
    assert text.count("\nApartment ") == 10
    assert text.count("(exempt: Ground floor)") == 2
    assert buttons == (
        (("Confirm", "confirm:7:2"), ("Change price", "change:7:2"), ("Change shares", "shares:7:2")),
        (("Cancel", "cancelsplit:7:2"),),
    )


def test_waiting_messages_keep_their_time():
    desk = Desk()
    desk.ask("a")
    message = desk.outbox.collect()[0]
    assert (message.createdAt, message.nextAttemptAt) == (START, START + timedelta(minutes=2))
