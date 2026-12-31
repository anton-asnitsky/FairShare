"""Records and fixed lists, as decided in entities.md.

Field names are the column names of the design, so they are camelCase. A record checks itself
when it is made: a wrong value can neither be saved nor read back unnoticed.
"""

import dataclasses
import re
from dataclasses import MISSING, dataclass, field
from datetime import UTC, date, datetime
from enum import Enum, StrEnum
from functools import cache
from typing import Any, dataclass_transform

SCHEMA_VERSION = 2  # 1 was piece 1; the data of the two is never mixed
MAX_PRICE = 999_999_999  # agorot
MAX_REASON = 500  # characters (BR8.16)
MAX_BUTTONS = 12  # in one message (E5)
MAX_ATTEMPTS = 3  # of an AI model for one text (BR12.11), or for one draft of a notice (BR17.7)


class InvalidRecord(ValueError):
    """A record breaks a rule of entities.md. The message never holds the value."""


# --- Fixed lists ---------------------------------------------------------------------------------


class Place(StrEnum):
    ROOF = "roof"
    LOBBY = "lobby"
    STAIRWELL = "stairwell"
    LIFT = "lift"
    PARKING = "parking"
    GARDEN = "garden"
    OUTSIDE_WALLS = "outsideWalls"
    MAIN_PIPES = "mainPipes"
    INSIDE_APARTMENT = "insideApartment"
    UNKNOWN = "unknown"


class Fault(StrEnum):
    LEAK = "leak"
    BURST_PIPE = "burstPipe"
    BLOCKED_DRAIN = "blockedDrain"
    BROKEN_LIGHT = "brokenLight"
    BROKEN_DOOR_OR_GATE = "brokenDoorOrGate"
    WALL_CRACK = "wallCrack"
    ROUTINE_LIFT_FAULT = "routineLiftFault"
    LIFT_REPAIR_OUTSIDE_CONTRACT = "liftRepairOutsideContract"
    PESTS = "pests"
    NOISE = "noise"
    UNKNOWN = "unknown"


class Urgency(StrEnum):
    NORMAL = "normal"
    URGENT = "urgent"
    UNKNOWN = "unknown"


class Payer(StrEnum):
    SHARED = "shared"
    PRIVATE_OWNER = "privateOwner"
    COVERED = "covered"
    UNCLEAR = "unclear"  # proposals only


class RuleStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    NEEDS_REVIEW = "needsReview"
    SUPERSEDED = "superseded"


class ReadingResult(StrEnum):
    PENDING = "pending"
    PLACE_MISSING = "placeMissing"
    READ = "read"
    NOT_A_FAULT = "notAFault"
    UNAVAILABLE = "unavailable"


class AnswerMeaning(StrEnum):
    COMPLETES = "completes"
    NEW_REPORT = "newReport"
    NO_HELP = "noHelp"
    UNAVAILABLE = "unavailable"


class CaseState(StrEnum):
    WAITING_FOR_DECISION = "waitingForDecision"
    WAITING_FOR_PRICE = "waitingForPrice"
    DECIDED = "decided"
    CLOSED = "closed"
    REJECTED = "rejected"
    JOINED = "joined"


class ProposalStatus(StrEnum):
    CURRENT = "current"
    APPROVED = "approved"
    REJECTED = "rejected"
    REPLACED = "replaced"


class ProposalSource(StrEnum):
    RULE = "rule"
    AI_SUGGESTION = "aiSuggestion"
    NONE = "none"


class UnclearReason(StrEnum):
    NO_RULE = "noRule"
    CONFLICTING_RULES = "conflictingRules"
    PLACE_OR_FAULT_UNKNOWN = "placeOrFaultUnknown"
    NOT_A_FAULT = "notAFault"
    MODEL_UNAVAILABLE = "modelUnavailable"
    # No rule, and no usable suggestion either (BR7.9):
    NO_DOCUMENT = "noDocument"
    SUGGESTION_REJECTED = "suggestionRejected"
    SUGGESTION_UNAVAILABLE = "suggestionUnavailable"


class AiProblem(StrEnum):
    """Why the provider refuses every call, as far as the committee head can do something about it (BR13.20)."""

    CREDIT = "credit"
    KEY = "key"
    LIMIT = "limit"


class SplitStatus(StrEnum):
    SHOWN = "shown"
    REPLACED = "replaced"
    CANCELLED = "cancelled"
    CONFIRMING = "confirming"
    CONFIRMED = "confirmed"


class EventAction(StrEnum):
    REPORTED = "reported"
    PROPOSED = "proposed"
    CORRECTED = "corrected"
    APPROVED = "approved"
    REJECTED = "rejected"
    PRICED = "priced"
    PRICE_CANCELLED = "priceCancelled"
    CONFIRMED = "confirmed"
    CLOSED = "closed"
    JOINED = "joined"
    NOTICE_SENT = "noticeSent"  # these three are no new state of the case (BR16.4)
    NOTICE_DISCARDED = "noticeDiscarded"
    CLOSING_SENT = "closingSent"


class ActorRole(StrEnum):
    RESIDENT = "resident"
    COMMITTEE_HEAD = "committeeHead"
    SYSTEM = "system"


