"""ConversationRouter: decides what a message means, once, and has it done (workflows 3, 5 and 7).

The meaning is saved with the message key before anything else changes (BR11.2). A repeat, and the
work after a crash, do the same again; every step looks first whether its result is already there.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from fairshare import texts
from fairshare.case_manager import CaseFile, CaseManager, NextStep, Parts, next_step
from fairshare.cost_splitter import parse_price
from fairshare.logs import log_failure
from fairshare.model import (
    AnswerMeaning,
    AwaitedInput,
    AwaitedKind,
    ButtonAction,
    Case,
    CaseEvent,
    CaseState,
    EventAction,
    HandledMessage,
    HandledResult,
    HandledStatus,
    Meaning,
    MessageKind,
    OutgoingMessage,
    ProposalStatus,
    Report,
    SplitStatus,
    number_of,
    report_key,
    split_key,
)
from fairshare.outbox import About

WAITING_TIME = timedelta(minutes=30)
BUTTON = re.compile(r"([a-z]{1,20}):([1-9]\d{0,8})(?::([1-9]\d{0,8}))?", re.ASCII)
FROM_REPORTS = (Meaning.REPORT, Meaning.PLACE_ANSWER)


class Result(StrEnum):
    DONE = "done"
    MORE_WORK = "more_work"
    IGNORED = "ignored"
    REFUSED = "refused"
    NOT_SAVED = "not_saved"


@dataclass(frozen=True)
class Message:
    key: str
    account: str
    received_at: datetime
    text: str | None = None
    button: str | None = None


@dataclass(frozen=True)
class Press:
    action: ButtonAction
    case_id: int
    number: int | None


START = "/start"  # sent by Telegram's Start button; says nothing about a fault


class ConversationRouter:
    def __init__(self, parts: Parts, cases: CaseManager) -> None:
        self._parts = parts
        self._store = parts.store
        self._cases = cases

    # --- E1, E2, E3 ------------------------------------------------------------------------------

    def submit(self, message: Message) -> Result:
        """E1. Never waits for the AI model."""
        press = _read_button(message.button) if message.button is not None else None
        if message.button is not None and press is None:
            log_failure("button", "unknown button value")
            return Result.REFUSED
        text = (message.text or "").strip()
        if press is None and (not text or (text == START and self.sender(message.account)[0])):
            return Result.IGNORED
        with self._store.one_change():
            handled = self._store.get(HandledMessage, messageKey=message.key)
            if handled is None:
                return self._first_time(message, press)
            if handled.status == HandledStatus.FINISHED:
                return Result.NOT_SAVED if handled.result == HandledResult.NOT_SAVED else Result(handled.result or "")
            return self._work(handled, message, again=True)

    def carry_on(self, message_key: str) -> bool:
        """E2. True if nothing is left to do, False if the timer has to finish it."""
        handled = self._store.get(HandledMessage, messageKey=message_key)
        if handled is None or handled.status == HandledStatus.FINISHED or handled.reportId is None:
            return True
        return self.advance(handled.reportId)

    def sender(self, account: str) -> tuple[bool, int | None]:
        """E3. Whether the account is signed in, and its apartment."""
        resident_id = self._parts.identity.resident_of(account)
        apartment = self._parts.identity.apartment_of(resident_id) if resident_id else None
        return apartment is not None, apartment

    # --- What a message means (BR8.10) -----------------------------------------------------------

    def _first_time(self, message: Message, press: Press | None) -> Result:
        is_head = self._parts.identity.is_committee_head(message.account)
        if press and not is_head:  # BR8.5: refused in one step, so nothing can be completed later
            log_failure("button", f"{press.action} refused: not the committee head", press.case_id)
            self._store.insert_once(self._finished(_button_message(message, press), HandledResult.REFUSED))
            return Result.REFUSED
        if is_head:
            self.finish_presses()
        handled = _button_message(message, press) if press else self._meaning_of_text(message, is_head)
        self._store.insert_once(handled)
        return self._work(handled, message, again=False)

    def _meaning_of_text(self, message: Message, is_head: bool) -> HandledMessage:
        def means(meaning: Meaning, report_id: str | None = None, case_id: int | None = None) -> HandledMessage:
            return HandledMessage(
                messageKey=message.key,
                meaning=meaning,
                reportId=report_id,
                caseId=case_id,
                receivedAt=message.received_at,
            )

        price = self._awaited(message.account, AwaitedKind.PRICE) if is_head else None
        if price and message.received_at <= price.expiresAt and not self._has_open_split(price.caseId or 0):
            return means(Meaning.PRICE, case_id=price.caseId)
        if self._parts.identity.resident_of(message.account) is None:
            return means(Meaning.NOT_LINKED)
        place = self._awaited(message.account, AwaitedKind.PLACE)
        if place and message.received_at <= place.expiresAt and self.waits_for_place(place.reportId or ""):
            return means(Meaning.PLACE_ANSWER, report_id=place.reportId)
        return means(Meaning.REPORT, report_id=report_key(message.key))

    def _has_open_split(self, case_id: int) -> bool:
        """The price was already accepted, and only the end of the waiting was not saved."""
        file = self._cases.file(case_id)
        return file is not None and file.open_split is not None

    def waits_for_place(self, report_id: str) -> bool:
        report = self._store.get(Report, reportId=report_id)
        if report is None or next_step(report) is not NextStep.WAIT_FOR_PLACE:
            return False
        return not self._store.find(Case, originKey=report_id)

    # --- Doing it --------------------------------------------------------------------------------

    def _work(self, handled: HandledMessage, message: Message, again: bool) -> Result:
        text = message.text or ""
        match handled.meaning:
            case Meaning.REPORT:
                resident_id = self._parts.identity.resident_of(message.account)
                if resident_id is None:  # unlinked since the first try
                    return self._finish(handled, HandledResult.NOT_SAVED)
                self._cases.reports.save_report(handled.messageKey, resident_id, text, handled.receivedAt)
                return Result.MORE_WORK
            case Meaning.PLACE_ANSWER:
                report_id = handled.reportId or ""
                if not self._cases.reports.save_answer(report_id, handled.messageKey, text, handled.receivedAt):
                    return self._finish(handled, HandledResult.NOT_SAVED)
                self.end_waiting(AwaitedKind.PLACE, report_id=report_id)
                return Result.MORE_WORK
            case Meaning.PRICE:
                return self._finish(handled, self._price(handled, message))
            case Meaning.BUTTON:
                return self._finish(handled, self._press(handled, again))
            case _:  # not linked: one fixed text and nothing else (BR3.1)
                about = About(handled.messageKey)
                self._parts.outbox.to_resident(
                    MessageKind.NOT_REGISTERED, about, message.account, texts.not_registered()
                )
                return self._finish(handled, HandledResult.REFUSED)

    def _finish(self, handled: HandledMessage, result: HandledResult) -> Result:
        self._store.update(self._finished(handled, result))
        return Result.NOT_SAVED if result is HandledResult.NOT_SAVED else Result(result)

    def _finished(self, handled: HandledMessage, result: HandledResult) -> HandledMessage:
        now = self._parts.clock.now()
        return replace(handled, status=HandledStatus.FINISHED, result=result, handledAt=now)

    # --- Price -----------------------------------------------------------------------------------

    def _price(self, handled: HandledMessage, message: Message) -> HandledResult:
        """A typed price (workflow 7, steps 3 to 6)."""
        case_id, key = handled.caseId or 0, handled.messageKey
        if not self._parts.identity.is_committee_head(message.account):
            log_failure("price", "refused: not the committee head", case_id)
            return HandledResult.REFUSED
        file = self._cases.finish(case_id)
        if file is None or not any(split.priceKey == key for split in file.splits):
            if file is None or not self._cases.prices.accepts_price(file):
                self.end_waiting(AwaitedKind.PRICE, case_id=case_id)
                return self._refuse_button(handled, file)
            price = parse_price(message.text or "")
            if price is None:
                about = About(key, case_id, file.case.currentProposalId)
                self._to_head(MessageKind.PRICE_REFUSED, about, texts.price_refused(case_id))
                return HandledResult.REFUSED
            self._cases.prices.save_split(file, price, key)
        self.end_waiting(AwaitedKind.PRICE, case_id=case_id)
        return HandledResult.DONE

    def _ask_price(self, file: CaseFile, key: str) -> None:
        """Waits for the price of this case only (BR8.9), then asks for it."""
        chat = self._parts.identity.committee_head_chat or ""
        self._wait_for(chat, AwaitedKind.PRICE, case_id=file.case_id)
        proposal_id = file.case.currentProposalId or ""
        text, buttons = texts.ask_price(file.case_id, number_of(proposal_id))
        self._to_head(MessageKind.ASK_PRICE, About(key, file.case_id, proposal_id), text, buttons)

    # --- Buttons ---------------------------------------------------------------------------------

    def _press(self, handled: HandledMessage, again: bool) -> HandledResult:
        """Only for presses of the committee head; others never get this far."""
        key, number = handled.messageKey, handled.targetNumber or 0
        if self._parts.outbox.is_prepared(MessageKind.BUTTON_REFUSED, key):
            return HandledResult.REFUSED
        if self._parts.outbox.is_prepared(MessageKind.ASK_PRICE, key):  # the last step of asking for a price
            return HandledResult.DONE
        file = self._cases.finish(handled.caseId or 0)
        if file is None or not self._act(file, ButtonAction(handled.action or ""), number, key, again):
            return self._refuse_button(handled, file)
        return HandledResult.DONE

    def _act(self, file: CaseFile, action: ButtonAction, number: int, key: str, again: bool) -> bool:
        decisions, prices = self._cases.decisions, self._cases.prices
        match action:
            case ButtonAction.APPROVE:
                return decisions.approve(file, number, again)
            case ButtonAction.REJECT:
                done = decisions.reject(file, number, again)
                if done:
                    self.end_waiting(AwaitedKind.PRICE, case_id=file.case_id)
                return done
            case ButtonAction.CONFIRM:
                return decisions.confirm(file, number, again)
            case ButtonAction.CLOSE:
                return decisions.close(file, again)
            case ButtonAction.PRICE | ButtonAction.CHANGE:
                if action is ButtonAction.PRICE:
                    done = prices.withdraw_for_new_price(file, number)
                else:
                    done = prices.replace_split(file, number, again)
                if done:
                    self._ask_price(file, key)
                return done
            case ButtonAction.CANCEL_PRICE:
                done = prices.cancel_question(file, number, key)
                if done:
                    self.end_waiting(AwaitedKind.PRICE, case_id=file.case_id)
                return done
            case ButtonAction.CANCEL_SPLIT:
                return prices.cancel_split(file, number, key, again)

    def _refuse_button(self, handled: HandledMessage, file: CaseFile | None) -> HandledResult:
        case_id = handled.caseId or 0
        about = About(handled.messageKey, case_id)
        text = texts.button_refused(case_id, file and file.case, file and file.open_split)
        self._to_head(MessageKind.BUTTON_REFUSED, about, text)
        return HandledResult.REFUSED

    def _to_head(self, kind: MessageKind, about: About, text: str, buttons: texts.Buttons = ()) -> None:
        chat = self._parts.identity.committee_head_chat
        self._parts.outbox.to_committee_head(kind, about, chat, text, buttons)

    def finish_presses(self) -> int:
        """Ends every press that was started and not finished. Gives how many are left."""
        left = 0
        for handled in self._store.find(HandledMessage, status=HandledStatus.OPEN):
            if handled.meaning == Meaning.BUTTON:
                left += not attempt("finish press", handled.caseId, lambda key=handled.messageKey: self._end_press(key))
        return left

    def _end_press(self, key: str) -> None:
        """Completes a press whose own change is saved. Any other one is over: the flow has told the
        committee head that it was not done, so it must never take effect later (workflow 9)."""
        with self._store.one_change():
            handled = self._store.get(HandledMessage, messageKey=key)
            if handled is None or handled.status != HandledStatus.OPEN:
                return  # finished meanwhile
            prepared = self._parts.outbox.is_prepared
            has_answer = prepared(MessageKind.BUTTON_REFUSED, key) or prepared(MessageKind.ASK_PRICE, key)
            file = self._cases.finish(handled.caseId or 0)
            if has_answer or (file and self._has_counted(file, handled)):
                self._finish(handled, self._press(handled, again=True))
            else:
                self._finish(handled, HandledResult.NOT_SAVED)

    def _has_counted(self, file: CaseFile, handled: HandledMessage) -> bool:
        """Whether the first change that this press makes is saved."""
        number = handled.targetNumber or 0
        split, waits = file.split(number), file.case.state == CaseState.WAITING_FOR_PRICE
        match ButtonAction(handled.action or ""):
            case ButtonAction.APPROVE:
                return file.is_current(number) and file.proposal.status == ProposalStatus.APPROVED
            case ButtonAction.REJECT:
                return file.case.state == CaseState.REJECTED
            case ButtonAction.CLOSE:
                return file.case.state == CaseState.CLOSED
            case ButtonAction.CONFIRM:
                return split is not None and split.status in (SplitStatus.CONFIRMING, SplitStatus.CONFIRMED)
            case ButtonAction.CANCEL_PRICE:
                return bool(self._cancelled(proposalId=file.case.currentProposalId, key=handled.messageKey))
            case ButtonAction.CANCEL_SPLIT:  # cancelled, and no earlier press has done that
                others = self._cancelled(splitId=split_key(file.case_id, number))
                mine = self._cancelled(splitId=split_key(file.case_id, number), key=handled.messageKey)
                return bool(mine) or (waits and split and split.status == SplitStatus.CANCELLED and not others)
            case ButtonAction.PRICE | ButtonAction.CHANGE:
                return waits and (self._waits_since(handled) or self._is_unanswered(file))
        return False

    def _cancelled(self, key: str | None = None, **about: str | None) -> list[CaseEvent]:
        """The lines "price cancelled" about a proposal or split; with a key, only the one of that press."""
        found = self._store.find(CaseEvent, action=EventAction.PRICE_CANCELLED, **about)
        return [event for event in found if key is None or event.eventId.endswith(f":{key}")]

    def _waits_since(self, handled: HandledMessage) -> bool:
        """The waiting for a price was saved after this press arrived, so an earlier press did not start it."""
        awaited = self._store.find(AwaitedInput, kind=AwaitedKind.PRICE, caseId=handled.caseId)
        return any(waiting.askedAt >= handled.receivedAt for waiting in awaited)

    def _is_unanswered(self, file: CaseFile) -> bool:
        """The newest shares were replaced, and nobody was asked for the new price yet."""
        newest = max(file.splits, key=lambda split: split.sequence, default=None)
        if newest is None or newest.status != SplitStatus.REPLACED:
            return False
        sent = [(m.kind, m.messageId) for m in self._store.find(OutgoingMessage, caseId=file.case_id)]
        shown = (MessageKind.SHOW_SHARES, f"{MessageKind.SHOW_SHARES}:{newest.splitId}")
        later = sent[sent.index(shown) + 1 :] if shown in sent else []
        return all(kind != MessageKind.ASK_PRICE for kind, _ in later)

    # --- Reports ---------------------------------------------------------------------------------

    def advance(self, report_id: str) -> bool:
        """Takes a report as far as it can go. False if it is being worked on right now."""
        while True:
            with self._store.one_change():
                if self._cases.reports.is_busy(report_id):
                    return False
                report = self._store.get(Report, reportId=report_id)
                if report is None:
                    return True
                step = next_step(report)
                if step is NextStep.WAIT_FOR_PLACE:
                    self.ask_place(report)
                    return True
                if step is NextStep.OPEN_CASE:
                    self._cases.recovery.open_case(report)
                if step in (NextStep.OPEN_CASE, NextStep.NOTHING):
                    self.end_waiting(AwaitedKind.PLACE, report_id=report_id)
                    break
            if not self._cases.reports.read(report_id):
                return False
        if report.answerMeaning == AnswerMeaning.NEW_REPORT and not self.advance(
            report_key(report.answerMessageKey or "")
        ):
            return False
        self._finish_report(report)
        return True

    def ask_place(self, report: Report) -> None:
        """Asks once (BR4.3). An earlier question of the same resident ends without an answer."""
        account = self._parts.identity.account_of(report.residentId)
        if account is None:
            log_failure("ask for the place", "the resident has no linked account")
            self.close_question(report)
            return
        awaited = self._awaited(account, AwaitedKind.PLACE)
        if awaited is None or awaited.reportId != report.reportId:
            earlier = self._store.get(Report, reportId=awaited.reportId) if awaited else None
            if earlier and next_step(earlier) is NextStep.WAIT_FOR_PLACE:
                self._cases.recovery.open_case(earlier)
                self._finish_report(earlier)
            self._wait_for(account, AwaitedKind.PLACE, report_id=report.reportId)
        self._parts.outbox.to_resident(MessageKind.ASK_PLACE, About(report.reportId), account, texts.ask_place())
        self._finish_report(report)

    def close_question(self, report: Report) -> None:
        """No answer came: the report goes to the committee head as it is (BR4.4)."""
        self._cases.recovery.open_case(report)
        self.end_waiting(AwaitedKind.PLACE, report_id=report.reportId)
        self._finish_report(report)

    def _finish_report(self, report: Report) -> None:
        for key in (report.messageKey, report.answerMessageKey):
            handled = self._store.get(HandledMessage, messageKey=key) if key else None
            if handled and handled.status == HandledStatus.OPEN and handled.meaning in FROM_REPORTS:
                self._finish(handled, HandledResult.DONE)

    def finish_left_over(self, handled: HandledMessage) -> None:
        """A text that nobody sent again. Its content is not stored with the key, so what was not
        saved is lost to the service; the flow has already sent it to the committee head (BR11.6)."""
        prepared, key = self._parts.outbox.is_prepared, handled.messageKey
        result = HandledResult.NOT_SAVED
        if handled.meaning in FROM_REPORTS:
            report = self._store.get(Report, reportId=handled.reportId)
            if report and key in (report.messageKey, report.answerMessageKey):
                if next_step(report) in (NextStep.READ, NextStep.JUDGE):
                    return  # still being read
                result = HandledResult.DONE
        elif handled.meaning == Meaning.PRICE:
            file = self._cases.finish(handled.caseId or 0)
            if file and any(split.priceKey == key for split in file.splits):
                result = HandledResult.DONE
            elif prepared(MessageKind.PRICE_REFUSED, key) or prepared(MessageKind.BUTTON_REFUSED, key):
                result = HandledResult.REFUSED
        elif prepared(MessageKind.NOT_REGISTERED, key):
            result = HandledResult.REFUSED
        self._finish(handled, result)

    # --- Waiting for a text ----------------------------------------------------------------------

    def _awaited(self, account: str, kind: AwaitedKind) -> AwaitedInput | None:
        return self._store.get(AwaitedInput, telegramAccount=account, kind=kind)

    def _wait_for(
        self, account: str, kind: AwaitedKind, case_id: int | None = None, report_id: str | None = None
    ) -> None:
        now = self._parts.clock.now()
        awaited = AwaitedInput(
            telegramAccount=account,
            kind=kind,
            caseId=case_id,
            reportId=report_id,
            askedAt=now,
            expiresAt=now + WAITING_TIME,
        )
        if self._awaited(account, kind):
            self._store.update(awaited)
        else:
            self._store.insert_once(awaited)

    def end_waiting(self, kind: AwaitedKind, case_id: int | None = None, report_id: str | None = None) -> None:
        for awaited in self._store.find(AwaitedInput, kind=kind):
            if (awaited.caseId, awaited.reportId) == (case_id, report_id):
                self._store.remove(awaited)


def attempt(step: str, case_id: int | None, work: Callable[[], object]) -> bool:
    """One broken record must not stop the others. It is logged and tried again later (BR11.4)."""
    try:
        work()
    except Exception as error:  # noqa: BLE001
        log_failure(step, error, case_id)
        return False
    return True


def _read_button(value: str) -> Press | None:
    match = BUTTON.fullmatch(value)
    if not match or match[1] not in list(ButtonAction):
        return None
    action = ButtonAction(match[1])
    if (match[3] is None) != (action is ButtonAction.CLOSE):
        return None
    return Press(action, int(match[2]), int(match[3]) if match[3] else None)


def _button_message(message: Message, press: Press) -> HandledMessage:
    return HandledMessage(
        messageKey=message.key,
        meaning=Meaning.BUTTON,
        caseId=press.case_id,
        action=press.action,
        targetNumber=press.number,
        receivedAt=message.received_at,
    )
