"""CaseManager: runs each case from report to closure, and is the only writer of cases and charges."""

from fairshare.case_manager.decisions import Decisions
from fairshare.case_manager.files import CaseFile, Parts, open_all_files, open_file
from fairshare.case_manager.prices import Prices
from fairshare.case_manager.reading import NextStep, ReportReader, next_step
from fairshare.case_manager.recovery import Recovery

__all__ = ["CaseFile", "CaseManager", "NextStep", "Parts", "next_step"]


class CaseManager:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        self.recovery = Recovery(parts)
        self.reports = ReportReader(parts)
        self.decisions = Decisions(self.recovery)
        self.prices = Prices(parts, self.recovery)

    def file(self, case_id: int) -> CaseFile | None:
        return open_file(self._parts, case_id)

    def finish(self, case_id: int) -> CaseFile | None:
        """The case, after everything that was started on it is finished (BR11.4)."""
        file = self.file(case_id)
        if file:
            self.recovery.complete(file)
        return file

    def all_files(self) -> list[CaseFile]:
        return open_all_files(self._parts)