class AwaitedKind(StrEnum):
    PLACE = "place"
    PRICE = "price"
    REASON = "reason"
    SHARES = "shares"
    NOTICE_TEXT = "noticeText"


class DraftKind(StrEnum):
    CORRECTION = "correction"
    SHARES = "shares"


class Meaning(StrEnum):
    REPORT = "report"
    PLACE_ANSWER = "placeAnswer"
    PRICE = "price"
    BUTTON = "button"
    NOT_LINKED = "notLinked"
    SIGN_IN_EMAIL = "signInEmail"
    SIGN_IN_CODE = "signInCode"
    ALREADY_SIGNED_IN = "alreadySignedIn"
    REASON = "reason"
    SHARES = "shares"
    OPEN_EMERGENCY = "openEmergency"
    TEXT = "text"  # a new text; REPORT and PLACE_ANSWER stay readable, but are no longer written
    CHOICE = "choice"  # Question or Fault was pressed
    NOTICE_BUTTON = "noticeButton"  # not a press about a case, so it ends no change of one
    NOTICE_TEXT = "noticeText"


class TextStatus(StrEnum):
    """What became of a new text. It only moves forward."""

    NEW = "new"
    ASKED = "asked"
    DECIDED = "decided"
    DONE = "done"


class TextRoute(StrEnum):
    FAULT = "fault"
    QUESTION = "question"
    UNCLEAR = "unclear"  # neither a fault nor a question
    UNREAD = "unread"  # no model
    PLACE_ANSWER = "placeAnswer"


class QuestionKind(StrEnum):
    DOCUMENT = "document"
    OWN_REPORTS = "ownReports"
    POSSIBLE_SHARE = "possibleShare"
    OTHER = "other"


class LiftRepair(StrEnum):
    ROUTINE = "routine"
    OUTSIDE_CONTRACT = "outsideContract"
    UNCLEAR = "unclear"
    NONE = "none"


class QuestionResult(StrEnum):
    ANSWERED = "answered"
    REFUSED = "refused"
    OVER_LIMIT = "overLimit"


class HandledStatus(StrEnum):
    OPEN = "open"
    FINISHED = "finished"


class HandledResult(StrEnum):
    DONE = "done"
    REFUSED = "refused"
    NOT_SAVED = "notSaved"


class ButtonAction(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    PRICE = "price"
    CANCEL_PRICE = "cancelprice"
    CONFIRM = "confirm"
    CHANGE = "change"
    CANCEL_SPLIT = "cancelsplit"
    CLOSE = "close"
    CORRECT = "correct"
    FIX_PLACE = "fixplace"
    FIX_PAYER = "fixpayer"
    SET_PLACE = "setplace"
    SET_FAULT = "setfault"
    SET_PAYER = "setpayer"
    SET_APARTMENT = "setapt"
    CANCEL_DRAFT = "canceldraft"
    CHANGE_SHARES = "shares"
    OPEN = "open"  # its target is an emergency, not a case
    QUESTION = "question"  # these two are for residents; their target is a text
    FAULT = "fault"
    NOTICE = "notice"  # its target is a case; that of the next three is a version of a notice
    SEND_NOTICE = "sendnotice"
    OWN_NOTICE = "ownnotice"
    DROP_NOTICE = "dropnotice"


class NoticeSource(StrEnum):
    AI = "ai"
    OWN = "own"


class NoticeStatus(StrEnum):
    DRAFTING = "drafting"
    NO_DRAFT = "noDraft"
    UNSENT = "unsent"
    SENDING = "sending"
    FINISHED = "finished"
    REPLACED = "replaced"
    DISCARDED = "discarded"
    ENDED = "ended"


class NoticeWarning(StrEnum):
    APARTMENT_NUMBER = "apartmentNumber"
    EMERGENCY_WORD = "emergencyWord"


class ReminderResult(StrEnum):
    SENT = "sent"
    NOTHING_DUE = "nothingDue"


class MessageKind(StrEnum):
    ASK_PLACE = "askPlace"
    NOT_REGISTERED = "notRegistered"
    DECISION = "decision"
    PROPOSAL = "proposal"
    ASK_PRICE = "askPrice"
    PRICE_REFUSED = "priceRefused"
    SHOW_SHARES = "showShares"
    WAITING_FOR_PRICE = "waitingForPrice"
    CASE_DECIDED = "caseDecided"
    CASE_REJECTED = "caseRejected"
    CASE_CLOSED = "caseClosed"
    BUTTON_REFUSED = "buttonRefused"
    DELIVERY_PROBLEM = "deliveryProblem"
    CHARGE_PROBLEM = "chargeProblem"
    CODE_SENT = "codeSent"
    TOO_MANY_CODES = "tooManyCodes"
    WRONG_CODE = "wrongCode"
    SIGNED_IN = "signedIn"
    CORRECT_STEP = "correctStep"
    ASK_REASON = "askReason"
    ASK_SHARES = "askShares"
    INPUT_REFUSED = "inputRefused"
    NOTHING_CHANGED = "nothingChanged"
    DRAFT_CANCELLED = "draftCancelled"
    REPORT_JOINED = "reportJoined"
    CASE_JOINED = "caseJoined"
    CHOOSE_KIND = "chooseKind"
    ANSWER = "answer"
    QUESTION_REFUSED = "questionRefused"
    QUESTION_LIMIT = "questionLimit"
    AI_PROBLEM = "aiProblem"
    NOTICE = "notice"  # this one and the next go to residents
    CLOSING = "closing"
    NOTICE_PREVIEW = "noticePreview"
    NOTICE_REPLY = "noticeReply"
    NOTICE_SUMMARY = "noticeSummary"
    REMINDER = "reminder"


class Audience(StrEnum):
    RESIDENT = "resident"
    COMMITTEE_HEAD = "committeeHead"


class DeliveryStatus(StrEnum):
    WAITING = "waiting"
    HANDED_OVER = "handedOver"
    DELIVERED = "delivered"
    FAILED = "failed"


class CodeStatus(StrEnum):
    VALID = "valid"
    USED = "used"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


# The buttons of a resident on an unsure text (BR12.5), and the messages about texts and questions.
CHOICES_OF_A_TEXT = (ButtonAction.QUESTION, ButtonAction.FAULT)
ABOUT_A_TEXT = (MessageKind.CHOOSE_KIND, MessageKind.ANSWER, MessageKind.QUESTION_REFUSED, MessageKind.QUESTION_LIMIT)
# The buttons of the committee head about notices.
ABOUT_A_NOTICE = (ButtonAction.NOTICE, ButtonAction.SEND_NOTICE, ButtonAction.OWN_NOTICE, ButtonAction.DROP_NOTICE)

# Every step of a version of a notice. A step never goes back.
NOTICE_STEPS = {
    NoticeStatus.DRAFTING: (NoticeStatus.UNSENT, NoticeStatus.NO_DRAFT, NoticeStatus.ENDED),
    NoticeStatus.NO_DRAFT: (NoticeStatus.REPLACED, NoticeStatus.DISCARDED, NoticeStatus.ENDED),
    NoticeStatus.UNSENT: (
        NoticeStatus.SENDING,
        NoticeStatus.REPLACED,
        NoticeStatus.DISCARDED,
        NoticeStatus.ENDED,
    ),
    NoticeStatus.SENDING: (NoticeStatus.FINISHED,),
}
# A version that nobody has sent, and that can still become one that is sent (BR17.3).
NOT_SENT = (NoticeStatus.DRAFTING, NoticeStatus.NO_DRAFT, NoticeStatus.UNSENT)


# --- Columns -------------------------------------------------------------------------------------


class StoreName(Enum):
    TABLES = "tables"  # NocoDB
    PRIVATE = "private"  # SQLite on this PC


class Kind(Enum):
    TEXT = "text"
    LONG_TEXT = "long text"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    DATE = "date"
    TIME = "time"
    LIST = "list"


@dataclass(frozen=True)
class Column:
    kind: Kind
    required: bool = True
    allowed: tuple[str, ...] = ()
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True)
class Table:
    name: str
    store: StoreName
    key: tuple[str, ...]
    unique: tuple[str, ...]
    columns: dict[str, Column]


