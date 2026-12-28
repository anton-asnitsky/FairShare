"""One case with everything that belongs to it, and the parts the case manager works with."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from fairshare.ai_assistant import Reader
from fairshare.building_records import BuildingRecords
from fairshare.clock import Clock
from fairshare.identity import Identity
from fairshare.model import (
    ActorRole,
    Case,
    CaseEvent,
    CaseState,
    EventAction,
    Proposal,
    Record,
    Report,
    Split,
    SplitStatus,
    proposal_key,
    split_key,
)
from fairshare.outbox import Outbox
from fairshare.record_store import DamagedData, RecordStore

# Every allowed step of a case (BR8.11). Closed and rejected are final.
ALLOWED_STEPS = {
    CaseState.WAITING_FOR_DECISION: {CaseState.WAITING_FOR_PRICE, CaseState.DECIDED, CaseState.REJECTED},
    CaseState.WAITING_FOR_PRICE: {CaseState.DECIDED, CaseState.REJECTED},
    CaseState.DECIDED: {CaseState.CLOSED},
}
OPEN_SPLITS = {SplitStatus.SHOWN, SplitStatus.CONFIRMING, SplitStatus.CONFIRMED}


class StepNotAllowed(Exception):
    """A programming error: the case cannot move this way."""


@dataclass(frozen=True)
class Parts:
    store: RecordStore
    clock: Clock
    identity: Identity
    building: BuildingRecords
    outbox: Outbox
    reader: Reader


@dataclass
class CaseFile:
    """A case as it is stored now. Every change is saved first and then shown here."""

    parts: Parts
    case: Case
    reports: list[Report]
    proposals: list[Proposal]
    splits: list[Split]
    events: set[str]
    now: datetime = field(init=False)

    def __post_init__(self) -> None:
        self.now = self.parts.clock.now()

    # Finding

    @property
    def case_id(self) -> int:
        return self.case.caseId

    @property
    def origin(self) -> Report:
        """The report that opened the case."""
        for report in self.reports:
            if report.reportId == self.case.originKey:
                return report
        raise DamagedData("The report that opened a case does not exist any more.")

    @property
    def proposal(self) -> Proposal | None:
        """The current proposal of the case, whatever its status (BR8.6)."""
        return next((p for p in self.proposals if p.proposalId == self.case.currentProposalId), None)

    def is_current(self, number: int) -> bool:
        return self.case.currentProposalId == proposal_key(self.case_id, number)

    def split(self, sequence: int) -> Split | None:
        return next((s for s in self.splits if s.splitId == split_key(self.case_id, sequence)), None)

    @property
    def open_split(self) -> Split | None:
        return next((s for s in self.splits if s.status in OPEN_SPLITS), None)

    # Changing

    def move(self, state: CaseState, **changes: Any) -> None:
        if state not in ALLOWED_STEPS.get(CaseState(self.case.state), set()):
            raise StepNotAllowed(f"{self.case.state} to {state}")
        self.change_case(state=state, **changes)

    def change_case(self, **changes: Any) -> None:
        self.case = self.parts.store.update(replace(self.case, **changes))

    def change_proposal(self, proposal: Proposal, **changes: Any) -> None:
        self.proposals[self.proposals.index(proposal)] = self.parts.store.update(replace(proposal, **changes))

    def change_split(self, split: Split, **changes: Any) -> Split:
        changed = self.parts.store.update(replace(split, **changes))
        self.splits[self.splits.index(split)] = changed
        return changed

    def add_event(
        self, action: EventAction, role: ActorRole, about: str | None = None, at: datetime | None = None, **links: Any
    ) -> None:
        """One line in the history for each action and what it is about (BR11.11)."""
        event_id = ":".join(str(part) for part in (self.case_id, action, about) if part is not None)
        if event_id in self.events:
            return
        self.parts.store.insert_once(
            CaseEvent(
                eventId=event_id, caseId=self.case_id, action=action, actorRole=role, occurredAt=at or self.now, **links
            )
        )
        self.events.add(event_id)


def open_file(parts: Parts, case_id: int) -> CaseFile | None:
    store = parts.store
    case = store.get(Case, caseId=case_id)
    if case is None:
        return None
    return CaseFile(
        parts,
        case,
        reports=_with_origin(store.find(Report, caseId=case_id), store.find(Report, reportId=case.originKey)),
        proposals=store.find(Proposal, caseId=case_id),
        splits=store.find(Split, caseId=case_id),
        events={event.eventId for event in store.find(CaseEvent, caseId=case_id)},
    )


def open_all_files(parts: Parts) -> list[CaseFile]:
    """All cases at once, with one read of each table."""
    store = parts.store
    reports = store.find(Report)
    by_id = {report.reportId: report for report in reports}
    linked, proposals = _by_case(reports), _by_case(store.find(Proposal))
    splits, events = _by_case(store.find(Split)), _by_case(store.find(CaseEvent))
    return [
        CaseFile(
            parts,
            case,
            reports=_with_origin(linked[case.caseId], [by_id[k] for k in (case.originKey,) if k in by_id]),
            proposals=proposals[case.caseId],
            splits=splits[case.caseId],
            events={event.eventId for event in events[case.caseId]},
        )
        for case in store.find(Case)
    ]


def _with_origin(linked: list[Report], origin: list[Report]) -> list[Report]:
    return linked + [report for report in origin if report not in linked]


def _by_case[R: Record](records: Iterable[R]) -> dict[int, list[R]]:
    grouped: dict[int, list[R]] = defaultdict(list)
    for record in records:
        grouped[record.caseId].append(record)
    return grouped
