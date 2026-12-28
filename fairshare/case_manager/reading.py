"""Reports: saving them, having them read, and judging the answer about the place (workflows 4 and 5)."""

from dataclasses import replace
from datetime import datetime
from enum import Enum, auto

from fairshare.ai_assistant import Reading
from fairshare.case_manager.files import Parts
from fairshare.model import (
    AnswerMeaning,
    Fault,
    Place,
    ReadingResult,
    Report,
    Urgency,
    report_key,
)

MAX_ATTEMPTS = 3

# "Leak" is the general word; these name the same fault more exactly (decision for R-14).
EXACT_LEAKS = {Fault.BURST_PIPE, Fault.BLOCKED_DRAIN}


class NextStep(Enum):
    READ = auto()  # the model reads the report
    JUDGE = auto()  # the model reads the answer about the place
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


class ReportReader:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        self._store = parts.store
        self._busy: set[str] = set()

    def is_busy(self, report_id: str) -> bool:
        return report_id in self._busy

    def save_report(self, message_key: str, resident_id: str, text: str, received_at: datetime) -> None:
        report_id = report_key(message_key)
        if self._store.get(Report, reportId=report_id) is None:
            self._store.insert_once(
                Report(
                    reportId=report_id,
                    messageKey=message_key,
                    residentId=resident_id,
                    text=text,
                    receivedAt=received_at,
                )
            )

    def save_answer(self, report_id: str, message_key: str, text: str, received_at: datetime) -> bool:
        """False if the report no longer waits for this answer."""
        report = self._store.get(Report, reportId=report_id)
        if report is None or next_step(report) is not NextStep.WAIT_FOR_PLACE:
            return report is not None and report.answerMessageKey == message_key
        self._store.update(
            replace(report, placeAnswer=text, answerMessageKey=message_key, answerReceivedAt=received_at)
        )
        return True

    def read(self, report_id: str) -> bool:
        """One round with the model. False if this report is being worked on right now.

        The model is asked without holding back other changes (BR11.3). Afterwards the report is
        looked at again, and a result that is already there wins.
        """
        with self._store.one_change():
            if report_id in self._busy:
                return False
            report = self._start_round(report_id)
            if report is None:
                return True
            self._busy.add(report_id)
        step = next_step(report)
        text = report.text if step is NextStep.READ else report.placeAnswer
        try:
            apartment = self._parts.identity.apartment_of(report.residentId)
            reading = self._parts.reader.read(text or "", apartment)
            with self._store.one_change():
                now = self._store.get(Report, reportId=report_id)
                if now is not None and next_step(now) is step:
                    self._save_result(now, step, reading)
        finally:
            with self._store.one_change():
                self._busy.discard(report_id)
        return True

    def _start_round(self, report_id: str) -> Report | None:
        """Counts the attempt first. None if there is nothing left to ask the model."""
        report = self._store.get(Report, reportId=report_id)
        step = next_step(report) if report else NextStep.NOTHING
        if report is None or step not in (NextStep.READ, NextStep.JUDGE):
            return None
        if step is NextStep.JUDGE and self.answer_became_a_report(report):
            self._store.update(replace(report, answerMeaning=AnswerMeaning.NEW_REPORT))
            return None
        attempts = report.readAttempts if step is NextStep.READ else report.answerAttempts
        if attempts >= MAX_ATTEMPTS:
            self._save_result(report, step, None)
            return None
        if step is NextStep.READ:
            return self._store.update(replace(report, readAttempts=attempts + 1))
        return self._store.update(replace(report, answerAttempts=attempts + 1))

    def answer_became_a_report(self, report: Report) -> bool:
        """After a stop between the two saves of a new report, the saved report decides."""
        return self._store.get(Report, reportId=report_key(report.answerMessageKey or "")) is not None

    # --- Results ---------------------------------------------------------------------------------

    def _save_result(self, report: Report, step: NextStep, reading: Reading | None) -> None:
        if step is NextStep.READ:
            self._store.update(_with_reading(report, reading))
        else:
            self._judge(report, reading)

    def _judge(self, first: Report, answer: Reading | None) -> None:
        """BR4.5: does the answer belong to the first report, or is it a new one?"""
        if answer is None:
            changes = {"readingResult": ReadingResult.UNAVAILABLE, "answerMeaning": AnswerMeaning.UNAVAILABLE}
            self._store.update(replace(first, **changes))
            return
        fault = same_fault(first.fault, answer.fault)
        if fault is None:
            new = Report(
                reportId=report_key(first.answerMessageKey or ""),
                messageKey=first.answerMessageKey or "",
                residentId=first.residentId,
                text=first.placeAnswer or "",
                receivedAt=first.answerReceivedAt or first.receivedAt,
            )
            self._store.insert_once(_with_reading(new, replace(answer, is_fault=True)))
            self._store.update(replace(first, answerMeaning=AnswerMeaning.NEW_REPORT))
            return
        helps = answer.place != Place.UNKNOWN
        self._store.update(
            replace(
                first,
                place=answer.place,
                placeApartment=answer.place_apartment,
                fault=fault,
                urgency=_stronger(first.urgency, answer.urgency),
                readingResult=ReadingResult.READ,
                answerMeaning=AnswerMeaning.COMPLETES if helps else AnswerMeaning.NO_HELP,
            )
        )


def _with_reading(report: Report, reading: Reading | None) -> Report:
    if reading is None:
        return replace(report, readingResult=ReadingResult.UNAVAILABLE)
    if not reading.is_fault:
        result = ReadingResult.NOT_A_FAULT
    elif reading.place == Place.UNKNOWN:
        result = ReadingResult.PLACE_MISSING
    else:
        result = ReadingResult.READ
    return replace(
        report,
        place=reading.place,
        placeApartment=reading.place_apartment,
        fault=reading.fault,
        urgency=reading.urgency,
        readingResult=result,
    )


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