def _col(kind: Kind, optional: bool, default: Any = MISSING, **limits: Any) -> Any:
    column = Column(kind, required=not optional, **limits)
    if optional:
        default = None
    if isinstance(default, tuple):
        return field(default_factory=lambda: default, metadata={"column": column})
    return field(default=default, metadata={"column": column})


def a_text(optional: bool = False) -> Any:
    return _col(Kind.TEXT, optional)


def a_long_text(optional: bool = False) -> Any:
    return _col(Kind.LONG_TEXT, optional)


def a_number(optional: bool = False, default: Any = MISSING, min: int | None = None, max: int | None = None) -> Any:
    return _col(Kind.INTEGER, optional, default, min=min, max=max)


def a_flag() -> Any:
    return _col(Kind.BOOLEAN, False)


def a_day(optional: bool = False) -> Any:
    return _col(Kind.DATE, optional)


def a_moment(optional: bool = False) -> Any:
    return _col(Kind.TIME, optional)


def a_list(optional: bool = False, default: Any = MISSING) -> Any:
    return _col(Kind.LIST, optional, default)


def a_choice(allowed: Any, optional: bool = False, default: Any = MISSING) -> Any:
    return _col(Kind.TEXT, optional, default, allowed=tuple(str(value) for value in allowed))


@dataclass_transform(
    kw_only_default=True,
    frozen_default=True,
    field_specifiers=(a_text, a_long_text, a_number, a_flag, a_day, a_moment, a_list, a_choice),
)
def entity(store: StoreName, key: tuple[str, ...], unique: tuple[str, ...] = ()) -> Any:
    def make(cls: type) -> type:
        made = dataclass(frozen=True, kw_only=True)(cls)
        columns = {f.name: f.metadata["column"] for f in dataclasses.fields(made)}
        made.table = Table(cls.__name__, store, key, unique, columns)
        return made

    return make


