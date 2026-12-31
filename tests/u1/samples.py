"""One full and one minimal record of every entity. All values are invented."""

from datetime import UTC, date, datetime, timedelta, timezone

from fairshare.model import (
    Apartment,
    AwaitedInput,
    Case,
    CaseEvent,
    Charge,
    Clause,
    ClosingNotice,
    Document,
    Draft,
    Emergency,
    HandledMessage,
    IncomingText,
    Notice,
    OutgoingMessage,
    Proposal,
    Question,
    ReminderDay,
    Report,
    Resident,
    Rule,
    ServiceInfo,
    SignInCode,
    Split,
    TelegramLink,
)

NOW = datetime(2026, 12, 28, 10, 0, 0, 123456, tzinfo=UTC)
ISRAEL_WINTER = datetime(2026, 12, 28, 12, 30, tzinfo=timezone(timedelta(hours=2)))
ODD_TEXT = "  a, (b) ~and =1+1\nשלום \N{SLIGHTLY SMILING FACE} <b>'\"\\ "
SHARES = tuple((n, 0 if n < 3 else 125) for n in range(1, 11))

FULL = [
    Apartment(apartmentNumber=1, floorArea=70, isGroundFloor=True),
    Document(documentId="roof", version=2, title=ODD_TEXT, validUntil=date(2025, 12, 31), isLatest=True),
    Clause(clauseId="roof:2:2.1", documentId="roof", documentVersion=2, clauseNumber="2.1", text=ODD_TEXT),
    Rule(
        ruleId="R04", version=1, place="lift", fault="liftRepairOutsideContract", payer="shared",
        reason=ODD_TEXT, clauseId="roof:2:2.1", exemptApartments=(1, 2), exemptionReason="No use",
        status="active",
    ),
    Resident(residentId="res-01", name="Invented Name", apartmentNumber=1, emailFingerprint="abc"),
    TelegramLink(telegramAccount="100000001", residentId="res-01", linkedAt=NOW),
    SignInCode(
        codeId="c1", telegramAccount="100000001", residentId="res-01", codeFingerprint="abc", attempts=3,
        issuedAt=NOW, status="blocked",
    ),
    AwaitedInput(telegramAccount="100000001", kind="price", caseId=1, askedAt=NOW, expiresAt=ISRAEL_WINTER),
    HandledMessage(
        messageKey="tg-1", meaning="button", caseId=1, action="approve", targetNumber=1, receivedAt=NOW,
        status="finished", result="done", handledAt=NOW,
    ),
    IncomingText(
        messageKey="tg-7", residentId="res-01", telegramAccount="100000001", text=ODD_TEXT,
        awaitedReportId="report-tg-1", status="decided", route="question", questionKind="possibleShare",
        place="insideApartment", placeApartment=6, fault="leak", urgency="normal", liftRepair="none",
        priceWords="₪4,400", pressKey="tg-8", sortAttempts=3, answerAttempts=1, receivedAt=NOW,
        expiresAt=ISRAEL_WINTER,
    ),
    Question(messageKey="tg-7", residentId="res-01", kind="possibleShare", result="answered", askedAt=NOW),
    Report(
        reportId="report-tg-1", messageKey="tg-1", residentId="res-01", caseId=1, text=ODD_TEXT,
        place="insideApartment", placeApartment=6, fault="leak", urgency="urgent", receivedAt=ISRAEL_WINTER,
        readingResult="read", placeAnswer=ODD_TEXT, answerMessageKey="tg-2", answerReceivedAt=NOW,
        answerMeaning="completes", readAttempts=1, answerAttempts=2,
    ),
    Emergency(
        emergencyId="e1", messageKey="tg-1", text=ODD_TEXT, senderApartment=1, receivedAt=NOW, alertedAt=NOW,
        caseId=1,
    ),
    Case(
        caseId=1, originKey="report-tg-1", place="insideApartment", placeApartment=6, fault="leak",
        urgency="normal", state="joined", joinedToCaseId=2, currentProposalId="p-1-1",
        confirmedSplitId="s-1-1", openedAt=NOW, closedAt=NOW,
    ),
    Proposal(
        proposalId="p-1-1", caseId=1, payer="privateOwner", responsibleApartment=6, reason=ODD_TEXT,
        source="rule", ruleId="R05", ruleVersion=1, clauseId="roof:2:2.1", quote=ODD_TEXT,
        relatedCaseIds=(2, 3), status="approved",
    ),
    Draft(
        caseId=1, kind="shares", basedOn=1, shares=SHARES, reason=ODD_TEXT, lastKey="tg-5",
        expiresAt=ISRAEL_WINTER, decidedAt=NOW,
    ),
    Split(
        splitId="s-1-1",caseId=1, sequence=1, priceKey="tg-3", price=1000, shares=SHARES,
        exemptions=((1, "No, use"), (2, "No use")), changeReason="Agreed", status="confirmed",
    ),
    Charge(caseId=1, apartmentNumber=1, splitId="s-1-1", amount=0),
    CaseEvent(
        eventId="1:priced:s-1-1", caseId=1, action="priced", actorRole="committeeHead", reason="",
        proposalId="p-1-1", splitId="s-1-1", occurredAt=NOW,
    ),
    ClosingNotice(caseId=1, dueAt=NOW, finishedAt=ISRAEL_WINTER),
    Notice(
        noticeId=1, version=2, caseId=1, source="own", originKey="tg-20", text=ODD_TEXT, basis="p-1-1:decided",
        status="finished", warnings=("apartmentNumber", "emergencyWord"), attempts=3, recipients=("res-01", "res-02"),
        createdAt=NOW, endKey="tg-21", sentAt=ISRAEL_WINTER, summaryAt=NOW,
    ),
    ReminderDay(day=date(2026, 12, 28), result="sent", doneAt=NOW),
    OutgoingMessage(
        messageId="proposal:p-1-1", kind="proposal", audience="committeeHead", recipientChat="100000001",
        caseId=1, proposalId="p-1-1", text=ODD_TEXT, buttons=((("Approve", "approve:1:1"),),),
        status="delivered", attempts=1, nextAttemptAt=NOW, createdAt=NOW, deliveredAt=NOW,
    ),
    ServiceInfo(infoKey="other", ownerId="owner", schemaVersion=1),
]  # fmt: skip

