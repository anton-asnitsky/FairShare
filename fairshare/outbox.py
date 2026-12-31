"""Outbox: keeps every message until it is delivered (ADR-006, BR11.5)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from enum import StrEnum

from fairshare import texts
from fairshare.clock import Clock
from fairshare.logs import log_failure
from fairshare.model import Audience, DeliveryStatus, MessageKind, OutgoingMessage
from fairshare.record_store import RecordStore
from fairshare.texts import Buttons

AT_ONCE = 1  # n8n repeats a failed step with all its messages, so with more others would arrive twice
NO_RESULT_AFTER = timedelta(minutes=2)
LONGEST_WAIT = 30  # minutes
BLOCKING_TRIES = 3  # after these, 7 minutes in all, a message no longer holds back later ones

# A resident gets nothing else (BR10.2, BR10.7, BR13.15, now BR18.7). The last two are not free: the closing
# message goes out with the press of Close, and a notice only after Send (BR17.11).
RESIDENT_KINDS = {
    MessageKind.ASK_PLACE,
    MessageKind.NOT_REGISTERED,
    MessageKind.CODE_SENT,
    MessageKind.TOO_MANY_CODES,
    MessageKind.WRONG_CODE,
    MessageKind.SIGNED_IN,
    MessageKind.DECISION,
    MessageKind.CHOOSE_KIND,
    MessageKind.ANSWER,
    MessageKind.QUESTION_REFUSED,
    MessageKind.QUESTION_LIMIT,
    MessageKind.CLOSING,
    MessageKind.NOTICE,
}


class NotAllowed(Exception):
    """The message would go to the wrong reader, so it is not prepared."""


class Outcome(StrEnum):
    DELIVERED = "delivered"
    RETRY = "retry"
    UNREACHABLE = "unreachable"


@dataclass(frozen=True)
class About:
    """What a message is about. The cause makes it unique (functional-spec.md, workflow 10)."""

    cause: str
    case_id: int | None = None
    proposal_id: str | None = None


class Outbox:
    def __init__(self, store: RecordStore, clock: Clock, head_chat: str | None) -> None:
        self._store = store
        self._clock = clock
        self._head_chat = head_chat

    def to_resident(self, kind: MessageKind, about: About, chat: str | None, text: str, buttons: Buttons = ()) -> None:
        """Only the question "Question or Fault?" has buttons for a resident (BR12.5)."""
        if buttons and kind is not MessageKind.CHOOSE_KIND:
            raise NotAllowed(f"{kind} cannot have buttons for a resident.")
        self._prepare(kind, Audience.RESIDENT, about, chat, text, buttons)

    def to_committee_head(
        self, kind: MessageKind, about: About, chat: str | None, text: str, buttons: Buttons = ()
    ) -> None:
        self._prepare(kind, Audience.COMMITTEE_HEAD, about, chat, text, buttons)

    def _prepare(
        self, kind: MessageKind, audience: Audience, about: About, chat: str | None, text: str, buttons: Buttons
    ) -> None:
        """Saves the message once. The same cause never makes a second one."""
        if (kind in RESIDENT_KINDS) != (audience is Audience.RESIDENT):
            log_failure("prepare message", f"{kind} is not allowed for this reader", about.case_id)
            raise NotAllowed(f"{kind} cannot be sent to this reader.")
        if not text.startswith(texts.HEADERS[audience] + "\n"):  # BR8.8
            raise NotAllowed(f"{kind} does not name its reader.")
        if chat is None:
            return  # not set yet: finishing open work prepares it later
        if self.is_prepared(kind, about.cause):
            return
        now = self._clock.now()
        self._store.insert_once(
            OutgoingMessage(
                messageId=f"{kind}:{about.cause}",
                kind=kind,
                audience=audience,
                recipientChat=chat,
                caseId=about.case_id,
                proposalId=about.proposal_id,
                text=text,
                buttons=buttons,
                nextAttemptAt=now,
                createdAt=now,
            )
        )

    def is_prepared(self, kind: MessageKind, cause: str) -> bool:
        return self._store.get(OutgoingMessage, messageId=f"{kind}:{cause}") is not None

    def empty(self, kind: MessageKind, cause: str) -> None:
        """Forgets the words of a message that was delivered or has failed (BR12.12)."""
        message = self._store.get(OutgoingMessage, messageId=f"{kind}:{cause}")
        if message and message.text and message.status in (DeliveryStatus.DELIVERED, DeliveryStatus.FAILED):
            self._store.update(replace(message, text=""))

    def collect(self) -> Sequence[OutgoingMessage]:
        """The next message to send, the oldest one whose chat is free (E5). Notices come after all others,
        because they are many at once and nobody waits for them (BR17.18).

        While a message is on its way, later ones for the same chat wait. They also wait for the
        next try of an older one, but only a few times, so one bad message cannot block a chat for
        good. A notice that waits for its next try holds back nothing. The flow asks again after
        every round, so they follow in their order.
        """
        with self._store.one_change():
            now = self._clock.now()
            waiting = [
                message
                for message in map(self._to_present_chat, self._store.find(OutgoingMessage))
                if message is not None and message.status in (DeliveryStatus.WAITING, DeliveryStatus.HANDED_OVER)
            ]
            waiting.sort(key=lambda message: message.kind == MessageKind.NOTICE)  # keeps the order otherwise
            busy = {
                m.recipientChat for m in waiting if m.status == DeliveryStatus.HANDED_OVER and m.nextAttemptAt > now
            }
            taken: list[OutgoingMessage] = []
            for message in waiting:
                if len(taken) == AT_ONCE:
                    break
                if message.recipientChat in busy:
                    continue
                if message.nextAttemptAt > now:  # it failed, and waits for its next try
                    if message.attempts <= BLOCKING_TRIES and message.kind != MessageKind.NOTICE:
                        busy.add(message.recipientChat)
                    continue
                busy.add(message.recipientChat)
                handed_over = replace(
                    message,
                    status=DeliveryStatus.HANDED_OVER,
                    attempts=message.attempts + 1,
                    nextAttemptAt=now + NO_RESULT_AFTER,
                )
                taken.append(self._store.update(handed_over))
            return taken

    def _to_present_chat(self, message: OutgoingMessage) -> OutgoingMessage | None:
        """The number of the committee head may have been corrected since. None if there is no number now."""
        if message.audience != Audience.COMMITTEE_HEAD:
            return message
        return replace(message, recipientChat=self._head_chat) if self._head_chat else None

    def report_delivery(self, message_id: str, outcome: Outcome) -> None:
        """What happened to one message (E6)."""
        with self._store.one_change():
            message = self._store.get(OutgoingMessage, messageId=message_id)
            if message is None:
                log_failure("report delivery", "unknown message")
                return
            if message.status in (DeliveryStatus.DELIVERED, DeliveryStatus.FAILED):
                return
            now = self._clock.now()
            if outcome is Outcome.DELIVERED:
                changed = replace(message, status=DeliveryStatus.DELIVERED, deliveredAt=now)
            elif outcome is Outcome.UNREACHABLE and message.audience == Audience.RESIDENT:
                changed = replace(message, status=DeliveryStatus.FAILED)
                log_failure("deliver message", "the chat cannot be reached", message.caseId)
            else:  # also a committee head who did not press Start yet: without them no case goes on
                minutes = min(LONGEST_WAIT, 2 ** min(max(message.attempts, 1) - 1, 10))
                again = now + timedelta(minutes=minutes)
                changed = replace(message, status=DeliveryStatus.WAITING, nextAttemptAt=again)
                log_failure("deliver message", "will be tried again", message.caseId)
            self._store.update(changed)

    def report_failures(self, head_chat: str | None) -> None:
        """Tells the committee head once about each case message that a resident cannot get. The failed copies
        of a notice are counted in its summary instead (BR17.13)."""
        with self._store.one_change():
            for message in self._store.find(OutgoingMessage, status=DeliveryStatus.FAILED):
                if message.kind == MessageKind.NOTICE:
                    continue
                if message.audience == Audience.RESIDENT and message.caseId is not None:
                    about = About(message.messageId, message.caseId, message.proposalId)
                    text = texts.delivery_problem(message.caseId)
                    self.to_committee_head(MessageKind.DELIVERY_PROBLEM, about, head_chat, text)
