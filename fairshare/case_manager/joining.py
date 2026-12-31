"""Similar reports: joining an open case, and ending a corrected case that matches another (workflow 15).

A report has joined from the moment it is linked to the case; a corrected case from the moment its
state is `joined`. Everything that follows is done here, each step only if its result is missing.
"""

from collections.abc import Callable
from dataclasses import replace

from fairshare import texts
from fairshare.case_manager.files import OPEN_STATES, CaseFile, Parts, open_file
from fairshare.model import (
    ActorRole,
    AwaitedKind,
    Case,
    CaseEvent,
    CaseState,
    Draft,
    Emergency,
    EventAction,
    Fault,
    MessageKind,
    Place,
    ProposalStatus,
    Report,
    SplitStatus,
    Urgency,
)
from fairshare.outbox import About
from fairshare.record_store import DamagedData

URGENCIES = [Urgency.UNKNOWN, Urgency.NORMAL, Urgency.URGENT]


def more_urgent(first: str, second: str) -> str:
    return max(first, second, key=lambda value: URGENCIES.index(Urgency(value)))


class Joining:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        self._store = parts.store

    def match(self, place: str, apartment: int | None, fault: str, except_case: int | None = None) -> Case | None:
        """The open case about the same thing, with the lowest number (BR6.1). Unknown never matches (BR6.2)."""
        if place == Place.UNKNOWN or fault == Fault.UNKNOWN:
            return None
        found = [
            case
            for case in self._store.find(Case, place=place, placeApartment=apartment, fault=fault)
            if case.state in OPEN_STATES and case.caseId != except_case
        ]
        return min(found, key=lambda case: case.caseId, default=None)

    def last_of_chain(self, case_id: int, find: Callable[[int], Case | None] | None = None) -> int:
        """The case that has the reports now (BR6.7). `find` is for cases that were read before."""
        seen = set()
        while case_id not in seen:
            seen.add(case_id)
            case = find(case_id) if find else self._store.get(Case, caseId=case_id)
            if case is None or case.state != CaseState.JOINED or case.joinedToCaseId is None:
                return case_id
            case_id = case.joinedToCaseId
        raise DamagedData("Joined cases lead back to themselves.")

    # --- What belongs to a case ------------------------------------------------------------------

    def follow_links(self, file: CaseFile) -> None:
        """Links what opened the case, and notes in the history what belongs to it (BR10.5): the report
        that opened it as "reported", every other one as "joined" at the moment of linking."""
        origin = file.origin
        if origin.caseId is None:
            linked = self._store.update(replace(origin, caseId=file.case_id))
            records = file.reports if isinstance(origin, Report) else file.emergencies
            records[records.index(origin)] = linked
        file.add_event(EventAction.REPORTED, ActorRole.RESIDENT, at=origin.receivedAt)
        for report in file.reports:
            if report.caseId == file.case_id and not file.opened_with(report):
                if self._note_joined(file, report.reportId, report.messageKey, report.urgency):
                    self._tell_joined(file, report)
        for emergency in file.emergencies:
            if emergency.caseId == file.case_id and emergency.emergencyId != file.case.originKey:
                self._note_joined(file, emergency.emergencyId, emergency.messageKey, Urgency.URGENT)

    def _note_joined(self, file: CaseFile, record_id: str, message_key: str, urgency: str) -> bool:
        """True if it joined by itself, and did not come with a corrected case."""
        event_id = file.event_id(EventAction.JOINED, record_id)
        if event_id not in file.events:
            urgency = more_urgent(file.case.urgency, urgency)  # BR6.3: nothing else of the case changes
            if urgency != file.case.urgency:
                file.change_case(urgency=urgency)
            moved_from = self._moved_from(file.case_id, record_id, message_key)
            role = ActorRole.RESIDENT if moved_from is None else ActorRole.COMMITTEE_HEAD
            reason = None if moved_from is None else texts.other_case(moved_from)
            file.add_event(EventAction.JOINED, role, record_id, reason=reason)
        return file.events[event_id].reason is None

    def _moved_from(self, case_id: int, record_id: str, message_key: str) -> int | None:
        """The case that this report or emergency belonged to before, from the history of that case."""
        joined = [e for e in self._store.find(CaseEvent, action=EventAction.JOINED) if e.caseId != case_id]
        earlier = [event.caseId for event in joined if event.eventId.endswith(f":{record_id}")]
        if earlier:
            return earlier[-1]
        origins = [record_id, *(e.emergencyId for e in self._store.find(Emergency, messageKey=message_key))]
        opened = [case.caseId for key in origins for case in self._store.find(Case, originKey=key)]
        return opened[0] if opened else None

    def _tell_joined(self, file: CaseFile, report: Report) -> None:
        """The committee head hears of it, the resident does not (BR6.4)."""
        if self._parts.outbox.is_prepared(MessageKind.REPORT_JOINED, report.reportId):
            return
        apartment = self._parts.identity.apartment_of(report.residentId)
        text = texts.report_joined(file.case, file.open_split, report, apartment)
        about = About(report.reportId, file.case_id, file.case.currentProposalId)
        self._parts.outbox.to_committee_head(
            MessageKind.REPORT_JOINED, about, self._parts.identity.committee_head_chat, text
        )

    # --- A corrected case that matches another one (15C, BR6.6) ----------------------------------

    def join(self, file: CaseFile, other_id: int, draft: Draft) -> None:
        """From here on the case has joined; `finish` does the rest."""
        file.move(
            CaseState.JOINED,
            place=draft.place,
            placeApartment=draft.placeApartment,
            fault=draft.fault,
            joinedToCaseId=other_id,
            closedAt=file.now,
        )

    def finish(self, file: CaseFile) -> None:
        other_id = file.case.joinedToCaseId or 0
        target = self.last_of_chain(file.case_id)
        for records in (file.reports, file.emergencies):
            for place, record in enumerate(records):
                if record.caseId in (None, file.case_id):
                    records[place] = self._store.update(replace(record, caseId=target))
        target_file = open_file(self._parts, target)
        if target_file is None:
            raise DamagedData("A case joined one that does not exist.")
        self.follow_links(target_file)
        proposal = file.proposal
        if proposal and proposal.status in (ProposalStatus.CURRENT, ProposalStatus.APPROVED):
            file.change_proposal(proposal, status=ProposalStatus.REPLACED)
        for split in [s for s in file.splits if s.status == SplitStatus.SHOWN]:
            file.change_split(split, status=SplitStatus.CANCELLED)
        self._parts.waiting.end(AwaitedKind.PRICE, case_id=file.case_id)
        file.end_change()
        file.remove_draft()
        file.add_event(EventAction.JOINED, ActorRole.COMMITTEE_HEAD, reason=texts.other_case(other_id))
        self._parts.outbox.to_committee_head(
            MessageKind.CASE_JOINED,
            About(str(file.case_id), file.case_id, file.case.currentProposalId),
            self._parts.identity.committee_head_chat,
            texts.case_joined(file.case_id, other_id),
        )
