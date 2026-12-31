"""IncomingTexts: a new text from its saving to its end (workflows 19 to 21).

A text is saved before any AI model sees it (BR12.2). One reading says whether it is a fault or a
question; if that is not clear, its writer chooses with a button. What was decided is saved in one
step, and from then on it counts: after a stop the same follows. A text that is done is emptied.
"""

from collections import Counter
from dataclasses import replace
from datetime import datetime

from fairshare import texts
from fairshare.ai_assistant import NO, YES, Reading
from fairshare.case_manager import CaseManager, Parts
from fairshare.logs import log_failure
from fairshare.model import (
    MAX_ATTEMPTS,
    AwaitedKind,
    ButtonAction,
    Fault,
    IncomingText,
    MessageKind,
    OutgoingMessage,
    Place,
    QuestionKind,
    Report,
    TextRoute,
    TextStatus,
)
from fairshare.outbox import About
from fairshare.waiting import WAITING_TIME

MAX_FAILURES = 3  # after these a text no longer holds the place or the texts behind it; it is still tried


class IncomingTexts:
    def __init__(self, parts: Parts, cases: CaseManager) -> None:
        self._parts = parts
        self._store = parts.store
        self._reports = cases.reports
        self._busy: set[str] = set()
        self._failures: Counter[str] = Counter()  # work on a text that raised, since the start

    # --- Saving and finding ----------------------------------------------------------------------

    def get(self, key: str) -> IncomingText | None:
        return self._store.get(IncomingText, messageKey=key)

    def unfinished(self) -> list[IncomingText]:
        return [text for text in self._store.find(IncomingText) if text.status != TextStatus.DONE]

    def is_busy(self, key: str) -> bool:
        return key in self._busy

    def save(self, key: str, resident_id: str, account: str, text: str, received_at: datetime) -> None:
        """BR12.2. If a place is awaited for this account, its report is noted with the text (BR12.1)."""
        if self.get(key):
            return
        place = self._parts.waiting.awaited(account, AwaitedKind.PLACE)
        is_awaited = place and received_at <= place.expiresAt and self._reports.waits_for_place(place.reportId or "")
        self._store.insert_once(
            IncomingText(
                messageKey=key,
                residentId=resident_id,
                telegramAccount=account,
                text=text,
                awaitedReportId=place.reportId if place and is_awaited else None,
                receivedAt=received_at,
            )
        )

    def holds_place_open(self, report_id: str) -> bool:
        """Until a text about it is done, the time for the place does not end (BR12.10)."""
        return bool(self._about_place(report_id))

    def waits_for_earlier(self, text: IncomingText) -> bool:
        """A second text while a place is awaited waits for the first one (BR12.10)."""
        if not self._still_awaited(text):
            return False
        same = self._about_place(text.awaitedReportId or "")
        return text.messageKey in same and same[0] != text.messageKey

    def _about_place(self, report_id: str) -> list[str]:
        """The keys of the unfinished texts, oldest first. One that keeps failing does not hold the others."""
        same = [text.messageKey for text in self.unfinished() if text.awaitedReportId == report_id]
        return [key for key in same if self._failures[key] < MAX_FAILURES]

    def note_failure(self, key: str) -> None:
        self._failures[key] += 1

    def forget_failures(self, key: str) -> None:
        self._failures.pop(key, None)

    def next_after(self, text: IncomingText) -> str | None:
        """The text that has waited for this one."""
        for other in self.unfinished() if text.awaitedReportId else []:
            if other.awaitedReportId == text.awaitedReportId and other.status == TextStatus.NEW:
                return other.messageKey
        return None

    def _still_awaited(self, text: IncomingText) -> bool:
        return text.awaitedReportId is not None and self._reports.waits_for_place(text.awaitedReportId)

    # --- Sorting (workflow 19) -------------------------------------------------------------------

    def sort(self, key: str) -> bool:
        """One round with the model. False if this text is being worked on right now.

        The model is asked without holding back other changes (BR11.3). Afterwards the text is looked
        at again, and what was decided meanwhile wins.
        """
        with self._store.one_change():
            text = self.get(key)
            if text is None or text.status != TextStatus.NEW:
                return True
            if key in self._busy:
                return False
            if text.sortAttempts >= MAX_ATTEMPTS:  # three rounds were cut off by a stop (BR12.11)
                self._decide(text, None)
                return True
            text = self._store.update(replace(text, sortAttempts=text.sortAttempts + 1))
            self._busy.add(key)
        try:
            apartment = self._parts.identity.apartment_of(text.residentId)
            reading = self._parts.reader.read(text.text or "", apartment)
            with self._store.one_change():
                now = self.get(key)
                if now and now.status == TextStatus.NEW:
                    self._decide(now, reading)
        finally:
            with self._store.one_change():
                self._busy.discard(key)
        return True

    def _decide(self, text: IncomingText, reading: Reading | None) -> None:
        """Saves the reading and the route together. From here on it is decided what the text is."""
        if reading is None:
            self._store.update(text.moved(TextStatus.DECIDED, route=TextRoute.UNREAD))  # BR12.9
            return
        values = _values(reading)
        route = route_of(reading)
        if self._still_awaited(text) and route is not TextRoute.QUESTION:
            route = TextRoute.PLACE_ANSWER  # also an unsure one (BR12.10)
        if route is None:
            ends = self._parts.clock.now() + WAITING_TIME
            self._store.update(text.moved(TextStatus.ASKED, expiresAt=ends, **values))
        else:
            self._store.update(text.moved(TextStatus.DECIDED, route=route, **values))

    # --- Question or Fault (workflow 20) ---------------------------------------------------------

    def ask_kind(self, text: IncomingText) -> None:
        """BR12.5. The message has a fixed key, so it is prepared once."""
        shown, buttons = texts.choose_kind(text.messageKey, text.text or "")
        about = About(text.messageKey)
        self._parts.outbox.to_resident(MessageKind.CHOOSE_KIND, about, text.telegramAccount, shown, buttons)

    def can_choose(self, key: str, account: str, pressed_at: datetime) -> bool:
        """BR12.6: only the writer, only while it is asked, and only for 30 minutes."""
        text = self.get(key)
        if text is None:
            return False
        if text.telegramAccount != account:
            log_failure("button", "refused: another account pressed the button of a text")
            return False
        return self._is_open(text, pressed_at)

    def choose(self, key: str, action: str, press_key: str, pressed_at: datetime) -> bool:
        """Saves the choice with the key of the press; from here on it counts. True also for a repeat."""
        text = self.get(key)
        if text is None:
            return False
        if text.status == TextStatus.ASKED and self._is_open(text, pressed_at):
            is_question = action == ButtonAction.QUESTION
            changes = {"route": TextRoute.QUESTION if is_question else TextRoute.FAULT, "pressKey": press_key}
            if is_question and text.questionKind is None:
                changes["questionKind"] = QuestionKind.DOCUMENT
            text = self._store.update(text.moved(TextStatus.DECIDED, **changes))
        return text.pressKey == press_key

    def _is_open(self, text: IncomingText, pressed_at: datetime) -> bool:
        return text.status == TextStatus.ASKED and text.expiresAt is not None and pressed_at <= text.expiresAt

    def end_choice(self, key: str) -> None:
        """Nobody pressed in time: the committee head gets the text as an unclear report (BR12.7)."""
        text = self.get(key)
        if text and text.status == TextStatus.ASKED:
            self._store.update(text.moved(TextStatus.DECIDED, route=TextRoute.UNCLEAR))

    # --- Carrying out ----------------------------------------------------------------------------

    def carry_out(self, text: IncomingText) -> IncomingText:
        """Saves what a decided text becomes, unless it is a question, and then ends the text.

        An answer about a place whose report no longer waits is a new text. This can show only now,
        so the new route is saved before anything else (BR12.10).
        """
        report_id = text.awaitedReportId or ""
        is_answer = text.route == TextRoute.PLACE_ANSWER or (text.route == TextRoute.UNREAD and report_id)
        if is_answer and self._reports.waits_for_place(report_id):
            self._reports.judge(report_id, text, is_read=text.route == TextRoute.PLACE_ANSWER)
            self._parts.waiting.end(AwaitedKind.PLACE, report_id=report_id)
            return self.finish(text)
        if is_answer and self.has_answered(text):
            return self.finish(text)
        if text.route == TextRoute.PLACE_ANSWER:
            return self._store.update(replace(text, route=_route_of_values(text)))
        if text.route == TextRoute.UNREAD:
            self._reports.save_unread(text)
        else:
            self._reports.save(text, is_fault=text.route == TextRoute.FAULT)
        return self.finish(text)

    def has_answered(self, text: IncomingText) -> bool:
        """The report about whose place it was asked has this text as its answer."""
        report = self._store.get(Report, reportId=text.awaitedReportId) if text.awaitedReportId else None
        return report is not None and report.answerMessageKey == text.messageKey

    def finish(self, text: IncomingText) -> IncomingText:
        """BR12.12: done and emptied in one save."""
        done = self._store.update(text.moved(TextStatus.DONE))
        self._parts.outbox.empty(MessageKind.CHOOSE_KIND, text.messageKey)
        return done

    def empty_messages(self) -> None:
        """The two-button messages repeat the resident's words. They are emptied when nobody needs them any more."""
        for message in self._store.find(OutgoingMessage, kind=MessageKind.CHOOSE_KIND):
            key = message.messageId.removeprefix(f"{MessageKind.CHOOSE_KIND}:")
            text = self.get(key)
            if message.text and (text is None or text.status == TextStatus.DONE):
                self._parts.outbox.empty(MessageKind.CHOOSE_KIND, key)


def route_of(reading: Reading) -> TextRoute | None:
    """What a text is by its reading, or None if its writer has to say it (BR12.3)."""
    says = (reading.reports_fault, reading.asks_question)
    if says == (YES, NO):
        return TextRoute.FAULT
    if says == (NO, YES) and reading.question_kind is not None:
        return TextRoute.QUESTION
    if says == (NO, NO):
        return TextRoute.UNCLEAR
    return None


def _route_of_values(text: IncomingText) -> TextRoute:
    """For an answer that came too late: a new text by its saved reading (BR12.10)."""
    if text.fault != Fault.UNKNOWN:
        return TextRoute.FAULT
    return TextRoute.QUESTION if text.questionKind is not None else TextRoute.UNCLEAR


def _values(reading: Reading) -> dict[str, object]:
    return {
        "questionKind": reading.question_kind,
        # "In an apartment" is enough for a possible share; a report still asks which one.
        "place": Place.INSIDE_APARTMENT if reading.in_some_apartment else reading.place,
        "placeApartment": reading.place_apartment,
        "fault": reading.fault,
        "urgency": reading.urgency,
        "liftRepair": reading.lift_repair,
        "priceWords": reading.price_words,
    }