MINIMAL = [
    Document(documentId="empty", version=1, title="", isLatest=False),
    Rule(
        ruleId="R01", version=1, place="roof", fault="leak", payer="shared", reason="", clauseId="roof:2:2.1",
        status="draft",
    ),
    Resident(residentId="res-02", name="", apartmentNumber=2),
    SignInCode(codeId="c2", telegramAccount="100000002", codeFingerprint="", issuedAt=NOW, status="valid"),
    AwaitedInput(telegramAccount="100000002", kind="place", reportId="r", askedAt=NOW, expiresAt=NOW),
    HandledMessage(messageKey="tg-9", meaning="notLinked", receivedAt=NOW),
    IncomingText(messageKey="tg-9", residentId="res-01", telegramAccount="100000001", text="", receivedAt=NOW),
    Question(messageKey="tg-9", residentId="res-01", kind="other", askedAt=NOW),
    Report(reportId="report-tg-9", messageKey="tg-9", residentId="res-01", text="", receivedAt=NOW),
    Emergency(emergencyId="e2", messageKey="tg-9", text="", receivedAt=NOW),
    Case(caseId=2, originKey="report-tg-9", place="unknown", fault="unknown", urgency="unknown", openedAt=NOW),
    Proposal(
        proposalId="p-2-1", caseId=2, payer="unclear", reason="", source="none", unclearReason="noRule"
    ),
    Draft(caseId=2, kind="correction", basedOn=1, lastKey="tg-9", expiresAt=NOW),
    Split(splitId="s-2-1",caseId=2, sequence=1, priceKey="tg-4", price=1000, shares=SHARES),
    CaseEvent(eventId="2:reported", caseId=2, action="reported", actorRole="resident", occurredAt=NOW),
    ClosingNotice(caseId=2, dueAt=NOW),
    Notice(noticeId=2, version=1, caseId=2, source="ai", originKey="tg-22", basis="none:open", createdAt=NOW),
    OutgoingMessage(
        messageId="askPlace:r", kind="askPlace", audience="resident", recipientChat="1", text="",
        nextAttemptAt=NOW, createdAt=NOW,
    ),
]  # fmt: skip

ALL = FULL + MINIMAL