class Record:
    """Checks the columns, then the rules between columns."""

    table: Table

    def __post_init__(self) -> None:
        for name, column in self.table.columns.items():
            value = getattr(self, name)
            if value is None:
                self.need(not column.required, f"{name} is missing")
                continue
            self.need(_fits(column, value), f"{name} has a value that is not allowed")
            if column.kind is Kind.TIME:
                object.__setattr__(self, name, value.astimezone(UTC))
            elif column.kind is Kind.LIST:
                object.__setattr__(self, name, _frozen(value))
        self.check()

    def check(self) -> None:
        """Rules between columns; most entities have none."""

    def need(self, holds: bool, problem: str) -> None:
        if not holds:
            raise InvalidRecord(f"{type(self).__name__}: {problem}")

    def need_with(self, name: str, wanted: bool) -> None:
        """The column is filled exactly when it is wanted."""
        self.need((getattr(self, name) is not None) == wanted, f"{name} is missing or not expected")


def _fits(column: Column, value: Any) -> bool:
    match column.kind:
        case Kind.TEXT | Kind.LONG_TEXT:
            return isinstance(value, str) and (not column.allowed or value in column.allowed)
        case Kind.INTEGER:  # a bool is not a number here
            low = column.min is None or (type(value) is int and value >= column.min)
            high = column.max is None or (type(value) is int and value <= column.max)
            return type(value) is int and low and high
        case Kind.BOOLEAN:
            return type(value) is bool
        case Kind.DATE:
            return type(value) is date
        case Kind.TIME:
            return isinstance(value, datetime) and value.tzinfo is not None
        case Kind.LIST:
            return isinstance(value, tuple | list)
    return False


def _frozen(value: Any) -> Any:
    return tuple(_frozen(entry) for entry in value) if isinstance(value, tuple | list) else value


def _is_apartment(value: Any) -> bool:
    return type(value) is int and 1 <= value <= 10


def _check_shares(record: Any) -> None:
    """Ten whole amounts, for apartments 1 to 10 in this order."""
    pairs = all(len(share) == 2 and type(share[1]) is int and share[1] >= 0 for share in record.shares)
    record.need(pairs, "shares has a wrong entry")
    record.need([share[0] for share in record.shares] == list(range(1, 11)), "shares are not ten apartments")


TABLES, PRIVATE = StoreName.TABLES, StoreName.PRIVATE


# --- Building, documents, rules (BuildingRecords) ------------------------------------------------


@entity(TABLES, key=("apartmentNumber",))
class Apartment(Record):
    apartmentNumber: int = a_number(min=1, max=10)
    floorArea: int = a_number(min=1)
    isGroundFloor: bool = a_flag()


@entity(TABLES, key=("documentId", "version"))
class Document(Record):
    documentId: str = a_text()
    version: int = a_number(min=1)
    title: str = a_text()
    validUntil: date | None = a_day(optional=True)
    isLatest: bool = a_flag()


@entity(TABLES, key=("clauseId",))
class Clause(Record):
    clauseId: str = a_text()
    documentId: str = a_text()
    documentVersion: int = a_number(min=1)
    clauseNumber: str = a_text()
    text: str = a_long_text()

    def check(self) -> None:
        expected = f"{self.documentId}:{self.documentVersion}:{self.clauseNumber}"
        self.need(self.clauseId == expected, "clauseId is not the key of this clause")


@entity(TABLES, key=("ruleId", "version"))
class Rule(Record):
    ruleId: str = a_text()
    version: int = a_number(min=1)
    place: str = a_choice([p for p in Place if p is not Place.UNKNOWN])
    fault: str = a_choice([f for f in Fault if f is not Fault.UNKNOWN])
    payer: str = a_choice([Payer.SHARED, Payer.PRIVATE_OWNER, Payer.COVERED])
    reason: str = a_long_text()
    clauseId: str = a_text()
    exemptApartments: tuple[int, ...] = a_list(default=())
    exemptionReason: str | None = a_long_text(optional=True)
    status: str = a_choice(RuleStatus)

    def check(self) -> None:
        exempt = self.exemptApartments
        self.need(all(map(_is_apartment, exempt)), "exemptApartments has a wrong apartment")
        self.need(len(set(exempt)) == len(exempt) < 10, "exemptApartments repeats or names all apartments")
        self.need(not exempt or self.payer == Payer.SHARED, "only a shared rule can exempt apartments")
        self.need(not exempt or bool(self.exemptionReason), "exemptionReason is missing")


# --- People (Identity) ---------------------------------------------------------------------------


@entity(TABLES, key=("residentId",))
class Resident(Record):
    residentId: str = a_text()
    name: str = a_text()
    apartmentNumber: int = a_number(min=1, max=10)
    emailFingerprint: str | None = a_text(optional=True)  # without one, this resident cannot sign in


@entity(PRIVATE, key=("telegramAccount",))
class TelegramLink(Record):
    telegramAccount: str = a_text()
    residentId: str = a_text()
    linkedAt: datetime = a_moment()


@entity(PRIVATE, key=("codeId",))
class SignInCode(Record):
    codeId: str = a_text()
    telegramAccount: str = a_text()
    residentId: str | None = a_text(optional=True)  # empty: the address is not known (BR3.5)
    codeFingerprint: str = a_text()
    attempts: int = a_number(default=0, min=0, max=3)
    issuedAt: datetime = a_moment()
    status: str = a_choice(CodeStatus)


# --- Conversation (ConversationRouter) -----------------------------------------------------------


