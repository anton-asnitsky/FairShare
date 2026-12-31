"""DailyReminder: one list a day of the cases that wait for the committee head (workflow 33).

It reads cases and changes none (BR19.6). The timer asks every minute; the ReminderDay says that the
day is done, and the message has the key of the day, so a stop in between makes no second one.
"""

from datetime import datetime, timedelta

from fairshare import texts
from fairshare.building_records import ISRAEL
from fairshare.case_manager import OPEN_STATES, CaseFile, CaseManager, Parts, unchanged_since
from fairshare.logs import log_failure
from fairshare.model import Case, CaseEvent, CaseState, MessageKind, ReminderDay, ReminderResult
from fairshare.outbox import About
from fairshare.record_store import DamagedData

FROM_HOUR = 9  # in Israel
A_DAY = timedelta(hours=24)  # real hours, also when the clocks change (BR19.2)
SHOWN = 10  # lines in a group (BR19.3), and buttons (BR19.5)


class DailyReminder:
    def __init__(self, parts: Parts, cases: CaseManager) -> None:
        self._parts = parts
        self._store = parts.store
        self._cases = cases

    def check(self) -> None:
        """Prepares the reminder if it is due (BR19.1). A day that has passed is not made up for."""
        now = self._parts.clock.now()
        in_israel = now.astimezone(ISRAEL)
        chat, today = self._parts.identity.committee_head_chat, in_israel.date()
        if in_israel.hour < FROM_HOUR or chat is None:  # without a chat it is tried again (BR19.4)
            return
        with self._store.one_change():
            if self._store.get(ReminderDay, day=today):
                return
            due = self._waiting_cases(now)
            if due:
                text, buttons = _message(due)
                self._parts.outbox.to_committee_head(
                    MessageKind.REMINDER, About(today.isoformat()), chat, text, buttons
                )
            result = ReminderResult.SENT if due else ReminderResult.NOTHING_DUE
            self._store.insert_once(ReminderDay(day=today, result=result, doneAt=now))

    def _waiting_cases(self, now: datetime) -> list[tuple[Case, timedelta]]:
        """The open cases whose state is unchanged for more than 24 hours, the longest first."""
        open_files = [file for file in self._files() if file.case.state in OPEN_STATES]
        times = [(file.case, now - unchanged_since(file)) for file in open_files]
        return sorted(((case, time) for case, time in times if time > A_DAY), key=lambda c: (-c[1], c[0].caseId))

    def _files(self) -> list[CaseFile]:
        try:
            return self._cases.all_files()
        except DamagedData:  # slower, but only the damaged case is left out
            found = [self._file(number) for number in self._numbers()]
            return [file for file in found if file]

    def _numbers(self) -> list[int]:
        try:
            return [case.caseId for case in self._store.find(Case)]
        except DamagedData:  # a case itself; every case has a history
            return sorted({event.caseId for event in self._store.find(CaseEvent)})

    def _file(self, case_id: int) -> CaseFile | None:
        try:
            return self._cases.file(case_id)
        except DamagedData as error:
            log_failure("reminder", error, case_id)
            return None


def _message(due: list[tuple[Case, timedelta]]) -> tuple[str, texts.Buttons]:
    lines = [(case, time // A_DAY) for case, time in due]
    waiting = [line for line in lines if line[0].state != CaseState.DECIDED]
    decided = [line for line in lines if line[0].state == CaseState.DECIDED]
    shown = {case.caseId for group in (waiting, decided) for case, _ in group[:SHOWN]}
    for_notices = [case.caseId for case, _ in lines if case.caseId in shown][:SHOWN]
    return texts.reminder(waiting, decided, SHOWN, for_notices)
