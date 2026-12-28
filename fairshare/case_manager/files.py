"""One case with everything that belongs to it, and the parts the case manager works with."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import Enum, auto
from typing import Any

from fairshare.ai_assistant import Reader
from fairshare.building_records import BuildingRecords
from fairshare.case_manager.payers import Suggester
from fairshare.clock import Clock
from fairshare.identity import Identity
from fairshare.model import (
    ActorRole,
    Case,
    CaseEvent,
    CaseState,
    Draft,
    DraftKind,
    Emergency,
    EventAction,
    HandledMessage,
    HandledResult,
    HandledStatus,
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
from fairshare.waiting import Waiting

# Every allowed step of a case (BR8.11, BR8.23). Closed, rejected and joined are final.
ALLOWED_STEPS = {
    CaseState.WAITING_FOR_DECISION: {
        CaseState.WAITING_FOR_DECISION,  # Correct: a new proposal
        CaseState.WAITING_FOR_PRICE,
        CaseState.DECIDED,
        CaseState.REJECTED,
        CaseState.JOINED,
    },
    CaseState.WAITING_FOR_PRICE: {
        CaseState.WAITING_FOR_DECISION,  # Correct
        CaseState.DECIDED,
        CaseState.REJECTED,
        CaseState.JOINED,
    },
    CaseState.DECIDED: {CaseState.CLOSED},
}
WAITING_STATES = (CaseState.WAITING_FOR_DECISION, CaseState.WAITING_FOR_PRICE)
OPEN_STATES = (*WAITING_STATES, CaseState.DECIDED)  # a new report can join (BR6.1)
OPEN_SPLITS = {SplitStatus.SHOWN, SplitStatus.CONFIRMING, SplitStatus.CONFIRMED}


class StepNotAllowed(Exception):
    """A programming error: the case cannot move this way."""


class Answer(Enum):
    """What became of a press that changes a case step by step."""

    DONE = auto()
    MORE_WORK = auto()  # it counts; the rest may need the AI model, so it follows with E2
    INACTIVE = auto()  # the button is no longer active; nothing changed


@dataclass(frozen=True)
class Parts:
    store: RecordStore
    clock: Clock
    identity: Identity
    building: BuildingRecords
    outbox: Outbox
    reader: Reader
    waiting: Waiting
    first_case_number: int = 1  # BR11.16
    suggester: Suggester | None = None  # without one, no rule means unclear


@dataclass
class CaseFile:
    """A case as it is stored now. Every change is saved first and then shown here."""

    parts: Parts
    case: Case
    reports: list[Report]  # also the one that opened the case, if it was moved to another case since
    emergencies: list[Emergency]  # the same
    proposals: list[Proposal]
    splits: list[Split]
    events: dict[str, CaseEvent]  # in the order in which they were saved
    draft: Draft | None
    now: datetime = field(init=False)

    def __post_init__(self) -> None:
        self.now = self.parts.clock.now()

    # Finding

    @property
    def case_id(self) -> int:
        return self.case.caseId

    @property
    def origin(self) -> Report | Emergency:
        """The report or the emergency that opened the case."""
        for report in self.reports:
            if report.reportId == self.case.originKey:
                return report
        for emergency in self.emergencies:
            if emergency.emergencyId == self.case.originKey:
                return emergency
        raise DamagedData("The report that opened a case does not exist any more.")

    def opened_with(self, report: Report) -> bool:
        """The report that opened the case, or the one made from the emergency that opened it."""
        return report.reportId == self.case.originKey or report.messageKey == self.origin.messageKey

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

    @property
    def is_confirming(self) -> bool:
        return self.open_split is not None and self.open_split.status != SplitStatus.SHOWN

    @property
    def is_being_changed(self) -> bool:
        """A decided change is not completed yet (BR8.22)."""
        return self.draft is not None and self.draft.decidedAt is not None

    def allows(self, draft: Draft) -> bool:
        """Whether this change is still possible (BR8.15): a correction until the price is confirmed,
        changed shares while their split is shown. Always for the newest proposal or split (BR8.6)."""
        if self.is_confirming:
            return False
        if draft.kind == DraftKind.SHARES:
            split = self.split(draft.basedOn)
            waits = self.case.state == CaseState.WAITING_FOR_PRICE
            return waits and split is not None and split.status == SplitStatus.SHOWN
        return self.case.state in WAITING_STATES and self.is_current(draft.basedOn) and self.proposal is not None

    def event_id(self, action: EventAction, about: object = None) -> str:
        return ":".join(str(part) for part in (self.case_id, action, about) if part is not None)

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

    def save_draft(self, draft: Draft) -> Draft:
        store = self.parts.store
        self.draft = store.update(draft) if store.get(Draft, caseId=draft.caseId) else store.insert_once(draft)
        return self.draft

    def end_change(self) -> None:
        """Ends a change that does not count yet, with its awaited value (BR8.21)."""
        self.parts.waiting.end_change(self.case_id)
        self.draft = self.parts.waiting.draft(self.case_id)

    def remove_draft(self) -> None:
        """The change is applied. This is always the last step, right after the end of the message
        that has decided it: so a message that is still open never belongs to an earlier change."""
        if self.draft is None:
            return
        store = self.parts.store
        decided_by = store.get(HandledMessage, messageKey=self.draft.lastKey)
        if decided_by and decided_by.status == HandledStatus.OPEN and self.is_being_changed:
            done = {"status": HandledStatus.FINISHED, "result": HandledResult.DONE, "handledAt": self.now}
            store.update(replace(decided_by, **done))
        store.remove(self.draft)
        self.draft = None

    def add_event(
        self, action: EventAction, role: ActorRole, about: str | None = None, at: datetime | None = None, **links: Any
    ) -> None:
        """One line in the history for each action and what it is about (BR11.11)."""
        event_id = self.event_id(action, about)
        if event_id in self.events:
            return
        self.events[event_id] = self.parts.store.insert_once(
            CaseEvent(
                eventId=event_id, caseId=self.case_id, action=action, actorRole=role, occurredAt=at or self.now, **links
            )
        )


def next_case_number(parts: Parts) -> int:
    """The next free number; the first one comes from a setting (BR11.16)."""
    numbers = [case.caseId for case in parts.store.find(Case)]
    return max(max(numbers, default=0) + 1, parts.first_case_number)


def open_file(parts: Parts, case_id: int) -> CaseFile | None:
    store = parts.store
    case = store.get(Case, caseId=case_id)
    if case is None:
        return None
    reports = store.find(Report, reportId=case.originKey)
    emergencies = [] if reports else store.find(Emergency, emergencyId=case.originKey)
    return CaseFile(
        parts,
        case,
        reports=_with_origin(store.find(Report, caseId=case_id), reports),
        emergencies=_with_origin(store.find(Emergency, caseId=case_id), emergencies),
        proposals=store.find(Proposal, caseId=case_id),
        splits=store.find(Split, caseId=case_id),
        events={event.eventId: event for event in store.find(CaseEvent, caseId=case_id)},
        draft=parts.waiting.draft(case_id),
    )


def open_all_files(parts: Parts) -> list[CaseFile]:
    """All cases at once, with one read of each table."""
    store = parts.store
    reports, emergencies = store.find(Report), store.find(Emergency)
    linked, called = _by_case(reports), _by_case(emergencies)
    proposals, splits = _by_case(store.find(Proposal)), _by_case(store.find(Split))
    events = _by_case(store.find(CaseEvent))
    drafts = {draft.caseId: draft for draft in store.find(Draft)}
    return [
        CaseFile(
            parts,
            case,
            reports=_with_origin(linked[case.caseId], [r for r in reports if r.reportId == case.originKey]),
            emergencies=_with_origin(called[case.caseId], [e for e in emergencies if e.emergencyId == case.originKey]),
            proposals=proposals[case.caseId],
            splits=splits[case.caseId],
            events={event.eventId: event for event in events[case.caseId]},
            draft=drafts.get(case.caseId),
        )
        for case in store.find(Case)
    ]


def _with_origin[R: Record](linked: list[R], origin: list[R]) -> list[R]:
    return linked + [record for record in origin if record not in linked]


def _by_case[R: Record](records: Iterable[R]) -> dict[int, list[R]]:
    grouped: dict[int, list[R]] = defaultdict(list)
    for record in records:
        grouped[record.caseId].append(record)
    return grouped