@entity(PRIVATE, key=("telegramAccount", "kind"))
class AwaitedInput(Record):
    telegramAccount: str = a_text()
    kind: str = a_choice(AwaitedKind)
    caseId: int | None = a_number(optional=True, min=1)
    reportId: str | None = a_text(optional=True)
    askedAt: datetime = a_moment()
    expiresAt: datetime = a_moment()

    def check(self) -> None:
        self.need_with("caseId", self.kind != AwaitedKind.PLACE)
        self.need_with("reportId", self.kind == AwaitedKind.PLACE)


@entity(PRIVATE, key=("messageKey",))
class HandledMessage(Record):
    messageKey: str = a_text()
    meaning: str = a_choice(Meaning)
    reportId: str | None = a_text(optional=True)
    caseId: int | None = a_number(optional=True, min=1)
    action: str | None = a_choice(ButtonAction, optional=True)  # added by the code plan
    targetNumber: int | None = a_number(optional=True, min=1)  # added by the code plan
    receivedAt: datetime = a_moment()
    status: str = a_choice(HandledStatus, default=HandledStatus.OPEN)
    result: str | None = a_choice(HandledResult, optional=True)
    handledAt: datetime | None = a_moment(optional=True)

    def check(self) -> None:
        self.need_with("reportId", self.meaning in (Meaning.REPORT, Meaning.PLACE_ANSWER))
        about_a_case = (Meaning.PRICE, Meaning.BUTTON, Meaning.REASON, Meaning.SHARES, Meaning.NOTICE_TEXT)
        about_a_notice = self.meaning == Meaning.NOTICE_BUTTON
        drafts = about_a_notice and self.action == ButtonAction.NOTICE  # the only one of them that names a case
        self.need_with("caseId", self.meaning in about_a_case or drafts)
        self.need_with("action", self.meaning in (Meaning.BUTTON, Meaning.CHOICE) or about_a_notice)
        if self.action is not None:
            self.need((self.action in CHOICES_OF_A_TEXT) == (self.meaning == Meaning.CHOICE), "action does not fit")
            self.need((self.action in ABOUT_A_NOTICE) == about_a_notice, "action does not fit")
        with_target = self.meaning == Meaning.BUTTON and self.action != ButtonAction.CLOSE
        with_target = with_target or (about_a_notice and not drafts)  # the number of the notice
        self.need_with("targetNumber", with_target or self.meaning == Meaning.CHOICE)
        self.need_with("result", self.status == HandledStatus.FINISHED)
        self.need_with("handledAt", self.status == HandledStatus.FINISHED)


@entity(PRIVATE, key=("messageKey",))
class IncomingText(Record):
    """A new text, saved before any AI model sees it (BR12.2). It is empty once it is done (BR12.12)."""

    messageKey: str = a_text()
    residentId: str = a_text()
    telegramAccount: str = a_text()
    text: str | None = a_long_text(optional=True)
    awaitedReportId: str | None = a_text(optional=True)
    status: str = a_choice(TextStatus, default=TextStatus.NEW)
    route: str | None = a_choice(TextRoute, optional=True)
    questionKind: str | None = a_choice(QuestionKind, optional=True)
    place: str = a_choice(Place, default=Place.UNKNOWN)
    placeApartment: int | None = a_number(optional=True, min=1, max=10)
    fault: str = a_choice(Fault, default=Fault.UNKNOWN)
    urgency: str | None = a_choice(Urgency, optional=True)
    liftRepair: str | None = a_choice(LiftRepair, optional=True)
    priceWords: str | None = a_text(optional=True)
    pressKey: str | None = a_text(optional=True)
    sortAttempts: int = a_number(default=0, min=0, max=MAX_ATTEMPTS)
    answerAttempts: int = a_number(default=0, min=0, max=MAX_ATTEMPTS)
    receivedAt: datetime = a_moment()
    expiresAt: datetime | None = a_moment(optional=True)

    def check(self) -> None:
        done, decided = self.status == TextStatus.DONE, self.status in (TextStatus.DECIDED, TextStatus.DONE)
        self.need_with("text", not done)
        self.need(not done or self.priceWords is None, "priceWords of a text that is done")
        self.need_with("route", decided)
        self.need(self.route != TextRoute.QUESTION or self.questionKind is not None, "questionKind is missing")
        self.need(decided or self.pressKey is None, "pressKey before the text was decided")
        self.need(self.status != TextStatus.ASKED or self.expiresAt is not None, "expiresAt is missing")
        # "In an apartment" without its number is a place too, for a possible share.
        inside = self.place == Place.INSIDE_APARTMENT
        self.need(self.placeApartment is None or inside, "placeApartment without its place")

    def moved(self, status: TextStatus, **changes: Any) -> IncomingText:
        """The text one step further. A step never goes back; it is emptied with the last one."""
        steps = list(TextStatus)
        self.need(steps.index(status) > steps.index(TextStatus(self.status)), "status cannot go back")
        emptied = {"text": None, "priceWords": None} if status is TextStatus.DONE else {}
        return dataclasses.replace(self, status=status, **changes, **emptied)


@entity(PRIVATE, key=("messageKey",))
class Question(Record):
    """That a resident asked something. It counts for the limits, and holds no text (BR13.2)."""

    messageKey: str = a_text()
    residentId: str = a_text()
    kind: str = a_choice(QuestionKind)
    result: str | None = a_choice(QuestionResult, optional=True)  # empty while the answer is being prepared
    askedAt: datetime = a_moment()


