"""Delivery: notices go last, hold back nothing, and cause no warnings of their own (step 6)."""

from datetime import timedelta

import pytest

from fairshare import texts
from fairshare.model import MessageKind, OutgoingMessage
from fairshare.outbox import About, NotAllowed, Outbox, Outcome
from tests.u1.helpers import HEAD, MovedClock, account
from tests.u3.world import copied_store

ME, OTHER = account(4), account(7)
NOTICE = texts.notice("The water is off on Tuesday.")
ANSWER = texts.cannot_answer()


class Desk:
    def __init__(self):
        self.store, self.clock = copied_store(), MovedClock()
        self.outbox = Outbox(self.store, self.clock, HEAD)

    def notices(self, *chats):
        for number, chat in enumerate(chats, 1):
            self.outbox.to_resident(MessageKind.NOTICE, About(f"1:1:{number}", 1), chat, NOTICE)

    def answer(self, key="tg-1", chat=ME):
        self.outbox.to_resident(MessageKind.ANSWER, About(key), chat, ANSWER)

    def next(self, outcome=Outcome.DELIVERED):
        """The next message, and what became of it."""
        found = self.outbox.collect()
        for message in found:
            if outcome:
                self.outbox.report_delivery(message.messageId, outcome)
        return found[0].messageId if found else None


@pytest.fixture
def desk():
    return Desk()


def test_br17_18_nfr30_an_answer_goes_out_before_the_notices_that_waited_for_longer(desk):
    desk.notices(ME, OTHER)
    desk.clock.move(minutes=1)
    desk.answer()
    desk.outbox.to_committee_head(MessageKind.CASE_CLOSED, About("p-1-1"), HEAD, texts.case_closed(1))
    assert [desk.next() for _ in range(5)] == ["answer:tg-1", "caseClosed:p-1-1", "notice:1:1:1", "notice:1:1:2", None]


def test_br17_18_a_notice_that_waits_for_its_next_try_holds_back_nothing(desk):
    desk.notices(ME)
    assert desk.next(Outcome.RETRY) == "notice:1:1:1"
    desk.answer()
    assert desk.next() == "answer:tg-1"
    assert desk.next() is None  # the notice still waits for its next try
    desk.clock.move(minutes=2)
    assert desk.next() == "notice:1:1:1"


def test_br17_18_a_second_notice_does_not_wait_for_the_first_one_either(desk):
    desk.notices(ME, ME)
    assert [desk.next(Outcome.RETRY), desk.next()] == ["notice:1:1:1", "notice:1:1:2"]


def test_br11_5_any_other_message_still_waits_for_an_older_one_to_the_same_chat(desk):
    desk.answer("tg-1")
    assert desk.next(Outcome.RETRY) == "answer:tg-1"
    desk.answer("tg-2")
    assert desk.next() is None


def test_br17_18_a_notice_on_its_way_holds_its_chat_for_two_minutes_at_most(desk):
    """The flow is sending it right now, so a second message could overtake it or arrive twice."""
    desk.notices(ME)
    desk.next(None)
    desk.answer()
    assert desk.next() is None
    desk.clock.move(minutes=2)
    assert desk.next() == "answer:tg-1"


def test_br17_13_a_failed_notice_causes_no_warning_but_a_failed_closing_message_does(desk):
    desk.notices(ME)
    closing = "To the resident\nCase 1 is closed: roof, leak."
    desk.outbox.to_resident(MessageKind.CLOSING, About("1:res-07", 1), OTHER, closing)
    assert {desk.next(Outcome.UNREACHABLE) for _ in range(2)} == {"closing:1:res-07", "notice:1:1:1"}
    for _ in range(2):
        desk.outbox.report_failures(HEAD)
    warnings = desk.store.find(OutgoingMessage, kind="deliveryProblem")
    assert [message.messageId for message in warnings] == ["deliveryProblem:closing:1:res-07"]  # BR18.6


@pytest.mark.parametrize("kind", ["noticePreview", "noticeReply", "noticeSummary", "reminder"])
def test_br18_7_fr10_2_what_is_for_the_committee_head_never_reaches_a_resident(desk, kind):
    with pytest.raises(NotAllowed):
        desk.outbox.to_resident(MessageKind(kind), About("x"), ME, NOTICE)
    assert desk.store.find(OutgoingMessage) == []


@pytest.mark.parametrize("kind", ["notice", "closing"])
def test_br18_7_the_new_texts_for_residents_have_no_buttons_and_name_their_reader(desk, kind):
    with pytest.raises(NotAllowed):
        desk.outbox.to_resident(MessageKind(kind), About("x"), ME, NOTICE, ((("Send", "sendnotice:1:1"),),))
    with pytest.raises(NotAllowed):
        desk.outbox.to_resident(MessageKind(kind), About("x"), ME, "Notice")
    assert desk.store.find(OutgoingMessage) == []


def test_br17_18_a_long_row_of_notices_goes_out_one_at_a_time(desk):
    desk.notices(*(account(number) for number in range(1, 11)))
    assert len(desk.outbox.collect()) == 1
    desk.clock.time += timedelta(seconds=1)
    assert [desk.next() for _ in range(10)].count(None) == 1  # the first one is still on its way
