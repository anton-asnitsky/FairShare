"""Completing a case: every step that follows from what is already saved (workflows 6 to 9).

An action saves one thing that makes it count, for example "this proposal is approved". Everything
that follows is done here, each step only if its result is missing. So the normal way, a repeated
message and the work after a crash are the same code, and none of them can add anything twice.
"""

from dataclasses import replace

from fairshare import texts
from fairshare.case_manager.files import CaseFile, Parts, open_file
from fairshare.logs import log_failure
from fairshare.model import (
    ActorRole,
    Case,
    CaseState,
    Charge,
    EventAction,
    MessageKind,
    Payer,
    Proposal,
    ProposalSource,
    ProposalStatus,
    ReadingResult,
    Report,
    Rule,
    Split,
    SplitStatus,
    UnclearReason,
    number_of,
    proposal_key,
)
from fairshare.outbox import About

HEAD = ActorRole.COMMITTEE_HEAD


class Recovery:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        self._store = parts.store

    def open_case(self, report: Report) -> None:
        """Workflow 6A. One report opens one case, however often this is asked."""
        with self._store.one_change():
            found = self._store.find(Case, originKey=report.reportId)
            if not found:
                numbers = [case.caseId for case in self._store.find(Case)]
                case = Case(
                    caseId=max(numbers, default=0) + 1,
                    originKey=report.reportId,
                    place=report.place,
                    placeApartment=report.placeApartment,
                    fault=report.fault,
                    urgency=report.urgency,
                    openedAt=self._parts.clock.now(),
                )
                found = [self._store.insert_once(case)]
            file = open_file(self._parts, found[0].caseId)
            if file:
                self.complete(file)

    def complete(self, file: CaseFile) -> None:
        self._link_reports(file)
        self._propose(file)
        self._follow_approval(file)
        self._follow_rejection(file)
        self._follow_prices(file)
        if file.case.state == CaseState.CLOSED:
            file.add_event(EventAction.CLOSED, HEAD)
        self._tell_residents(file)
        self._tell_committee_head(file)

    # --- Opening ---------------------------------------------------------------------------------

    def _link_reports(self, file: CaseFile) -> None:
        for place, report in enumerate(file.reports):
            if report.caseId is None:
                file.reports[place] = self._store.update(replace(report, caseId=file.case_id))
        file.add_event(EventAction.REPORTED, ActorRole.RESIDENT, at=file.origin.receivedAt)

    def _propose(self, file: CaseFile) -> None:
        if file.case.currentProposalId is None:
            if not file.proposals:
                file.proposals.append(self._store.insert_once(self._new_proposal(file)))
            file.change_case(currentProposalId=file.proposals[0].proposalId)
        about = file.case.currentProposalId
        file.add_event(EventAction.PROPOSED, ActorRole.SYSTEM, about, proposalId=about)

    def _new_proposal(self, file: CaseFile) -> Proposal:
        case, report = file.case, file.origin
        key = proposal_key(case.caseId, 1)
        found = _unclear_because(report)
        if found is None:
            found = self._parts.building.look_up(case.place, case.fault, report.receivedAt)
        if not isinstance(found, Rule):
            return Proposal(
                proposalId=key,
                caseId=case.caseId,
                payer=Payer.UNCLEAR,
                reason=texts.UNCLEAR_REASONS[found],
                source=ProposalSource.NONE,
                unclearReason=found,
            )
        return Proposal(  # from the rule (BR7.1); a copy, so later versions never change it (BR2.4)
            proposalId=key,
            caseId=case.caseId,
            payer=found.payer,
            responsibleApartment=case.placeApartment if found.payer == Payer.PRIVATE_OWNER else None,
            reason=found.reason,
            source=ProposalSource.RULE,
            ruleId=found.ruleId,
            ruleVersion=found.version,
            clauseId=found.clauseId,
            quote=self._parts.building.citation(found.clauseId).clause.text,
        )

    # --- After a decision ------------------------------------------------------------------------

    def _follow_approval(self, file: CaseFile) -> None:
        proposal = file.proposal
        if proposal is None or proposal.status != ProposalStatus.APPROVED:
            return
        if file.case.state == CaseState.WAITING_FOR_DECISION:
            is_shared = proposal.payer == Payer.SHARED  # BR8.4, BR7.4, BR7.5
            file.move(CaseState.WAITING_FOR_PRICE if is_shared else CaseState.DECIDED)
        file.add_event(EventAction.APPROVED, HEAD, proposal.proposalId, proposalId=proposal.proposalId)

    def _follow_rejection(self, file: CaseFile) -> None:
        """Ends the case quietly: nobody else hears of it (BR8.3)."""
        if file.case.state != CaseState.REJECTED:
            return
        proposal = file.proposal
        if proposal and proposal.status == ProposalStatus.CURRENT:
            file.change_proposal(proposal, status=ProposalStatus.REJECTED)
        for split in [s for s in file.splits if s.status == SplitStatus.SHOWN]:
            file.change_split(split, status=SplitStatus.CANCELLED)
        about = file.case.currentProposalId
        file.add_event(EventAction.REJECTED, HEAD, about, proposalId=about)

    # --- Money -----------------------------------------------------------------------------------

    def _follow_prices(self, file: CaseFile) -> None:
        for split in file.splits:
            file.add_event(EventAction.PRICED, HEAD, split.splitId, splitId=split.splitId)
        split = file.open_split
        if split and split.status == SplitStatus.CONFIRMING:
            split = self._finish_confirmation(file, split)
        if split and split.status == SplitStatus.CONFIRMED:
            if file.case.state == CaseState.WAITING_FOR_PRICE:
                file.move(CaseState.DECIDED, confirmedSplitId=split.splitId)
            file.add_event(EventAction.CONFIRMED, HEAD, split.splitId, splitId=split.splitId)

    def _finish_confirmation(self, file: CaseFile, split: Split) -> Split:
        """Writes the missing charges, and marks the split as confirmed last (BR9.5)."""
        wanted = [
            Charge(caseId=split.caseId, apartmentNumber=number, splitId=split.splitId, amount=share)
            for number, share in split.shares
        ]
        found = self._store.find(Charge, caseId=split.caseId)
        if all(charge in wanted for charge in found):
            for charge in wanted:
                if charge not in found:
                    self._store.insert_once(charge)
            found = self._store.find(Charge, caseId=split.caseId)
        amounts = {charge.apartmentNumber: charge.amount for charge in found if charge in wanted}
        if len(found) != 10 or len(amounts) != 10 or sum(amounts.values()) != split.price:
            log_failure("confirm shares", "a saved charge differs from the shares", split.caseId)
            text = texts.charge_problem(split.caseId)
            self._to_head(file, MessageKind.CHARGE_PROBLEM, split.splitId, text)
            return split
        return file.change_split(split, status=SplitStatus.CONFIRMED)

    # --- Messages --------------------------------------------------------------------------------

    def _tell_residents(self, file: CaseFile) -> None:
        """One decision message for each case and resident (BR10.1), and nothing before it (BR10.3)."""
        if file.case.state not in (CaseState.DECIDED, CaseState.CLOSED) or file.proposal is None:
            return
        shares = dict(file.open_split.shares) if file.open_split else {}
        for resident_id in dict.fromkeys(report.residentId for report in file.reports):
            cause = f"{file.case_id}:{resident_id}"
            if self._parts.outbox.is_prepared(MessageKind.DECISION, cause):
                continue
            chat = self._parts.identity.account_of(resident_id)
            apartment = self._parts.identity.apartment_of(resident_id)
            if chat is None or apartment is None:
                log_failure("tell resident", "the resident has no linked account", file.case_id)
                continue
            citation = self._parts.building.citation(file.proposal.clauseId or "")
            text = texts.decision(file.case, file.proposal, citation, shares.get(apartment))
            about = About(cause, file.case_id, file.proposal.proposalId)
            self._parts.outbox.to_resident(MessageKind.DECISION, about, chat, text)

    def _tell_committee_head(self, file: CaseFile) -> None:
        """The message that belongs to the present state, if it was not prepared yet."""
        case_id, proposal = file.case_id, file.proposal
        if proposal is None:
            return
        key, number = proposal.proposalId, number_of(proposal.proposalId)
        match file.case.state:
            case CaseState.WAITING_FOR_DECISION:
                if not self._parts.outbox.is_prepared(MessageKind.PROPOSAL, key):
                    citation = self._parts.building.citation(proposal.clauseId) if proposal.clauseId else None
                    text, buttons = texts.proposal_message(file.case, file.origin, proposal, citation)
                    self._to_head(file, MessageKind.PROPOSAL, key, text, buttons)
            case CaseState.WAITING_FOR_PRICE:
                if not file.splits:
                    text, buttons = texts.waiting_for_price(case_id, number)
                    self._to_head(file, MessageKind.WAITING_FOR_PRICE, key, text, buttons)
                split = file.open_split
                if split and split.status == SplitStatus.SHOWN:
                    text, buttons = texts.show_shares(split)
                    self._to_head(file, MessageKind.SHOW_SHARES, split.splitId, text, buttons)
            case CaseState.DECIDED:
                text, buttons = texts.case_decided(case_id, proposal, file.open_split)
                self._to_head(file, MessageKind.CASE_DECIDED, key, text, buttons)
            case CaseState.REJECTED:
                self._to_head(file, MessageKind.CASE_REJECTED, key, texts.case_rejected(case_id))
            case CaseState.CLOSED:
                self._to_head(file, MessageKind.CASE_CLOSED, key, texts.case_closed(case_id))

    def _to_head(self, file: CaseFile, kind: MessageKind, cause: str, text: str, buttons: texts.Buttons = ()) -> None:
        about = About(cause, file.case_id, file.case.currentProposalId)
        chat = self._parts.identity.committee_head_chat
        self._parts.outbox.to_committee_head(kind, about, chat, text, buttons)


def _unclear_because(report: Report) -> UnclearReason | None:
    """Why no rule can be looked up at all (BR4.6, BR7.2)."""
    if report.readingResult == ReadingResult.UNAVAILABLE:
        return UnclearReason.MODEL_UNAVAILABLE
    if report.readingResult == ReadingResult.NOT_A_FAULT:
        return UnclearReason.NOT_A_FAULT
    if "unknown" in (report.place, report.fault):
        return UnclearReason.PLACE_OR_FAULT_UNKNOWN
    return None