# --- Cases and money (CaseManager) ---------------------------------------------------------------


def _check_place(record: Any) -> None:
    record.need_with("placeApartment", record.place == Place.INSIDE_APARTMENT)


@entity(TABLES, key=("reportId",), unique=("messageKey", "answerMessageKey"))
class Report(Record):
    reportId: str = a_text()
    messageKey: str = a_text()
    residentId: str = a_text()
    caseId: int | None = a_number(optional=True, min=1)
    text: str = a_long_text()
    place: str = a_choice(Place, default=Place.UNKNOWN)
    placeApartment: int | None = a_number(optional=True, min=1, max=10)
    fault: str = a_choice(Fault, default=Fault.UNKNOWN)
    urgency: str = a_choice(Urgency, default=Urgency.UNKNOWN)
    receivedAt: datetime = a_moment()
    readingResult: str = a_choice(ReadingResult, default=ReadingResult.PENDING)
    placeAnswer: str | None = a_long_text(optional=True)
    answerMessageKey: str | None = a_text(optional=True)
    answerReceivedAt: datetime | None = a_moment(optional=True)
    answerMeaning: str | None = a_choice(AnswerMeaning, optional=True)
    readAttempts: int = a_number(default=0, min=0)
    answerAttempts: int = a_number(default=0, min=0)  # added by the code plan

    def check(self) -> None:
        _check_place(self)
        answered = self.answerMessageKey is not None
        self.need_with("placeAnswer", answered)
        self.need_with("answerReceivedAt", answered)
        self.need(answered or self.answerMeaning is None, "answerMeaning without an answer")


@entity(TABLES, key=("emergencyId",), unique=("messageKey",))
class Emergency(Record):
    emergencyId: str = a_text()
    messageKey: str = a_text()
    text: str = a_long_text()
    senderApartment: int | None = a_number(optional=True, min=1, max=10)
    receivedAt: datetime = a_moment()
    alertedAt: datetime | None = a_moment(optional=True)
    caseId: int | None = a_number(optional=True, min=1)


@entity(TABLES, key=("caseId",), unique=("originKey",))
class Case(Record):
    caseId: int = a_number(min=1)
    originKey: str = a_text()
    place: str = a_choice(Place)
    placeApartment: int | None = a_number(optional=True, min=1, max=10)
    fault: str = a_choice(Fault)
    urgency: str = a_choice(Urgency)
    state: str = a_choice(CaseState, default=CaseState.WAITING_FOR_DECISION)
    joinedToCaseId: int | None = a_number(optional=True, min=1)
    currentProposalId: str | None = a_text(optional=True)
    confirmedSplitId: str | None = a_text(optional=True)
    openedAt: datetime = a_moment()
    closedAt: datetime | None = a_moment(optional=True)

    def check(self) -> None:
        _check_place(self)
        ended = self.state in (CaseState.CLOSED, CaseState.REJECTED, CaseState.JOINED)
        self.need_with("closedAt", ended)
        self.need_with("joinedToCaseId", self.state == CaseState.JOINED)
        self.need(self.joinedToCaseId != self.caseId, "joinedToCaseId is the case itself")


@entity(TABLES, key=("proposalId",))
class Proposal(Record):
    proposalId: str = a_text()
    caseId: int = a_number(min=1)
    payer: str = a_choice(Payer)
    responsibleApartment: int | None = a_number(optional=True, min=1, max=10)
    reason: str = a_long_text()
    source: str = a_choice(ProposalSource)
    unclearReason: str | None = a_choice(UnclearReason, optional=True)
    ruleId: str | None = a_text(optional=True)
    ruleVersion: int | None = a_number(optional=True, min=1)
    clauseId: str | None = a_text(optional=True)
    quote: str | None = a_long_text(optional=True)
    relatedCaseIds: tuple[int, ...] | None = a_list(optional=True)
    status: str = a_choice(ProposalStatus, default=ProposalStatus.CURRENT)

    def check(self) -> None:
        self.need_with("responsibleApartment", self.payer == Payer.PRIVATE_OWNER)
        self.need_with("unclearReason", self.payer == Payer.UNCLEAR)
        # No source, but a payer: the committee head chose it (BR8.18).
        self.need(self.payer != Payer.UNCLEAR or self.source == ProposalSource.NONE, "an unclear payer has a source")
        for name in ("ruleId", "ruleVersion"):
            self.need_with(name, self.source == ProposalSource.RULE)
        for name in ("clauseId", "quote"):
            self.need_with(name, self.source != ProposalSource.NONE)


