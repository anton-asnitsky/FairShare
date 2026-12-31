"""What a resident may know about their own reports, and since when a case is unchanged. Only reads."""

from dataclasses import dataclass, replace
from datetime import datetime

from fairshare.building_records import BuildingRecords, Citation
from fairshare.case_manager.files import CaseFile, Parts
from fairshare.case_manager.joining import Joining
from fairshare.model import (
    Case,
    CaseState,
    Charge,
    EventAction,
    Payer,
    Proposal,
    Report,
)

ENDED = (CaseState.DECIDED, CaseState.CLOSED)
# The lines of the history that set a state (BR16.4). A join counts only for the case that joined.
NEW_STATES = (
    EventAction.REPORTED,
    EventAction.CORRECTED,
    EventAction.APPROVED,
    EventAction.CONFIRMED,
    EventAction.CLOSED,
    EventAction.REJECTED,
)


@dataclass(frozen=True)
class OwnCase:
    """A case with the report of one resident. Who pays is there only after the decision (BR13.8)."""

    case: Case
    decided: Proposal | None = None
    citation: Citation | None = None
    all_take_part: bool = True
    share: int | None = None  # of the resident's own apartment

    @property
    def is_shared(self) -> bool:
        return self.decided is not None and self.decided.payer == Payer.SHARED


class OwnCases:
    def __init__(self, parts: Parts, joining: Joining) -> None:
        self._store = parts.store
        self._building: BuildingRecords = parts.building
        self._joining = joining

    def of(self, resident_id: str) -> list[Case]:
        """The newest first, each once; a case that has joined another one is shown as that one. All cases
        are read at once, so it costs the same however many there are."""
        reported = {r.caseId for r in self._store.find(Report, residentId=resident_id) if r.caseId is not None}
        cases = {case.caseId: case for case in self._store.find(Case)} if reported else {}
        numbers = {self._joining.last_of_chain(number, cases.get) for number in reported}
        return [cases[number] for number in sorted(numbers, reverse=True) if number in cases]

    def reports_without_case(self, resident_id: str) -> list[Report]:
        return [r for r in self._store.find(Report, residentId=resident_id) if r.caseId is None]

    def with_details(self, case: Case, apartment: int) -> OwnCase:
        """Who pays, the clause and the own share. Several reads, so only for a case that is shown."""
        own = self.decision(case)
        if own.decided is None:
            return own
        charge = self._store.get(Charge, caseId=case.caseId, apartmentNumber=apartment)
        return replace(own, share=charge.amount if charge else None)

    def decision(self, case: Case) -> OwnCase:
        """The same without anybody's share (BR17.5)."""
        if case.state not in ENDED or case.currentProposalId is None:
            return OwnCase(case)
        proposal = self._store.get(Proposal, proposalId=case.currentProposalId)
        if proposal is None:
            return OwnCase(case)
        rule = None
        if proposal.ruleId is not None and proposal.ruleVersion is not None:
            rule = self._building.rule(proposal.ruleId, proposal.ruleVersion)
        return OwnCase(
            case,
            proposal,
            citation=self._building.citation(proposal.clauseId) if proposal.clauseId else None,
            all_take_part=rule is None or not rule.exemptApartments,
        )


def unchanged_since(file: CaseFile) -> datetime:
    """The time of the last history line that set a state (BR16.4). Lines about notices and about the closing
    message set none."""
    has_joined = file.event_id(EventAction.JOINED)
    lines = [event for event in file.events.values() if event.action in NEW_STATES or event.eventId == has_joined]
    return lines[-1].occurredAt if lines else file.case.openedAt
