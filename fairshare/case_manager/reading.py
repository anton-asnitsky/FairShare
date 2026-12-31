"""Reports: saving them with their reading, and judging the answer about the place (workflows 4, 5 and 21).

What a text says was read before, together with the question whether it is a fault at all (BR12.3).
Here nothing asks an AI model.
"""

from dataclasses import dataclass, replace
from enum import Enum, auto

from fairshare.case_manager.files import Parts
from fairshare.model import (
    AnswerMeaning,
    Case,
    Fault,
    IncomingText,
    Place,
    ReadingResult,
    Report,
    Urgency,
    report_key,
)

# "Leak" is the general word; these name the same fault more exactly (decision for R-14).
EXACT_LEAKS = {Fault.BURST_PIPE, Fault.BLOCKED_DRAIN}


class NextStep(Enum):
    READ = auto()  # only in backups of the first release: nobody has read the report
    JUDGE = auto()  # the same, for the answer about its place
    WAIT_FOR_PLACE = auto()
    OPEN_CASE = auto()
    NOTHING = auto()  # it has a case


def next_step(report: Report) -> NextStep:
    """What a report needs, from its saved values alone, so it is the same after a crash."""
    if report.caseId is not None:
        return NextStep.NOTHING
    if report.readingResult == ReadingResult.PENDING:
        return NextStep.READ
    if report.readingResult == ReadingResult.PLACE_MISSING and report.answerMeaning is None:
        return NextStep.WAIT_FOR_PLACE if report.answerMessageKey is None else NextStep.JUDGE
    return NextStep.OPEN_CASE


@dataclass(frozen=True)
class Described:
    """What a text says about a fault."""

    place: str
    placeApartment: int | None
    fault: str
    urgency: str


def described(text: IncomingText) -> Described:
    """The saved reading, for a report. There "in an apartment" without its number is no place (BR4.2)."""
    is_known = text.place != Place.INSIDE_APARTMENT or text.placeApartment is not None
    place = text.place if is_known else Place.UNKNOWN
    return Described(place, text.placeApartment, text.fault, text.urgency or Urgency.UNKNOWN)


class Reports:
    def __init__(self, parts: Parts) -> None:
        self._store = parts.store

    def waits_for_place(self, report_id: str) -> bool:
        report = self._store.get(Report, reportId=report_id)
        if report is None or next_step(report) is not NextStep.WAIT_FOR_PLACE:
            return False
        return not self._store.find(Case, originKey=report_id)

    def save(self, text: IncomingText, is_fault: bool) -> None:
        """A new report from a text that was read. A text that is no fault becomes an unclear one (BR12.8)."""
        found = described(text)
        if not is_fault:
            result = ReadingResult.NOT_A_FAULT
        else:
            result = ReadingResult.PLACE_MISSING if found.place == Place.UNKNOWN else ReadingResult.READ
        self._save(text, result, found)

    def save_unread(self, text: IncomingText) -> None:
        """Without the model the committee head chooses place and fault (BR12.9, before BR4.6)."""
        self._save(text, ReadingResult.UNAVAILABLE, None)

    def _save(self, text: IncomingText, result: ReadingResult, found: Described | None) -> None:
        report_id = report_key(text.messageKey)
        if self._store.get(Report, reportId=report_id) is None:
            values = vars(found) if found else {}
            self._store.insert_once(
                Report(
                    reportId=report_id,
                    messageKey=text.messageKey,
                    residentId=text.residentId,
                    text=text.text or "",
                    receivedAt=text.receivedAt,
                    readingResult=result,
                    **values,
                )
            )

    # --- The answer to "Where is it?" ------------------------------------------------------------

    def judge(self, report_id: str, text: IncomingText, is_read: bool) -> None:
        """BR4.5: does the answer belong to the first report, or is it a new one? Everything that
        follows for the first report is one save, so after a stop it is judged again or not at all."""
        first = self._store.get(Report, reportId=report_id)
        if first is None:
            return
        first = replace(
            first,
            placeAnswer=text.text,
            answerMessageKey=text.messageKey,
            answerReceivedAt=text.receivedAt,
        )
        if not is_read:
            changes = {"readingResult": ReadingResult.UNAVAILABLE, "answerMeaning": AnswerMeaning.UNAVAILABLE}
            self._store.update(replace(first, **changes))
            return
        answer = described(text)
        fault = same_fault(first.fault, answer.fault)
        if fault is None:
            self.save(text, is_fault=True)
            self._store.update(replace(first, answerMeaning=AnswerMeaning.NEW_REPORT))
            return
        helps = answer.place != Place.UNKNOWN
        self._store.update(
            replace(
                first,
                place=answer.place,
                placeApartment=answer.placeApartment,
                fault=fault,
                urgency=_stronger(first.urgency, answer.urgency),
                readingResult=ReadingResult.READ,
                answerMeaning=AnswerMeaning.COMPLETES if helps else AnswerMeaning.NO_HELP,
            )
        )

    # --- Backups of the first release ------------------------------------------------------------

    def end_unread(self, report: Report) -> Report:
        """A report or an answer that the first release had saved and not read: a case without a reading."""
        if next_step(report) is NextStep.READ:
            return self._store.update(replace(report, readingResult=ReadingResult.UNAVAILABLE))
        if self._store.get(Report, reportId=report_key(report.answerMessageKey or "")) is not None:
            return self._store.update(replace(report, answerMeaning=AnswerMeaning.NEW_REPORT))
        changes = {"readingResult": ReadingResult.UNAVAILABLE, "answerMeaning": AnswerMeaning.UNAVAILABLE}
        return self._store.update(replace(report, **changes))


def same_fault(first: str, second: str) -> str | None:
    """The fault that both name, in its most exact form, or None if they are different faults."""
    if second in (first, Fault.UNKNOWN):
        return first
    if first == Fault.UNKNOWN or (first == Fault.LEAK and second in EXACT_LEAKS):
        return second
    if second == Fault.LEAK and first in EXACT_LEAKS:
        return first
    return None


def _stronger(first: str, second: str) -> str:
    order = [Urgency.UNKNOWN, Urgency.NORMAL, Urgency.URGENT]
    return max(first, second, key=lambda value: order.index(Urgency(value)))