@entity(PRIVATE, key=("caseId",))
class Draft(Record):
    """A correction or a change of shares that has begun. It counts from decidedAt on (BR11.15)."""

    caseId: int = a_number(min=1)
    kind: str = a_choice(DraftKind)
    basedOn: int = a_number(min=1)  # the number of the proposal, or of the split for shares
    place: str | None = a_choice([p for p in Place if p is not Place.UNKNOWN], optional=True)
    placeApartment: int | None = a_number(optional=True, min=1, max=10)
    fault: str | None = a_choice([f for f in Fault if f is not Fault.UNKNOWN], optional=True)
    payer: str | None = a_choice([Payer.SHARED, Payer.PRIVATE_OWNER, Payer.COVERED], optional=True)
    responsibleApartment: int | None = a_number(optional=True, min=1, max=10)
    shares: tuple[tuple[int, int], ...] | None = a_list(optional=True)
    reason: str | None = a_long_text(optional=True)
    lastKey: str = a_text()
    expiresAt: datetime = a_moment()
    decidedAt: datetime | None = a_moment(optional=True)

    @property
    def complete(self) -> bool:
        """All choices are made; only a reason may still be missing."""
        if self.kind == DraftKind.SHARES:
            return self.shares is not None
        if self.payer is not None:
            return (self.responsibleApartment is not None) == (self.payer == Payer.PRIVATE_OWNER)
        placed = (self.placeApartment is not None) == (self.place == Place.INSIDE_APARTMENT)
        return self.place is not None and placed and self.fault is not None

    def check(self) -> None:
        chosen = (self.place, self.placeApartment, self.fault, self.payer, self.responsibleApartment)
        for_shares = self.kind == DraftKind.SHARES
        self.need(not for_shares or not any(chosen), "a change of shares holds a correction")
        self.need(for_shares or self.shares is None, "a correction holds shares")
        self.need(not (self.payer and (self.place or self.fault)), "payer together with place or fault")
        inside = self.place == Place.INSIDE_APARTMENT
        self.need(self.placeApartment is None or inside, "placeApartment without its place")
        private = self.payer == Payer.PRIVATE_OWNER
        self.need(self.responsibleApartment is None or private, "responsibleApartment without its payer")
        if self.shares is not None:
            _check_shares(self)
        if self.reason is not None:
            self.need(1 <= len(self.reason) <= MAX_REASON, "reason is empty or too long")
        self.need(self.complete or (self.reason is None and self.decidedAt is None), "a choice is missing")
        needs_reason = for_shares or self.payer is not None
        self.need(not (self.decidedAt and needs_reason) or self.reason is not None, "the reason is missing")


@entity(TABLES, key=("splitId",), unique=("priceKey",))
class Split(Record):
    splitId: str = a_text()
    caseId: int = a_number(min=1)
    sequence: int = a_number(min=1)
    priceKey: str = a_text()
    price: int = a_number(min=1, max=MAX_PRICE)
    shares: tuple[tuple[int, int], ...] = a_list()  # (apartment, agorot)
    exemptions: tuple[tuple[int, str], ...] = a_list(default=())  # (apartment, reason)
    changeReason: str | None = a_long_text(optional=True)  # filled: the shares were changed by hand
    status: str = a_choice(SplitStatus, default=SplitStatus.SHOWN)

    def check(self) -> None:
        _check_shares(self)
        self.need(sum(share[1] for share in self.shares) == self.price, "shares do not add up to the price")
        named = all(len(e) == 2 and _is_apartment(e[0]) and isinstance(e[1], str) for e in self.exemptions)
        self.need(named, "exemptions has a wrong entry")


@entity(TABLES, key=("caseId", "apartmentNumber"))
class Charge(Record):
    caseId: int = a_number(min=1)
    apartmentNumber: int = a_number(min=1, max=10)
    splitId: str = a_text()
    amount: int = a_number(min=0, max=MAX_PRICE)


@entity(TABLES, key=("eventId",))
class CaseEvent(Record):
    eventId: str = a_text()
    caseId: int = a_number(min=1)
    action: str = a_choice(EventAction)
    actorRole: str = a_choice(ActorRole)
    reason: str | None = a_long_text(optional=True)
    proposalId: str | None = a_text(optional=True)
    splitId: str | None = a_text(optional=True)
    occurredAt: datetime = a_moment()


@entity(PRIVATE, key=("caseId",))
class ClosingNotice(Record):
    """That the closing message of a case is due (BR18.1). It counts only when the case is closed. A closed
    case without one was closed before there was such a message, and stays silent (BR18.4)."""

    caseId: int = a_number(min=1)
    dueAt: datetime = a_moment()
    finishedAt: datetime | None = a_moment(optional=True)


# --- Notices and the reminder (Notices, DailyReminder) -------------------------------------------


