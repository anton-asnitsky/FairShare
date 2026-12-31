"""CaseManager: runs each case from report to closure, and is the only writer of cases and charges."""

from fairshare.case_manager.corrections import STEPS, Corrections
from fairshare.case_manager.decisions import Decisions
from fairshare.case_manager.emergencies import Emergencies
from fairshare.case_manager.files import OPEN_STATES, Answer, CaseFile, Parts, open_all_files, open_file
from fairshare.case_manager.joining import Joining
from fairshare.case_manager.own_cases import OwnCases, unchanged_since
from fairshare.case_manager.payers import PayerFinder
from fairshare.case_manager.prices import Prices
from fairshare.case_manager.progress import Progress, needs_payer
from fairshare.case_manager.proposals import Proposals
from fairshare.case_manager.reading import NextStep, Reports, next_step
from fairshare.case_manager.recovery import Recovery
from fairshare.case_manager.shares import ChangedShares

__all__ = [
    "OPEN_STATES",
    "STEPS",
    "Answer",
    "CaseFile",
    "CaseManager",
    "NextStep",
    "Parts",
    "needs_payer",
    "next_step",
    "unchanged_since",
]


class CaseManager:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        payers, proposals = PayerFinder(parts.building, parts.suggester), Proposals(parts)
        self.joining = Joining(parts)
        self.shares = ChangedShares(parts)
        self.emergencies = Emergencies(parts)
        self.own_cases = OwnCases(parts, self.joining)
        self.recovery = Recovery(parts, self.emergencies, self.joining, proposals, self.shares, self.own_cases)
        self.corrections = Corrections(parts, payers, proposals)
        self.progress = Progress(parts, self.recovery, self.joining, payers, proposals, self.corrections)
        self.reports = Reports(parts)
        self.decisions = Decisions(self.recovery)
        self.prices = Prices(parts, self.recovery)

    def file(self, case_id: int) -> CaseFile | None:
        return open_file(self._parts, case_id)

    def finish(self, case_id: int) -> CaseFile | None:
        """The case, after everything that was started on it is finished (BR11.4), except what
        needs the AI model."""
        file = self.file(case_id)
        if file:
            self.recovery.complete(file)
            if needs_payer(file):
                self.progress.advance(case_id, ask=False)
                return self.file(case_id)
        return file

    def all_files(self) -> list[CaseFile]:
        return open_all_files(self._parts)
