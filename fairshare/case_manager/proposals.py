"""Proposals: saving one with the cases that it names, and its extra lines (BR6.5, BR7.11)."""

from dataclasses import asdict, replace
from datetime import datetime

from fairshare import texts
from fairshare.building_records import ISRAEL
from fairshare.case_manager.files import OPEN_STATES, CaseFile, Parts
from fairshare.case_manager.payers import Finding
from fairshare.model import Case, CaseState, Fault, Payer, Place, Proposal, ProposalSource, proposal_key

RECENT_DAYS = 14


class Proposals:
    def __init__(self, parts: Parts) -> None:
        self._store = parts.store
        self._building = parts.building

    def save(self, file: CaseFile, number: int, finding: Finding) -> None:
        if finding.source == ProposalSource.AI_SUGGESTION and finding.payer == Payer.PRIVATE_OWNER:
            # The model never hears of an apartment (BR7.7), so the number is filled in here (FR7.6).
            finding = replace(finding, responsibleApartment=file.case.placeApartment)
        proposal = Proposal(
            proposalId=proposal_key(file.case_id, number),
            caseId=file.case_id,
            relatedCaseIds=tuple(self._named_cases(file)) or None,
            **asdict(finding),
        )
        file.proposals.append(self._store.insert_once(proposal))

    def _named_cases(self, file: CaseFile) -> list[int]:
        received_at, found = file.origin.receivedAt, []
        for other in self._store.find(Case):
            line = other.caseId != file.case_id and relation(file.case, other, received_at)
            if line:
                found.append(other.caseId)
        return sorted(found)

    def lines(self, file: CaseFile, proposal: Proposal) -> list[str]:
        """The lines about a rule that was not used, and about other cases, as those cases are now."""
        lines = []
        if proposal.source != ProposalSource.RULE:  # BR7.11
            case = file.case
            unused = self._building.unused_rules(case.place, case.fault, file.origin.receivedAt)
            lines += [texts.UNUSED_RULES[status] for status in unused]
        for case_id in proposal.relatedCaseIds or ():
            other = self._store.get(Case, caseId=case_id)
            line = other and relation(file.case, other, file.origin.receivedAt)
            if line:
                lines.append(line)
        return lines


def is_known(case: Case) -> bool:
    return case.place != Place.UNKNOWN and case.fault != Fault.UNKNOWN


def relation(case: Case, other: Case, received_at: datetime) -> str | None:
    """How another case may belong to this one, or None. Unknown is never the same (BR6.2)."""
    if not is_known(case) or not is_known(other):
        return None
    same_place = (case.place, case.placeApartment) == (other.place, other.placeApartment)
    same_fault = case.fault == other.fault
    if other.state in OPEN_STATES:
        if same_place and not same_fault:
            return texts.related(other.caseId)
        if same_fault and not same_place and case.place == other.place == Place.INSIDE_APARTMENT:
            return texts.possible_duplicate(other.caseId, other.placeApartment or 0)
        return None
    if other.state in (CaseState.CLOSED, CaseState.REJECTED) and other.closedAt and same_place and same_fault:
        closed_on = other.closedAt.astimezone(ISRAEL).date()
        if (received_at.astimezone(ISRAEL).date() - closed_on).days <= RECENT_DAYS:
            return texts.closed_recently(other.caseId, other.state, closed_on)
    return None