@entity(PRIVATE, key=("noticeId", "version"), unique=("originKey", "endKey"))
class Notice(Record):
    """One version of a message to all signed-in residents. Nothing is sent before `sending` (BR17.11)."""

    noticeId: int = a_number(min=1)
    version: int = a_number(min=1)
    caseId: int = a_number(min=1)
    source: str = a_choice(NoticeSource)
    originKey: str = a_text()  # the press or the text that made this version
    text: str | None = a_long_text(optional=True)  # the whole message, as residents get it
    basis: str = a_text()  # the proposal of the case, and whether it was decided
    status: str = a_choice(NoticeStatus, default=NoticeStatus.DRAFTING)
    warnings: tuple[str, ...] | None = a_list(optional=True)
    attempts: int = a_number(default=0, min=0, max=MAX_ATTEMPTS)
    recipients: tuple[str, ...] | None = a_list(optional=True)
    createdAt: datetime = a_moment()
    endKey: str | None = a_text(optional=True)  # the press of Send or Discard that counted
    sentAt: datetime | None = a_moment(optional=True)
    summaryAt: datetime | None = a_moment(optional=True)

    def check(self) -> None:
        by_ai, sent = self.source == NoticeSource.AI, self.status in (NoticeStatus.SENDING, NoticeStatus.FINISHED)
        waits = self.status in (NoticeStatus.DRAFTING, NoticeStatus.NO_DRAFT)
        self.need(not waits or (by_ai and self.text is None), "a version without a draft has a text")
        self.need(bool(self.text) or waits or (by_ai and not sent and self.status != NoticeStatus.UNSENT), "no text")
        self.need(all(w in list(NoticeWarning) for w in self.warnings or ()), "warnings has a wrong entry")
        self.need(not (by_ai and self.warnings), "a warning about a draft of the AI")
        self.need(all(isinstance(who, str) for who in self.recipients or ()), "recipients has a wrong entry")
        self.need(bool(self.recipients) == sent, "recipients is missing or not expected")
        self.need_with("sentAt", sent)
        self.need_with("endKey", sent or self.status == NoticeStatus.DISCARDED)
        self.need_with("summaryAt", self.status == NoticeStatus.FINISHED)

    def moved(self, status: NoticeStatus, **changes: Any) -> Notice:
        """The version one step further. After Send its text, recipients and time never change."""
        self.need(status in NOTICE_STEPS.get(NoticeStatus(self.status), ()), "status cannot go back")
        self.need(status != NoticeStatus.FINISHED or set(changes) == {"summaryAt"}, "a sent notice cannot change")
        return dataclasses.replace(self, status=status, **changes)


@entity(PRIVATE, key=("day",))
class ReminderDay(Record):
    """That the reminder of one day is done (BR19.4)."""

    day: date = a_day()  # in Israel
    result: str = a_choice(ReminderResult)
    doneAt: datetime = a_moment()


# --- Messages (Outbox) ---------------------------------------------------------------------------


@entity(PRIVATE, key=("messageId",))
class OutgoingMessage(Record):
    messageId: str = a_text()
    kind: str = a_choice(MessageKind)
    audience: str = a_choice(Audience)
    recipientChat: str = a_text()
    caseId: int | None = a_number(optional=True, min=1)
    proposalId: str | None = a_text(optional=True)
    text: str = a_long_text()
    buttons: tuple[tuple[tuple[str, str], ...], ...] = a_list(default=())  # rows of (label, value)
    status: str = a_choice(DeliveryStatus, default=DeliveryStatus.WAITING)
    attempts: int = a_number(default=0, min=0)
    nextAttemptAt: datetime = a_moment()
    createdAt: datetime = a_moment()
    deliveredAt: datetime | None = a_moment(optional=True)

    def check(self) -> None:
        for row in self.buttons:
            for button in row:
                fits = len(button) == 2 and all(isinstance(part, str) for part in button)
                self.need(fits and len(button[1].encode()) <= 64, "buttons has a wrong entry")
        self.need(sum(len(row) for row in self.buttons) <= MAX_BUTTONS, "too many buttons")
        for_resident = self.audience == Audience.RESIDENT
        self.need(not (for_resident and self.buttons) or self.kind == MessageKind.CHOOSE_KIND, "buttons for a resident")
        self.need(self.kind not in ABOUT_A_TEXT or self.caseId is None, "a question has no case")


# --- Which copy owns the data (added by the code plan, BR11.9) -----------------------------------


@entity(TABLES, key=("infoKey",))
class ServiceInfo(Record):
    infoKey: str = a_text()
    ownerId: str = a_text()
    schemaVersion: int = a_number(min=1)


ENTITIES: tuple[type[Record], ...] = (
    Apartment, Document, Clause, Rule, Resident, TelegramLink, SignInCode, AwaitedInput, HandledMessage,
    IncomingText, Question, Report, Emergency, Case, Proposal, Draft, Split, Charge, CaseEvent, ClosingNotice, Notice,
    ReminderDay, OutgoingMessage,
)  # fmt: skip
# Tables that are newer than some backups. They start empty when they are missing there (BR20.1, before BR16.3).
MAY_BE_MISSING = (IncomingText, Question, Notice, ClosingNotice, ReminderDay)


@cache
def entities_of(store: StoreName) -> tuple[type[Record], ...]:
    """The tables of one store, with the mark that says who owns them."""
    return (*(e for e in ENTITIES if e.table.store is store), *((ServiceInfo,) if store is TABLES else ()))


SAFE_KEY = re.compile(r"[A-Za-z0-9:._-]{1,200}")


# --- Keys (functional-spec.md; entities.md) ------------------------------------------------------


def report_key(message_key: str) -> str:
    return f"report-{message_key}"


def emergency_key(message_key: str) -> str:
    return f"emergency-{message_key}"


def code_key(message_key: str) -> str:
    return f"code-{message_key}"


def proposal_key(case_id: int, number: int) -> str:
    return f"p-{case_id}-{number}"


def split_key(case_id: int, sequence: int) -> str:
    return f"s-{case_id}-{sequence}"


def number_of(key: str) -> int:
    """The running number at the end of a proposal or split key."""
    return int(key.rsplit("-", 1)[1])
