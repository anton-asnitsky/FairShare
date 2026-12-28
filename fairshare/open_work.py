"""Finishing open work: at the start and with every timer call (workflow 9, BR11.4)."""

from collections.abc import Callable
from datetime import timedelta

from fairshare.case_manager import CaseFile, CaseManager, NextStep, Parts, needs_payer, next_step
from fairshare.conversation_router import ConversationRouter, attempt
from fairshare.model import (
    AwaitedInput,
    AwaitedKind,
    Case,
    CaseState,
    Draft,
    HandledMessage,
    HandledStatus,
    Meaning,
    Report,
    Split,
    SplitStatus,
)
from fairshare.record_store import DamagedData

LEFT_ALONE = timedelta(minutes=1)  # newer work may still be under way
GRACE = timedelta(minutes=2)  # a text sent in time may arrive late (BR4.4)
FINAL = (CaseState.CLOSED, CaseState.REJECTED, CaseState.JOINED)


class OpenWork:
    def __init__(self, parts: Parts, cases: CaseManager, router: ConversationRouter) -> None:
        self._parts = parts
        self._store = parts.store
        self._cases = cases
        self._router = router
        self._started_at = parts.clock.now()
        self._complete: set[int] = set()  # final cases in which nothing was missing; only this process writes

    def at_start(self) -> None:
        """Everything except the AI model, so that calls are accepted soon."""
        self._run(at_start=True)

    def timer(self) -> tuple[int, int]:
        """E4: how many items were finished, and how many are left."""
        finished = self._run(at_start=False)
        waiting, unfinished = self._to_read(), self._to_advance()
        if waiting:
            report_id = waiting[0].reportId
            finished += self._count("read report", None, lambda: self._router.advance(report_id))
        elif unfinished:
            case_id = unfinished[0]
            finished += self._count("find payer", case_id, lambda: self._cases.progress.advance(case_id))
        return finished, self._count_left()

    def _run(self, at_start: bool) -> int:
        """Each case, message or report is one change of its own, so that a new message never waits
        for all of them. What was found before is therefore looked up again inside its change."""
        finished = 0
        parts = (
            self._all_cases,
            self._messages,
            self._waitings,
            self._drafts,
            self._reports,
            self._failed_deliveries,
        )
        for part in parts:
            counts: list[int] = []
            attempt("finish open work", None, lambda part=part, counts=counts: counts.append(part(at_start)))
            finished += sum(counts)
        return finished

    def _try(self, step: str, case_id: int | None, work: Callable[[], object]) -> int:
        """Does the work as one change. 1 if something had to be changed."""
        with self._store.one_change():
            return self._count(step, case_id, work)

    def _count(self, step: str, case_id: int | None, work: Callable[[], object]) -> int:
        """The same for work that takes the lock itself, because it may ask the AI model in between."""
        before = self._store.writes
        attempt(step, case_id, work)
        return int(self._store.writes > before)

    # --- The parts -------------------------------------------------------------------------------

    def _all_cases(self, at_start: bool) -> int:
        if at_start:  # nobody else can change anything yet, so one read of each table is enough
            try:
                return self._all_at_once(self._cases.all_files())
            except DamagedData:  # slower, but only the damaged case is left out
                pass
        numbers = [case.caseId for case in self._store.find(Case) if case.caseId not in self._complete]
        return sum(self._try("finish case", n, lambda n=n: self._finish_case(self._cases.file(n))) for n in numbers)

    def _all_at_once(self, files: list[CaseFile]) -> int:
        finished, is_fresh = 0, True
        for file in files:
            now = file if is_fresh else self._cases.file(file.case_id)
            # Joining and correcting also change other cases, so those are read again.
            alone = now is not None and now.case.state != CaseState.JOINED and now.draft is None
            changed = self._try("finish case", file.case_id, lambda now=now: self._finish_case(now))
            is_fresh = is_fresh and (alone or not changed)
            finished += changed
        return finished

    def _finish_case(self, file: CaseFile | None) -> None:
        if file is None:
            return
        before = self._store.writes
        self._cases.recovery.complete(file)
        if needs_payer(file):  # as far as it goes without the AI model
            self._cases.progress.advance(file.case_id, ask=False)
        # Without a committee head some messages could not be prepared, so nothing counts as complete.
        if file.case.state in FINAL and self._store.writes == before and self._parts.identity.committee_head_chat:
            self._complete.add(file.case_id)

    def _messages(self, _: bool) -> int:
        """Texts wait a minute, also at the start: the flow may still send them again."""
        finished = 0
        limit = self._parts.clock.now() - LEFT_ALONE
        for handled in self._store.find(HandledMessage, status=HandledStatus.OPEN):
            if handled.receivedAt <= limit and handled.meaning != Meaning.BUTTON:
                finished += self._try("finish message", handled.caseId, lambda h=handled: self._finish_message(h))
        return finished + self._count("finish presses", None, self._router.finish_presses)

    def _finish_message(self, found: HandledMessage) -> None:
        handled = self._store.get(HandledMessage, messageKey=found.messageKey)
        if handled and handled.status == HandledStatus.OPEN:
            self._router.finish_left_over(handled)

    def _waitings(self, at_start: bool) -> int:
        now = self._parts.clock.now()
        may_close = not at_start and now >= self._started_at + GRACE
        finished = 0
        for awaited in self._store.find(AwaitedInput):
            is_over = may_close and now > awaited.expiresAt + GRACE
            ends = {AwaitedKind.PRICE: self._end_price, AwaitedKind.PLACE: self._end_place}
            end = ends.get(AwaitedKind(awaited.kind), self._end_change)
            finished += self._try("end waiting", awaited.caseId, lambda end=end, a=awaited, over=is_over: end(a, over))
        return finished

    def _end_change(self, awaited: AwaitedInput, is_over: bool) -> None:
        """A reason or shares: only while a change waits for them. Ends without a message (BR8.21)."""
        if not self._is_there(awaited):
            return
        case_id = awaited.caseId or 0
        draft = self._parts.waiting.draft(case_id)
        if draft is None or draft.decidedAt is not None:
            self._store.remove(awaited)
        elif is_over:
            self._parts.waiting.end_change(case_id)

    def _drafts(self, at_start: bool) -> int:
        """Changes that were begun and left, or that their case no longer allows (BR8.15)."""
        may_close = not at_start and self._parts.clock.now() >= self._started_at + GRACE
        finished = 0
        for draft in self._store.find(Draft, decidedAt=None):
            finished += self._try("end change", draft.caseId, lambda d=draft: self._end_draft(d.caseId, may_close))
        return finished

    def _end_draft(self, case_id: int, may_close: bool) -> None:
        draft, file = self._parts.waiting.draft(case_id), self._cases.file(case_id)
        if draft is None or draft.decidedAt is not None:
            return
        is_over = may_close and self._parts.clock.now() > draft.expiresAt + GRACE
        if is_over or file is None or not file.allows(draft):
            self._parts.waiting.end_change(case_id)

    def _is_there(self, awaited: AwaitedInput) -> bool:
        """False if it was answered, or asked again, since the list was read."""
        now = self._store.get(AwaitedInput, telegramAccount=awaited.telegramAccount, kind=awaited.kind)
        return now == awaited

    def _end_price(self, awaited: AwaitedInput, is_over: bool) -> None:
        if not self._is_there(awaited):
            return
        file = self._cases.file(awaited.caseId or 0)
        if is_over or file is None or not self._cases.prices.accepts_price(file):
            self._store.remove(awaited)

    def _end_place(self, awaited: AwaitedInput, is_over: bool) -> None:
        if not self._is_there(awaited):
            return
        if not self._router.waits_for_place(awaited.reportId or ""):
            self._store.remove(awaited)
        elif is_over:
            report = self._store.get(Report, reportId=awaited.reportId)
            if report:
                self._router.close_question(report)

    def _reports(self, _: bool) -> int:
        """Reports that need no AI model: a missing question, a missing case, or a judged answer."""
        finished = 0
        for report in self._store.find(Report, caseId=None):
            step = next_step(report)
            judged = step is NextStep.JUDGE and self._cases.reports.answer_became_a_report(report)
            if judged or step in (NextStep.WAIT_FOR_PLACE, NextStep.OPEN_CASE):
                finished += self._count(
                    "finish report", None, lambda r=report: self._router.advance(r.reportId, ask=False)
                )
        return finished

    def _failed_deliveries(self, _: bool) -> int:
        chat = self._parts.identity.committee_head_chat
        return self._try("report delivery", None, lambda: self._parts.outbox.report_failures(chat))

    # --- What is left ----------------------------------------------------------------------------

    def _to_read(self) -> list[Report]:
        """Reports for the AI model, oldest first. New ones are being read by their own call."""
        limit = max(self._parts.clock.now() - LEFT_ALONE, self._started_at)
        return [
            report
            for report in self._store.find(Report, caseId=None)
            if next_step(report) in (NextStep.READ, NextStep.JUDGE)
            and not self._cases.reports.is_busy(report.reportId)
            and (report.answerReceivedAt or report.receivedAt) <= limit
        ]

    def _to_advance(self) -> list[int]:
        """Cases that wait for the AI model to find the payer, oldest first (workflow 9). The timer
        asks for one of them at a time; new ones are being worked on by their own call."""
        limit = max(self._parts.clock.now() - LEFT_ALONE, self._started_at)
        decided = {draft.caseId: draft.decidedAt for draft in self._decided_drafts()}
        opened = {case.caseId: case.openedAt for case in self._store.find(Case, currentProposalId=None)}
        since = {**opened, **decided}
        waiting = [case_id for case_id, at in since.items() if at and at <= limit]
        return [n for n in sorted(waiting) if not self._cases.progress.is_busy(n)]

    def _decided_drafts(self) -> list[Draft]:
        return [draft for draft in self._store.find(Draft) if draft.decidedAt is not None]

    def _count_left(self) -> int:
        open_messages = self._store.find(HandledMessage, status=HandledStatus.OPEN)
        stopped = self._store.find(Split, status=SplitStatus.CONFIRMING)
        without_proposal = self._store.find(Case, currentProposalId=None)
        return len(open_messages) + len(stopped) + len(self._decided_drafts()) + len(without_proposal)
