"""The three new records and the new list values: every constraint of entities.md (step 3)."""

from dataclasses import replace
from datetime import date

import pytest

from fairshare.model import (
    ABOUT_A_NOTICE,
    NOTICE_STEPS,
    SCHEMA_VERSION,
    AwaitedInput,
    CaseEvent,
    ClosingNotice,
    HandledMessage,
    InvalidRecord,
    Notice,
    NoticeStatus,
    OutgoingMessage,
    ReminderDay,
)
from tests.u1.samples import FULL, NOW

DRAFTING = Notice(noticeId=1, version=1, caseId=1, source="ai", originKey="tg-1", basis="p-1-1:open", createdAt=NOW)
NO_DRAFT = replace(DRAFTING, status="noDraft")
UNSENT = replace(DRAFTING, status="unsent", text="My words")
OWN = replace(UNSENT, version=2, source="own", originKey="tg-2", warnings=("apartmentNumber",))
SEND = {"recipients": ("res-01", "res-02"), "sentAt": NOW, "endKey": "tg-3"}
SENDING = replace(OWN, status="sending", **SEND)
FINISHED = replace(SENDING, status="finished", summaryAt=NOW)
VERSIONS = {record.status: record for record in (DRAFTING, NO_DRAFT, UNSENT, SENDING, FINISHED)}


def test_fr13_1_a_new_notice_is_being_drafted_and_knows_no_text():
    made = (DRAFTING.status, DRAFTING.text, DRAFTING.attempts, DRAFTING.recipients, DRAFTING.sentAt, DRAFTING.warnings)
    assert made == ("drafting", None, 0, None, None, None)


@pytest.mark.parametrize(
    ("record", "changes"),
    [
        (DRAFTING, {"noticeId": 0}),
        (DRAFTING, {"version": 0}),
        (DRAFTING, {"caseId": 0}),
        (DRAFTING, {"source": "resident"}),
        (DRAFTING, {"source": "own"}),  # an own text is never being drafted
        (DRAFTING, {"text": "My words"}),
        (DRAFTING, {"attempts": 4}),
        (DRAFTING, {"attempts": -1}),
        (DRAFTING, {"status": "waiting"}),
        (NO_DRAFT, {"text": "My words"}),
        (UNSENT, {"text": None}),
        (UNSENT, {"text": ""}),
        (UNSENT, {"warnings": ("apartmentNumber",)}),  # only for an own text
        (UNSENT, {"recipients": ("res-01",)}),
        (UNSENT, {"sentAt": NOW}),
        (UNSENT, {"endKey": "tg-3"}),
        (OWN, {"warnings": ("rude",)}),
        (OWN, {"status": "ended", "text": None}),
        (SENDING, {"recipients": None}),
        (SENDING, {"recipients": ()}),
        (SENDING, {"recipients": (1, 2)}),
        (SENDING, {"sentAt": None}),
        (SENDING, {"endKey": None}),
        (SENDING, {"summaryAt": NOW}),
        (FINISHED, {"summaryAt": None}),
        (UNSENT, {"status": "discarded"}),  # by which press?
        (ClosingNotice(caseId=1, dueAt=NOW), {"caseId": 0}),
        (ClosingNotice(caseId=1, dueAt=NOW), {"dueAt": None}),
        (ReminderDay(day=date(2027, 1, 1), result="sent", doneAt=NOW), {"result": "late"}),
        (ReminderDay(day=date(2027, 1, 1), result="sent", doneAt=NOW), {"day": NOW}),
    ],
)
def test_fr13_1_fr14_1_fr15_1_a_record_that_breaks_the_design_cannot_be_made(record, changes):
    with pytest.raises(InvalidRecord) as error:
        replace(record, **changes)
    assert "My words" not in str(error.value)


@pytest.mark.parametrize("before", NoticeStatus)
def test_fr13_9_a_notice_takes_only_the_steps_of_the_design(before):
    more = {
        "sending": SEND,
        "discarded": {"endKey": "tg-3"},
        "finished": {"summaryAt": NOW},
        "unsent": {"text": "Words"},
    }
    record = VERSIONS.get(before)
    if record is None:
        ended = {"discarded": {"endKey": "tg-3"}}.get(before, {})
        record = replace(UNSENT, status=before, **ended)
    for after in NoticeStatus:
        if after in NOTICE_STEPS.get(before, ()):
            assert record.moved(after, **more.get(after, {})).status == after
        else:
            with pytest.raises(InvalidRecord, match="go back"):
                record.moved(after, **more.get(after, {}))


@pytest.mark.parametrize(
    "change", [{"text": "Other words"}, {"recipients": ("res-09",)}, {"sentAt": NOW}, {"endKey": "tg-9"}]
)
def test_br17_11_text_and_recipients_never_change_after_send(change):
    with pytest.raises(InvalidRecord, match="cannot change"):
        SENDING.moved(NoticeStatus.FINISHED, summaryAt=NOW, **change)
    done = SENDING.moved(NoticeStatus.FINISHED, summaryAt=NOW)
    assert (done.text, done.recipients, done.sentAt) == (SENDING.text, SENDING.recipients, SENDING.sentAt)


def test_fr13_1_a_press_about_a_notice_names_a_case_or_a_notice_and_nothing_else():
    draft = HandledMessage(messageKey="tg-1", meaning="noticeButton", action="notice", caseId=1, receivedAt=NOW)
    send = HandledMessage(
        messageKey="tg-1", meaning="noticeButton", action="sendnotice", targetNumber=1, receivedAt=NOW
    )
    for record, changes in (
        (draft, {"caseId": None}),
        (draft, {"targetNumber": 1}),
        (draft, {"action": "approve"}),
        (draft, {"action": None}),
        (draft, {"meaning": "button", "targetNumber": 1}),
        (send, {"caseId": 1}),
        (send, {"targetNumber": None}),
    ):
        with pytest.raises(InvalidRecord):
            replace(record, **changes)
    button = next(record for record in FULL if isinstance(record, HandledMessage))
    for action in ABOUT_A_NOTICE:
        with pytest.raises(InvalidRecord):
            replace(button, action=action)
    with pytest.raises(InvalidRecord):
        HandledMessage(messageKey="tg-1", meaning="noticeText", receivedAt=NOW)  # about which case?


def test_fr8_10_an_awaited_notice_text_names_its_case():
    awaited = AwaitedInput(telegramAccount="1", kind="noticeText", caseId=1, askedAt=NOW, expiresAt=NOW)
    with pytest.raises(InvalidRecord):
        replace(awaited, caseId=None)


@pytest.mark.parametrize("kind", ["notice", "closing"])
def test_br18_7_the_new_messages_to_residents_have_no_buttons(kind):
    message = OutgoingMessage(
        messageId=f"{kind}:1",
        kind=kind,
        audience="resident",
        recipientChat="1",
        text="",
        nextAttemptAt=NOW,
        createdAt=NOW,
    )
    with pytest.raises(InvalidRecord):
        replace(message, buttons=((("Send", "sendnotice:1:1"),),))


def test_nfr31_the_history_knows_the_three_new_lines_and_the_table_version_stays():
    line = next(record for record in FULL if isinstance(record, CaseEvent))
    for action in ("noticeSent", "noticeDiscarded", "closingSent"):
        assert replace(line, action=action).action == action
    assert SCHEMA_VERSION == 2
