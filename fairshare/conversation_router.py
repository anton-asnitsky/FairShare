"""ConversationRouter: decides what a message means, once, and has it done (workflows 3, 7, 12 to 14, 16, 17,
19 to 21 and 29 to 31).

The meaning is saved with the message key before anything else changes (BR11.2). A repeat, and the
work after a crash, do the same again; every step looks first whether its result is already there.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from time import monotonic

from fairshare import texts
from fairshare.case_manager import STEPS, Answer, CaseFile, CaseManager, NextStep, Parts, next_step
from fairshare.cost_splitter import parse_price
from fairshare.identity import SignIn, read_address, read_code
from fairshare.incoming_texts import IncomingTexts
from fairshare.logs import log_failure
from fairshare.model import (
    ABOUT_A_NOTICE,
    CHOICES_OF_A_TEXT,
    MAX_ATTEMPTS,
    MAX_REASON,
    AnswerMeaning,
    AwaitedInput,
    AwaitedKind,
    ButtonAction,
    CaseEvent,
    CaseState,
    DraftKind,
    EventAction,
    Fault,
    HandledMessage,
    HandledResult,
    HandledStatus,
    IncomingText,
    Meaning,
    MessageKind,
    OutgoingMessage,
    Payer,
    Place,
    ProposalStatus,
    Report,
    SplitStatus,
    TextRoute,
    TextStatus,
    number_of,
    report_key,
    split_key,
)
from fairshare.notices import Notices
from fairshare.outbox import About
from fairshare.question_desk import QuestionDesk

BUTTON = re.compile(r"([a-z]{1,20}):([1-9]\d{0,8})(?::([1-9]\d{0,8}))?(?::([A-Za-z0-9]{1,30}))?", re.ASCII)
# "Open a case" names an emergency by the key of its message, not a case.
OPEN_BUTTON = re.compile(rf"{ButtonAction.OPEN}:(tg-[0-9]{{1,20}})")
# The two buttons of a resident name a text by the key of its message (BR12.6).
CHOICE_BUTTON = re.compile(rf"({'|'.join(CHOICES_OF_A_TEXT)}):(tg-[0-9]{{1,15}})")
# The fourth part of a button value: what was chosen from a list (BR8.14).
CHOICES = {
    ButtonAction.SET_PLACE: {texts.KEEP, *Place} - {Place.UNKNOWN},
    ButtonAction.SET_FAULT: {texts.KEEP, *Fault} - {Fault.UNKNOWN},
    ButtonAction.SET_PAYER: {*Payer} - {Payer.UNCLEAR},
    ButtonAction.SET_APARTMENT: {str(number) for number in range(1, 11)},
}
FROM_REPORTS = (Meaning.REPORT, Meaning.PLACE_ANSWER)  # only in backups of the first release
AWAITED_TEXTS = {
    AwaitedKind.PRICE: Meaning.PRICE,
    AwaitedKind.REASON: Meaning.REASON,
    AwaitedKind.SHARES: Meaning.SHARES,
    AwaitedKind.NOTICE_TEXT: Meaning.NOTICE_TEXT,
}

# A question is the last step of the press that leads to it, so with the question the press is done.
QUESTIONS = (MessageKind.ASK_PRICE, MessageKind.CORRECT_STEP, MessageKind.ASK_REASON, MessageKind.ASK_SHARES)
# These two are said first; the change ends right after them.
ENDINGS = (MessageKind.NOTHING_CHANGED, MessageKind.DRAFT_CANCELLED)
# Answers to an account that is not signed in and does not get any further.
REFUSALS = (MessageKind.NOT_REGISTERED, MessageKind.TOO_MANY_CODES, MessageKind.WRONG_CODE)
# Refused while a reason or shares are awaited for the case (BR8.22).
NOT_DURING_A_CHANGE = (
    ButtonAction.APPROVE,
    ButtonAction.PRICE,
    ButtonAction.CANCEL_PRICE,  # an old one would end the change without saying so
    ButtonAction.CHANGE,
    ButtonAction.CONFIRM,
)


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
    alert_text: str = ""  # only with "Open a case": the alert as Telegram returned it


@dataclass(frozen=True)
class Press:
    action: ButtonAction
    case_id: int | None
    number: int | None = None
    choice: str | None = None
    emergency: str = ""  # only for "Open a case": the key of the emergency message
    text: str = ""  # only for Question and Fault: the key of the text
    version: int | None = None  # only for the buttons of a notice, whose number is then in `number`


GO_ON_TIME = 25.0  # seconds in which E2 may begin another text; one text takes up to 30, and the flow waits 60
START = "/start"  # sent by Telegram's Start button; says nothing about a fault


class ConversationRouter:
    def __init__(
        self,
        parts: Parts,
        cases: CaseManager,
        sign_in: SignIn,
        texts_: IncomingTexts,
        questions: QuestionDesk,
        notices: Notices,
        seconds: Callable[[], float] = monotonic,
    ) -> None:
        self._seconds = seconds
        self._parts = parts
        self._sign_in = sign_in
        self._store = parts.store
        self._waiting = parts.waiting
        self._cases = cases
        self._texts = texts_
        self._questions = questions
        self._notices = notices

    # --- E1, E2, E3, E8 --------------------------------------------------------------------------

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
        if handled is None or handled.status == HandledStatus.FINISHED:
            return True
        if handled.meaning == Meaning.TEXT:
            return self._advance_with_next(message_key)
        if handled.meaning == Meaning.CHOICE:
            return self.advance_text(f"tg-{handled.targetNumber}")
        if handled.meaning == Meaning.NOTICE_BUTTON:
            return self.advance_notice(message_key)
        if handled.reportId is not None:
            return self.advance(handled.reportId)
        if handled.meaning not in (Meaning.BUTTON, Meaning.REASON):
            return True
        return self._cases.progress.advance(handled.caseId or 0)

    def sender(self, account: str) -> tuple[bool, int | None]:
        """E3. Whether the account is signed in, and its apartment."""
        resident_id = self._parts.identity.resident_of(account)
        apartment = self._parts.identity.apartment_of(resident_id) if resident_id else None
        return apartment is not None, apartment

    def save_emergency(self, message: Message, alerted_at: datetime | None) -> None:
        """E8. The apartment comes from the account, never from the call (BR5.6). If the committee head was
        writing a notice, the text is one as well (BR17.16). The emergency is saved first; whatever is missing
        after a stop is added when the flow sends the same message again."""
        with self._store.one_change():
            is_notice = self._is_notice_text(message)
            if is_notice:
                self.finish_presses()  # a "Write my own" that did not count waits for nothing
                is_notice = self._is_notice_text(message)
            _, apartment = self.sender(message.account)
            self._cases.emergencies.save(message.key, message.text or "", apartment, message.received_at, alerted_at)
            if is_notice:
                awaited = self._waiting.awaited(message.account, AwaitedKind.NOTICE_TEXT)
                self._notices.own_text(message.key, awaited and awaited.caseId, message.text or "", has_emergency=True)

    def _is_notice_text(self, message: Message) -> bool:
        """Also when this very text was saved before, and its answer was lost."""
        if not self._parts.identity.is_committee_head(message.account):
            return False
        awaited = self._waiting.awaited(message.account, AwaitedKind.NOTICE_TEXT)
        is_awaited = awaited is not None and message.received_at <= awaited.expiresAt
        return is_awaited or self._notices.is_known_text(message.key)

    # --- What a message means (BR8.10, BR8.20, now BR12.1) ---------------------------------------

    def _first_time(self, message: Message, press: Press | None) -> Result:
        if press and press.text:  # for every resident, so before the check of the committee head
            return self._first_choice(message, press)
        is_head = self._parts.identity.is_committee_head(message.account)
        if press and not is_head:  # BR8.5, BR8.24: refused in one step, so nothing can be completed later
            log_failure("button", f"{press.action} refused: not the committee head", press.case_id)
            self._store.insert_once(self._finished(_button_message(message, press), HandledResult.REFUSED))
            return Result.REFUSED
        if is_head:
            self.finish_presses()
        opened = self._cases.emergencies.case_of(press.emergency) if press and press.emergency else None
        if press and opened:
            return self._name_case(message, press, opened)
        handled = _button_message(message, press) if press else self._meaning_of_text(message, is_head)
        self._store.insert_once(handled)
        return self._work(handled, message, again=False)

    def _meaning_of_text(self, message: Message, is_head: bool) -> HandledMessage:
        def means(meaning: Meaning, case_id: int | None = None) -> HandledMessage:
            return HandledMessage(
                messageKey=message.key, meaning=meaning, caseId=case_id, receivedAt=message.received_at
            )

        text, signed_in = message.text or "", self._parts.identity.resident_of(message.account) is not None
        address, code = read_address(text), read_code(text)
        if not signed_in and code and self._sign_in.is_right(message.account, code, message.received_at):
            return means(Meaning.SIGN_IN_CODE)  # also while a price is awaited
        awaited = self._awaited_from_head(message) if is_head else None
        if awaited:
            return means(AWAITED_TEXTS[AwaitedKind(awaited.kind)], case_id=awaited.caseId)
        if not signed_in:  # BR3.4
            return means(Meaning.SIGN_IN_EMAIL if address else Meaning.SIGN_IN_CODE if code else Meaning.NOT_LINKED)
        if address or code:  # BR3.9: never a report, so it is not stored and no AI model sees it
            return means(Meaning.ALREADY_SIGNED_IN)
        return means(Meaning.TEXT)  # a fault or a question: the reading decides (BR12.3)

    def _awaited_from_head(self, message: Message) -> AwaitedInput | None:
        """The price, reason, shares or notice that this text answers. Usually one is awaited at a time (BR8.21)."""
        for kind in AWAITED_TEXTS:
            awaited = self._waiting.awaited(message.account, kind)
            if awaited is None or message.received_at > awaited.expiresAt:
                continue
            if kind == AwaitedKind.NOTICE_TEXT:  # no change of the case touches it (BR17.9)
                return awaited
            file = self._cases.file(awaited.caseId or 0)
            if file and file.is_being_changed:
                # The change already counts, so a text cannot touch it any more (R-11).
                self._store.remove(awaited)
            elif kind != AwaitedKind.PRICE or file is None or file.open_split is None:
                return awaited
            # Otherwise the price was already accepted, and only the end of the waiting was not saved.
        return None

    def _first_choice(self, message: Message, press: Press) -> Result:
        """Question or Fault. A wrong or late press is refused in one step and without a message (BR12.6)."""
        handled = _button_message(message, press)
        if not self._texts.can_choose(press.text, message.account, message.received_at):
            self._store.insert_once(self._finished(handled, HandledResult.REFUSED))
            return Result.REFUSED
        self._store.insert_once(handled)
        return self._work(handled, message, again=False)

    # --- Doing it --------------------------------------------------------------------------------

    def _work(self, handled: HandledMessage, message: Message, again: bool) -> Result:
        text = message.text or ""
        match handled.meaning:
            case Meaning.TEXT:
                key, resident_id = handled.messageKey, self._parts.identity.resident_of(message.account)
                if resident_id is None and self._texts.get(key) is None:  # unlinked since the first try
                    return self._finish(handled, HandledResult.NOT_SAVED)
                self._texts.save(key, resident_id or "", message.account, text, handled.receivedAt)
                return Result.MORE_WORK
            case Meaning.CHOICE:  # only an account that may press gets this far
                return self._finish_or_go_on(handled, self._choose(handled))
            case Meaning.REPORT | Meaning.PLACE_ANSWER:  # begun by the first release
                known = self._store.get(Report, reportId=handled.reportId)
                return Result.MORE_WORK if known else self._finish(handled, HandledResult.NOT_SAVED)
            case Meaning.PRICE:
                return self._finish(handled, self._price(handled, message))
            case Meaning.SHARES:
                return self._finish(handled, self._shares(handled, message))
            case Meaning.REASON:
                return self._finish_or_go_on(handled, self._reason(handled, message))
            case Meaning.BUTTON:
                press = _read_button(message.button or "")
                return self._finish_or_go_on(handled, self._press(handled, press and press.choice, again))
            case Meaning.NOTICE_BUTTON:
                press = _read_button(message.button or "")
                return self._finish_or_go_on(handled, self._notices.press(handled, press and press.version))
            case Meaning.NOTICE_TEXT:
                return self._finish(handled, self._notice_text(handled, message))
            case Meaning.OPEN_EMERGENCY:
                return self._finish(handled, self._open_emergency(handled, message))
            case Meaning.SIGN_IN_EMAIL:
                return self._email_address(handled, message)
            case Meaning.SIGN_IN_CODE:
                return self._finish(handled, self._code(handled, message))
            case Meaning.ALREADY_SIGNED_IN:
                self._to_account(handled, message.account, MessageKind.SIGNED_IN, texts.signed_in())
                return self._finish(handled, HandledResult.DONE)
            case _:  # not linked: one fixed text and nothing else (BR3.4)
                self._to_account(handled, message.account, MessageKind.NOT_REGISTERED, texts.not_registered())
                return self._finish(handled, HandledResult.REFUSED)

    def _to_account(self, handled: HandledMessage, account: str, kind: MessageKind, text: str) -> None:
        self._parts.outbox.to_resident(kind, About(handled.messageKey), account, text)

    def _finish(self, handled: HandledMessage, result: HandledResult) -> Result:
        self._store.update(self._finished(handled, result))
        return Result.NOT_SAVED if result is HandledResult.NOT_SAVED else Result(result)

    def _finish_or_go_on(self, handled: HandledMessage, result: HandledResult | None) -> Result:
        """None: a correction counts now, and E2 or the timer applies it. The key stays open until then."""
        return Result.MORE_WORK if result is None else self._finish(handled, result)

    def _finished(self, handled: HandledMessage, result: HandledResult) -> HandledMessage:
        now = self._parts.clock.now()
        return replace(handled, status=HandledStatus.FINISHED, result=result, handledAt=now)

    # --- Question or Fault (workflow 20) ---------------------------------------------------------

    def _choose(self, handled: HandledMessage) -> HandledResult | None:
        """None: the choice counts, and its text goes on with E2."""
        key = f"tg-{handled.targetNumber}"
        counts = self._texts.choose(key, handled.action or "", handled.messageKey, handled.receivedAt)
        return None if counts else HandledResult.REFUSED

    # --- Texts (workflows 19 to 22) --------------------------------------------------------------

    def is_busy(self, key: str) -> bool:
        return self._texts.is_busy(key) or self._questions.is_busy(key)

    def _advance_with_next(self, key: str) -> bool:
        """E2 of a text. Those that have waited for it behind the same place go on right away, one after the
        other (BR12.10). None is begun after 25 seconds, because the flow waits 60."""
        end = self._seconds() + GO_ON_TIME
        if not self.advance_text(key):
            return False
        text = self._texts.get(key)
        after = self._texts.next_after(text) if text else None
        while text and after and self._seconds() < end:
            went_on: list[bool] = []
            attempt("finish text", None, lambda key=after, w=went_on: w.append(self.advance_text(key)))
            following = self._texts.next_after(text)
            if went_on != [True] or following == after:
                break  # the timer goes on with it
            after = following
        return True

    def advance_text(self, key: str, ask: bool = True) -> bool:
        """Takes a text as far as it can go. False if it is being worked on right now, if it waits for
        an earlier text, or if only an AI model can go on and `ask` is False."""
        try:
            went_on = self._advance_text(key, ask)
        except Exception:
            self._texts.note_failure(key)
            raise
        if went_on:
            self._texts.forget_failures(key)
        return went_on

    def _advance_text(self, key: str, ask: bool) -> bool:
        while True:
            with self._store.one_change():
                text = self._texts.get(key)
                if text is None:
                    return True
                if self.is_busy(key):
                    return False
                if text.status == TextStatus.DONE:
                    break
                if text.status == TextStatus.ASKED:
                    self._texts.ask_kind(text)
                    self._finish_key(key)
                    return True
                if text.status == TextStatus.DECIDED and text.route != TextRoute.QUESTION:
                    self._texts.carry_out(text)
                    continue
                if text.status == TextStatus.NEW and self._texts.waits_for_earlier(text):
                    return False
            if text.status == TextStatus.NEW:
                if not ask and text.sortAttempts < MAX_ATTEMPTS:
                    return False
                went_on = self._texts.sort(key)
            else:
                went_on = self._questions.answer(key, ask)
            if not went_on:
                return False
        return self._advance_result(text, ask)

    def _advance_result(self, text: IncomingText, ask: bool) -> bool:
        """The report that a finished text belongs to gets its case; then the keys of its messages are finished."""
        key = text.messageKey
        report_id = text.awaitedReportId if self._texts.has_answered(text) else report_key(key)
        if not self.advance(report_id or "", ask):
            return False
        with self._store.one_change():
            self._finish_key(key)
            self._finish_key(text.pressKey)
        return True

    def _finish_key(self, key: str | None) -> None:
        handled = self._store.get(HandledMessage, messageKey=key) if key else None
        if handled and handled.status == HandledStatus.OPEN:
            self._finish(handled, HandledResult.DONE)

    # --- Signing in (workflow 12) ----------------------------------------------------------------

    def _email_address(self, handled: HandledMessage, message: Message) -> Result:
        """The email goes out after everything is saved, and nobody waits for it (BR3.5)."""
        key, account, letter = handled.messageKey, message.account, None
        if self._parts.identity.resident_of(account):  # signed in since the first try
            self._to_account(handled, account, MessageKind.SIGNED_IN, texts.signed_in())
            return self._finish(handled, HandledResult.DONE)
        if self._sign_in.code_for(key) is None:
            if self._sign_in.has_too_many(account):
                self._to_account(handled, account, MessageKind.TOO_MANY_CODES, texts.too_many_codes())
                return self._finish(handled, HandledResult.REFUSED)
            letter = self._sign_in.issue(key, account, read_address(message.text or "") or "")
        result = self._finish(handled, self._say_code_sent(handled))
        if letter:
            self._sign_in.send(letter)
        return result

    def _say_code_sent(self, handled: HandledMessage) -> HandledResult:
        """What follows once the code is saved. The code record knows the account, so the timer can do it too."""
        code = self._sign_in.code_for(handled.messageKey)
        if code is None:
            return HandledResult.NOT_SAVED
        self._sign_in.cancel_earlier(code)
        self._to_account(handled, code.telegramAccount, MessageKind.CODE_SENT, texts.code_sent())
        return HandledResult.DONE

    def _code(self, handled: HandledMessage, message: Message) -> HandledResult:
        """A wrong code is counted before the answer; every failure gets the same text (BR3.7)."""
        account = message.account
        if self._parts.outbox.is_prepared(MessageKind.WRONG_CODE, handled.messageKey):
            return HandledResult.REFUSED
        is_right = self._sign_in.is_right(account, read_code(message.text or "") or "", handled.receivedAt)
        if self._parts.identity.resident_of(account) is None:
            if not is_right:
                self._sign_in.count_wrong(account)
                self._to_account(handled, account, MessageKind.WRONG_CODE, texts.wrong_code())
                return HandledResult.REFUSED
            self._sign_in.link(account)  # from here on the sign-in counts
        if is_right:
            self._sign_in.use(account)
        self._to_account(handled, account, MessageKind.SIGNED_IN, texts.signed_in())
        return HandledResult.DONE

    # --- "Open a case" on an alert (workflow 14) -------------------------------------------------

    def _open_emergency(self, handled: HandledMessage, message: Message) -> HandledResult:
        if self._parts.outbox.is_prepared(MessageKind.BUTTON_REFUSED, handled.messageKey):
            return HandledResult.REFUSED
        press, emergencies = _read_button(message.button or ""), self._cases.emergencies
        key = press.emergency if press else ""
        emergency = emergencies.find(key) or emergencies.save_from_alert(key, message.alert_text, handled.receivedAt)
        if emergency is None:
            self._to_head(MessageKind.BUTTON_REFUSED, About(handled.messageKey), texts.emergency_not_saved())
            return HandledResult.REFUSED
        self._cases.finish(emergencies.case_of(key) or emergencies.open_case(emergency))
        return HandledResult.DONE

    def _name_case(self, message: Message, press: Press, case_id: int) -> Result:
        """A second press (BR5.7). Its key is saved last and at once as finished: so an open key of
        such a press always means that the press itself has opened the case, or was still about to."""
        self._cases.finish(case_id)
        text = texts.emergency_has_case(case_id, self._cases.joining.last_of_chain(case_id))
        self._to_head(MessageKind.BUTTON_REFUSED, About(message.key, case_id), text)
        self._store.insert_once(self._finished(_button_message(message, press), HandledResult.REFUSED))
        return Result.REFUSED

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
                self._waiting.end(AwaitedKind.PRICE, case_id=case_id)
                return self._refuse_button(handled, file)
            price = parse_price(message.text or "")
            if price is None:
                about = About(key, case_id, file.case.currentProposalId)
                self._to_head(MessageKind.PRICE_REFUSED, about, texts.price_refused(case_id))
                return HandledResult.REFUSED
            self._cases.prices.save_split(file, price, key)
        self._waiting.end(AwaitedKind.PRICE, case_id=case_id)
        self._waiting.end_change(case_id)  # only lists were shown for it (BR8.22)
        return HandledResult.DONE

    def _ask_price(self, file: CaseFile, key: str) -> None:
        """Waits for the price of this case only (BR8.9), then asks for it."""
        chat = self._parts.identity.committee_head_chat or ""
        self._waiting.start(chat, AwaitedKind.PRICE, case_id=file.case_id)
        proposal_id = file.case.currentProposalId or ""
        drops_changes = self._cases.prices.drops_changed_shares(file)
        text, buttons = texts.ask_price(file.case_id, number_of(proposal_id), drops_changes)
        self._to_head(MessageKind.ASK_PRICE, About(key, file.case_id, proposal_id), text, buttons)

    # --- Reason and shares (workflows 16 and 17) -------------------------------------------------

    def _reason(self, handled: HandledMessage, message: Message) -> HandledResult | None:
        """Workflow 16, steps 8 and 9, and workflow 17, step 4. None: the correction is applied next."""
        case_id, key = handled.caseId or 0, handled.messageKey
        if not self._parts.identity.is_committee_head(message.account):
            log_failure("reason", "refused: not the committee head", case_id)
            return HandledResult.REFUSED
        if self._parts.outbox.is_prepared(MessageKind.INPUT_REFUSED, key):
            return HandledResult.REFUSED
        file = self._cases.finish(case_id)
        if file and self._is_mine(file, key):
            self._waiting.end(AwaitedKind.REASON, case_id=case_id)
            return None
        if self._is_finished(key):
            return HandledResult.DONE
        draft = file and file.draft
        if not file or not draft or draft.decidedAt or not draft.complete or not file.allows(draft):
            return self._end_change(AwaitedKind.REASON, case_id, key)
        reason = (message.text or "").strip()
        if not 1 <= len(reason) <= MAX_REASON:
            self._to_head(MessageKind.INPUT_REFUSED, About(key, case_id), texts.reason_refused(case_id))
            return HandledResult.REFUSED
        file.save_draft(replace(draft, reason=reason, lastKey=key, decidedAt=file.now))  # from here on it counts
        self._waiting.end(AwaitedKind.REASON, case_id=case_id)
        if draft.kind == DraftKind.CORRECTION:
            return None
        self._cases.recovery.complete(file)  # changed shares need no AI model
        return HandledResult.DONE

    def _shares(self, handled: HandledMessage, message: Message) -> HandledResult:
        """Workflow 17, steps 2 and 3."""
        case_id, key = handled.caseId or 0, handled.messageKey
        if not self._parts.identity.is_committee_head(message.account):
            log_failure("shares", "refused: not the committee head", case_id)
            return HandledResult.REFUSED
        if self._parts.outbox.is_prepared(MessageKind.INPUT_REFUSED, key):
            return HandledResult.REFUSED
        if self._parts.outbox.is_prepared(MessageKind.ASK_REASON, key):
            return HandledResult.DONE
        file = self._cases.finish(case_id)
        draft = file and file.draft
        if not file or not draft or draft.kind != DraftKind.SHARES or draft.decidedAt or not file.allows(draft):
            return self._end_change(AwaitedKind.SHARES, case_id, key)
        if draft.lastKey != key:
            shares = self._cases.shares.read(file, message.text or "")
            if isinstance(shares, str):  # what is wrong with them; the waiting goes on
                self._to_head(MessageKind.INPUT_REFUSED, About(key, case_id), shares)
                return HandledResult.REFUSED
            self._cases.shares.save_typed(file, shares, key)
        self._cases.shares.ask_reason(file, key)
        return HandledResult.DONE

    def _end_change(self, kind: AwaitedKind, case_id: int, key: str) -> HandledResult:
        """The case or its draft no longer allows this change (BR8.21)."""
        self._to_head(MessageKind.INPUT_REFUSED, About(key, case_id), texts.change_ended(case_id))
        self._waiting.end_change(case_id)
        self._waiting.end(kind, case_id=case_id)
        return HandledResult.REFUSED

    def _is_mine(self, file: CaseFile, key: str) -> bool:
        """This press or text has decided the change that is still being applied."""
        return file.is_being_changed and file.draft is not None and file.draft.lastKey == key

    def _is_finished(self, key: str) -> bool:
        """The change that this press or text has decided was completed just now, and its message with it."""
        now = self._store.get(HandledMessage, messageKey=key)
        return now is not None and now.status == HandledStatus.FINISHED

    # --- Notices (workflows 29 to 31) ------------------------------------------------------------

    def _notice_text(self, handled: HandledMessage, message: Message) -> HandledResult:
        if not self._parts.identity.is_committee_head(message.account):  # BR17.1
            log_failure("notice", "refused: not the committee head", handled.caseId)
            return HandledResult.REFUSED
        return self._notices.own_text(handled.messageKey, handled.caseId, message.text or "")

    def advance_notice(self, key: str, ask: bool = True) -> bool:
        """Takes the draft that this press began as far as it can go, and then finishes the press. False if it
        is being written right now, or if only an AI model can go on and `ask` is False."""
        if not self._notices.advance(key, ask):
            return False
        with self._store.one_change():
            self._finish_key(key)
        return True

    # --- Buttons ---------------------------------------------------------------------------------

    def _press(self, handled: HandledMessage, choice: str | None, again: bool) -> HandledResult | None:
        """Only for presses of the committee head; others never get this far. None: more work."""
        key, action = handled.messageKey, ButtonAction(handled.action or "")
        prepared = self._parts.outbox.is_prepared
        if prepared(MessageKind.BUTTON_REFUSED, key):
            return HandledResult.REFUSED
        if any(prepared(kind, key) for kind in QUESTIONS):
            return HandledResult.DONE
        if any(prepared(kind, key) for kind in ENDINGS):
            self._waiting.end_change(handled.caseId or 0)
            return HandledResult.DONE
        file = self._cases.finish(handled.caseId or 0)
        if file is None:
            return self._refuse_button(handled, file)
        if self._is_mine(file, key):
            return None
        if self._is_finished(key):
            return HandledResult.DONE
        if file.case.state == CaseState.JOINED:  # BR6.7
            other = self._cases.joining.last_of_chain(file.case_id)
            return self._refuse_button(handled, file, texts.joined_elsewhere(file.case_id, other))
        if file.is_being_changed:  # BR8.22
            return self._refuse_button(handled, file, texts.being_changed(file.case_id))
        if action in NOT_DURING_A_CHANGE and self._waiting.is_asked_for_a_change(file.case_id):
            return self._refuse_button(handled, file, texts.finish_change_first(file.case_id))
        answer = self._act(file, handled, action, choice, again)
        if answer is Answer.INACTIVE:
            return self._refuse_button(handled, file)
        return None if answer is Answer.MORE_WORK else HandledResult.DONE

    def _act(
        self, file: CaseFile, handled: HandledMessage, action: ButtonAction, choice: str | None, again: bool
    ) -> Answer:
        key, number = handled.messageKey, handled.targetNumber or 0
        if action is ButtonAction.CORRECT:
            return self._cases.corrections.begin(file, number, key, again)
        if action in STEPS:
            return self._cases.corrections.choose(file, action, number, choice, key, again)
        if action is ButtonAction.CHANGE_SHARES:
            return self._cases.shares.begin(file, number, key, again)
        if action is ButtonAction.CANCEL_DRAFT:
            return self._cancel_draft(file, number, key)
        if not self._decide(file, action, number, key, again):
            return Answer.INACTIVE
        self._waiting.end_change(file.case_id)  # any other action ends a change (BR8.22)
        if action in (ButtonAction.PRICE, ButtonAction.CHANGE):
            self._ask_price(file, key)
        return Answer.DONE

    def _cancel_draft(self, file: CaseFile, number: int, key: str) -> Answer:
        if file.draft is None or file.draft.basedOn != number:
            return Answer.INACTIVE
        about = About(key, file.case_id, file.case.currentProposalId)
        self._to_head(MessageKind.DRAFT_CANCELLED, about, texts.draft_cancelled(file.case_id))
        file.end_change()
        return Answer.DONE

    def _decide(self, file: CaseFile, action: ButtonAction, number: int, key: str, again: bool) -> bool:
        """The actions of piece 1. False if the button is no longer active (BR8.6)."""
        decisions, prices = self._cases.decisions, self._cases.prices
        match action:
            case ButtonAction.APPROVE:
                return decisions.approve(file, number, again)
            case ButtonAction.REJECT:
                return decisions.reject(file, number, again)
            case ButtonAction.CONFIRM:
                return decisions.confirm(file, number, again)
            case ButtonAction.CLOSE:
                return decisions.close(file, again)
            case ButtonAction.PRICE:
                return prices.withdraw_for_new_price(file, number)
            case ButtonAction.CHANGE:
                return prices.replace_split(file, number, again)
            case ButtonAction.CANCEL_PRICE:
                done = prices.cancel_question(file, number, key)
                if done:
                    self._waiting.end(AwaitedKind.PRICE, case_id=file.case_id)
                return done
            case ButtonAction.CANCEL_SPLIT:
                return prices.cancel_split(file, number, key, again)
        return False

    def _refuse_button(self, handled: HandledMessage, file: CaseFile | None, why: str | None = None) -> HandledResult:
        case_id = handled.caseId or 0
        about = About(handled.messageKey, case_id)
        text = why or texts.button_refused(case_id, file and file.case, file and file.open_split)
        self._to_head(MessageKind.BUTTON_REFUSED, about, text)
        return HandledResult.REFUSED

    def _to_head(self, kind: MessageKind, about: About, text: str, buttons: texts.Buttons = ()) -> None:
        chat = self._parts.identity.committee_head_chat
        self._parts.outbox.to_committee_head(kind, about, chat, text, buttons)

    def finish_presses(self) -> int:
        """Ends every press that was started and not finished. Gives how many are left."""
        left = 0
        for handled in self._store.find(HandledMessage, status=HandledStatus.OPEN):
            if handled.meaning in (Meaning.BUTTON, Meaning.NOTICE_BUTTON):
                left += not attempt("finish press", handled.caseId, lambda key=handled.messageKey: self._end_press(key))
        return left

    def _end_press(self, key: str) -> None:
        """Completes a press whose own change is saved. Any other one is over: the flow has told the
        committee head that it was not done, so it must never take effect later (workflow 9)."""
        with self._store.one_change():
            handled = self._store.get(HandledMessage, messageKey=key)
            if handled is None or handled.status != HandledStatus.OPEN:
                return  # finished meanwhile
            if handled.meaning == Meaning.NOTICE_BUTTON:
                if self._notices.has_counted(handled):
                    self._finish_or_go_on(handled, self._notices.press(handled, None))
                else:
                    self._notices.undo(handled)
                    self._finish(handled, HandledResult.NOT_SAVED)
                return
            answers = (MessageKind.BUTTON_REFUSED, *QUESTIONS, *ENDINGS)
            has_answer = any(self._parts.outbox.is_prepared(kind, key) for kind in answers)
            file = self._cases.finish(handled.caseId or 0)
            if has_answer or (file and self._has_counted(file, handled)):
                self._finish_or_go_on(handled, self._press(handled, None, again=True))
            else:
                self._finish(handled, HandledResult.NOT_SAVED)

    def _has_counted(self, file: CaseFile, handled: HandledMessage) -> bool:
        """Whether the first change that this press makes is saved."""
        number = handled.targetNumber or 0
        split, waits = file.split(number), file.case.state == CaseState.WAITING_FOR_PRICE
        match ButtonAction(handled.action or ""):
            case ButtonAction.APPROVE:
                approved = file.proposal is not None and file.proposal.status == ProposalStatus.APPROVED
                return file.is_current(number) and approved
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
        # Correct, its lists, and Change shares save the draft first.
        is_last = file.draft is not None and file.draft.lastKey == handled.messageKey
        return is_last or self._is_finished(handled.messageKey)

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

    def advance(self, report_id: str, ask: bool = True) -> bool:
        """Takes a report as far as it can go. False if its case is being worked on right now, or if the
        payer can only be found by asking and `ask` is False."""
        with self._store.one_change():
            report = self._store.get(Report, reportId=report_id)
            if report is None:
                return True
            if next_step(report) in (NextStep.READ, NextStep.JUDGE):
                report = self._cases.reports.end_unread(report)
            if next_step(report) is NextStep.WAIT_FOR_PLACE:
                self.ask_place(report)
                return True
        if not self._cases.progress.place_report(report_id, ask):
            return False
        with self._store.one_change():
            self._waiting.end(AwaitedKind.PLACE, report_id=report_id)
        if report.answerMeaning == AnswerMeaning.NEW_REPORT and not self.advance(
            report_key(report.answerMessageKey or ""), ask
        ):
            return False
        with self._store.one_change():
            self._finish_report(report)
        return True

    def ask_place(self, report: Report) -> None:
        """Asks once (BR4.3). An earlier question of the same resident ends without an answer."""
        account = self._parts.identity.account_of(report.residentId)
        if account is None:
            log_failure("ask for the place", "the resident has no linked account")
            self.close_question(report)
            return
        awaited = self._waiting.awaited(account, AwaitedKind.PLACE)
        if awaited is None or awaited.reportId != report.reportId:
            earlier = self._store.get(Report, reportId=awaited.reportId) if awaited else None
            if earlier and next_step(earlier) is NextStep.WAIT_FOR_PLACE:
                self._cases.progress.place_report(earlier.reportId, ask=False)  # its place is unknown
                self._finish_report(earlier)
            self._waiting.start(account, AwaitedKind.PLACE, report_id=report.reportId)
        self._parts.outbox.to_resident(MessageKind.ASK_PLACE, About(report.reportId), account, texts.ask_place())
        self._finish_report(report)

    def close_question(self, report: Report) -> None:
        """No answer came: the report goes to the committee head as it is (BR4.4)."""
        self._cases.progress.place_report(report.reportId, ask=False)  # its place is unknown
        self._waiting.end(AwaitedKind.PLACE, report_id=report.reportId)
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
        if handled.meaning == Meaning.TEXT:
            text = self._texts.get(key)
            if text and text.status != TextStatus.DONE:
                return  # still being worked on
            result = HandledResult.DONE if text else HandledResult.NOT_SAVED
        elif handled.meaning == Meaning.CHOICE:  # the press of a resident, completed as such (BR12.6)
            text = self._texts.get(f"tg-{handled.targetNumber}")
            if self._choose(handled) is None and text and text.status != TextStatus.DONE:
                return
            result = HandledResult.DONE if text and text.pressKey == key else HandledResult.REFUSED
        elif handled.meaning in FROM_REPORTS:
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
        elif handled.meaning in (Meaning.REASON, Meaning.SHARES):
            file = self._cases.finish(handled.caseId or 0)
            if file and handled.meaning == Meaning.REASON and self._is_mine(file, key):
                self._waiting.end(AwaitedKind.REASON, case_id=file.case_id)
                return  # still being applied
            if file and handled.meaning == Meaning.SHARES and file.draft and file.draft.lastKey == key:
                self._cases.shares.ask_reason(file, key)
            if self._is_finished(key):
                return
            if prepared(MessageKind.INPUT_REFUSED, key):
                result = HandledResult.REFUSED
            elif prepared(MessageKind.ASK_REASON, key):
                result = HandledResult.DONE
        elif handled.meaning == Meaning.NOTICE_TEXT:
            result = self._notices.end_text(key) or result
        elif handled.meaning == Meaning.OPEN_EMERGENCY:
            if prepared(MessageKind.BUTTON_REFUSED, key):
                result = HandledResult.REFUSED
            elif self._cases.emergencies.has_opened_a_case_since(handled.receivedAt):
                result = HandledResult.DONE
        elif handled.meaning == Meaning.SIGN_IN_EMAIL and self._sign_in.code_for(key):
            result = self._say_code_sent(handled)
        elif prepared(MessageKind.SIGNED_IN, key):
            result = HandledResult.DONE
        elif any(prepared(kind, key) for kind in REFUSALS):
            result = HandledResult.REFUSED
        self._finish(handled, result)


def attempt(step: str, case_id: int | None, work: Callable[[], object]) -> bool:
    """One broken record must not stop the others. It is logged and tried again later (BR11.4)."""
    try:
        work()
    except Exception as error:  # noqa: BLE001
        log_failure(step, error, case_id)
        return False
    return True


def _read_button(value: str) -> Press | None:
    choice = CHOICE_BUTTON.fullmatch(value)
    if choice:
        return Press(ButtonAction(choice[1]), None, text=choice[2])
    opening = OPEN_BUTTON.fullmatch(value)
    if opening:
        return Press(ButtonAction.OPEN, None, emergency=opening[1])
    match = BUTTON.fullmatch(value)
    if not match or match[1] not in list(ButtonAction):
        return None
    action, choice = ButtonAction(match[1]), match[4]
    names_only_a_case = action in (ButtonAction.CLOSE, ButtonAction.NOTICE)
    if action in (ButtonAction.OPEN, *CHOICES_OF_A_TEXT) or (match[3] is None) != names_only_a_case:
        return None
    if (choice not in CHOICES[action]) if action in CHOICES else choice is not None:
        return None
    if action in ABOUT_A_NOTICE and match[3]:
        return Press(action, None, int(match[2]), version=int(match[3]))
    return Press(action, int(match[2]), int(match[3]) if match[3] else None, choice)


def _button_message(message: Message, press: Press) -> HandledMessage:
    if press.text:
        return HandledMessage(
            messageKey=message.key,
            meaning=Meaning.CHOICE,
            action=press.action,
            targetNumber=int(press.text.removeprefix("tg-")),
            receivedAt=message.received_at,
        )
    if press.emergency:
        return HandledMessage(messageKey=message.key, meaning=Meaning.OPEN_EMERGENCY, receivedAt=message.received_at)
    return HandledMessage(
        messageKey=message.key,
        meaning=Meaning.NOTICE_BUTTON if press.action in ABOUT_A_NOTICE else Meaning.BUTTON,
        caseId=press.case_id,
        action=press.action,
        targetNumber=press.number,
        receivedAt=message.received_at,
    )
