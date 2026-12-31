"""Taking a case as far as it can go: joining, finding the payer, applying a correction.

The AI model can take seconds, so it is asked without holding back other changes. Meanwhile the
case is marked as being worked on, in memory. Afterwards the case is looked at again, and what it
is then decides (workflow 15B step 4, workflow 16 step 12, workflow 18 step 8).
"""

from dataclasses import replace
from datetime import timedelta

from fairshare.case_manager.corrections import Corrections
from fairshare.case_manager.files import WAITING_STATES, CaseFile, Parts, next_case_number, open_file
from fairshare.case_manager.joining import Joining
from fairshare.case_manager.payers import Finding, PayerFinder, Question, unclear_from_the_start
from fairshare.case_manager.proposals import Proposals
from fairshare.case_manager.recovery import Recovery
from fairshare.model import Case, Draft, ReadingResult, Report

PATIENCE = timedelta(minutes=10)  # after this the model is not asked any more


class Progress:
    def __init__(
        self,
        parts: Parts,
        recovery: Recovery,
        joining: Joining,
        payers: PayerFinder,
        proposals: Proposals,
        corrections: Corrections,
    ) -> None:
        self._parts = parts
        self._store = parts.store
        self._recovery = recovery
        self._joining = joining
        self._payers = payers
        self._proposals = proposals
        self._corrections = corrections
        self._busy: set[int] = set()

    def is_busy(self, case_id: int) -> bool:
        return case_id in self._busy

    # --- A report gets its case (workflow 15) ----------------------------------------------------

    def place_report(self, report_id: str, ask: bool = True) -> bool:
        """Joins an open case or opens one. False if the timer has to finish it."""
        while True:
            with self._store.one_change():
                report = self._store.get(Report, reportId=report_id)
                if report is None:
                    return True
                opened = report.caseId or self._opened_by(report)
                # A text that is no fault gets a case of its own, which the committee head can correct (BR12.8).
                alone = opened or report.readingResult == ReadingResult.NOT_A_FAULT
                match = None if alone else self._joining.match(report.place, report.placeApartment, report.fault)
                if match is None:
                    case_id, unfinished = opened or self._open(report), None
                else:
                    unfinished = self._unfinished(match.caseId)
                    if unfinished is None:
                        now = self._joining.match(report.place, report.placeApartment, report.fault)
                        if now is None or now.caseId != match.caseId:
                            continue  # finishing it has changed the match, so search again (R-12)
                        self._store.update(replace(report, caseId=match.caseId))  # from here on it has joined
                    case_id = match.caseId
            if unfinished is None:
                return self.advance(case_id, ask)
            if not self.advance(unfinished, ask):
                return False

    def _opened_by(self, report: Report) -> int | None:
        found = self._store.find(Case, originKey=report.reportId)
        return found[0].caseId if found else None

    def _open(self, report: Report) -> int:
        case = Case(
            caseId=next_case_number(self._parts),
            originKey=report.reportId,
            place=report.place,
            placeApartment=report.placeApartment,
            fault=report.fault,
            urgency=report.urgency,
            openedAt=self._parts.clock.now(),
        )
        return self._store.insert_once(case).caseId

    # --- A case goes on --------------------------------------------------------------------------

    def advance(self, case_id: int, ask: bool = True, waiting: tuple[int, ...] = ()) -> bool:
        """Completes a case. False if it is being worked on, or if only the model can go on and may
        not be asked now; the timer finishes it then. `waiting` are cases that wait for this one."""
        finding: Finding | None = None
        while True:
            with self._store.one_change():
                if case_id in self._busy:
                    return False
                file = open_file(self._parts, case_id)
                if file is None:
                    return True
                self._recovery.complete(file)
                if not needs_payer(file):
                    return True
                first = None
                draft = file.draft if file.is_being_changed else None
                if draft and draft.payer is None:
                    # The search right before the change decides, also after the model was asked.
                    place = (draft.place or "", draft.placeApartment, draft.fault or "")
                    match = self._joining.match(*place, except_case=case_id)
                    if match and match.caseId not in waiting:
                        first = self._unfinished(match.caseId)
                    if match and first is None:
                        if self._joining.match(*place, except_case=case_id) != match:
                            continue
                        self._corrections.note(file, draft)
                        self._joining.join(file, match.caseId, draft)
                        self._recovery.complete(file)
                        return True
                if first is None:
                    question = self._question(file, draft)
                    finding = finding or self._find_at_once(file, draft, question)
                    if finding:
                        self._propose(file, draft, finding)
                        return True
                    if not ask:
                        return False
                    self._busy.add(case_id)
            if first is not None:
                if not self.advance(first, ask, (*waiting, case_id)):
                    return False
                continue
            try:
                finding = self._payers.ask(question)
            finally:
                with self._store.one_change():
                    self._busy.discard(case_id)

    def _unfinished(self, case_id: int) -> int | None:
        """Finishes open work on another case (15A, step 3). Its number, if that is not possible here."""
        if case_id in self._busy:
            return case_id
        file = open_file(self._parts, case_id)
        if file is None:
            return None
        self._recovery.complete(file)
        return case_id if needs_payer(file) else None

    def _question(self, file: CaseFile, draft: Draft | None) -> Question:
        if draft:
            return self._corrections.question(file, draft)
        case = file.case
        return Question(case.place, case.placeApartment, case.fault, file.origin.receivedAt)

    def _find_at_once(self, file: CaseFile, draft: Draft | None, question: Question) -> Finding | None:
        found = self._corrections.chosen_payer(file, draft) if draft else unclear_from_the_start(file.origin, question)
        started = draft.decidedAt if draft and draft.decidedAt else file.case.openedAt
        return found or self._payers.at_once(question, may_ask=file.now <= started + PATIENCE)

    def _propose(self, file: CaseFile, draft: Draft | None, finding: Finding) -> None:
        if draft:
            self._corrections.apply(file, draft, finding)
        else:
            self._proposals.save(file, 1, finding)
        self._recovery.complete(file)


def needs_payer(file: CaseFile) -> bool:
    """After `Recovery.complete`: a decided correction is not applied, or there is no proposal yet."""
    return file.case.state in WAITING_STATES and (file.is_being_changed or file.proposal is None)
