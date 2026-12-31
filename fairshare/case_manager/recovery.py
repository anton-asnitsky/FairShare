"""Completing a case: every step that follows from what is already saved (workflows 6 to 9, 15 to 17, 32).

An action saves one thing that makes it count, for example "this proposal is approved". Everything
that follows is done here, each step only if its result is missing. So the normal way, a repeated
message and the work after a crash are the same code, and none of them can add anything twice.

Only one thing is left to Progress, because it can need the AI model: finding the payer of a new
case or of a decided correction.
"""

from dataclasses import replace

from fairshare import texts
from fairshare.case_manager.emergencies import Emergencies
from fairshare.case_manager.files import CaseFile, Parts
from fairshare.case_manager.joining import Joining
from fairshare.case_manager.own_cases import OwnCases
from fairshare.case_manager.proposals import Proposals
from fairshare.case_manager.shares import ChangedShares
from fairshare.logs import log_failure
from fairshare.model import (
    NOT_SENT,
    ActorRole,
    AwaitedKind,
    CaseState,
    Charge,
    ClosingNotice,
    DraftKind,
    EventAction,
    MessageKind,
    Notice,
    NoticeStatus,
    Payer,
    ProposalStatus,
    Split,
    SplitStatus,
    number_of,
)
from fairshare.outbox import About

HEAD = ActorRole.COMMITTEE_HEAD


class Recovery:
    def __init__(
        self,
        parts: Parts,
        emergencies: Emergencies,
        joining: Joining,
        proposals: Proposals,
        shares: ChangedShares,
        own_cases: OwnCases,
    ) -> None:
        self._parts = parts
        self._store = parts.store
        self._emergencies = emergencies
        self._joining = joining
        self._proposals = proposals
        self._shares = shares
        self._own_cases = own_cases

    def complete(self, file: CaseFile) -> None:
        if file.case.state == CaseState.JOINED:
            self._joining.finish(file)
            self._end_unsent_notice(file)
            return
        self._emergencies.complete(file)
        self._joining.follow_links(file)
        if file.is_being_changed:
            self._shares.apply(file)
        self._follow_proposal(file)
        self._follow_approval(file)
        self._follow_rejection(file)
        self._follow_prices(file)
        if file.case.state == CaseState.CLOSED:
            file.add_event(EventAction.CLOSED, HEAD)
        self._tell_residents(file)
        closing = self._tell_of_closing(file)
        self._tell_committee_head(file)
        if closing:
            self._store.update(replace(closing, finishedAt=file.now))
        if file.case.state in (CaseState.CLOSED, CaseState.REJECTED):
            self._end_unsent_notice(file)
        if self._is_applied(file):
            self._parts.waiting.end_change(file.case_id)
            file.remove_draft()

    def _is_applied(self, file: CaseFile) -> bool:
        """The decided change of this case has its result."""
        draft = file.draft
        if draft is None or draft.decidedAt is None:
            return False
        if draft.kind == DraftKind.SHARES:
            return file.split(draft.basedOn + 1) is not None
        return file.is_current(draft.basedOn + 1) and file.proposal is not None

    # --- Proposals and decisions -----------------------------------------------------------------

    def _follow_proposal(self, file: CaseFile) -> None:
        if file.case.currentProposalId is None and file.proposals:
            file.change_case(currentProposalId=file.proposals[0].proposalId)
        if file.proposal is None:
            return  # Progress finds the payer
        if self._is_applied(file) and file.draft and file.draft.kind == DraftKind.CORRECTION:  # BR8.19
            self._end_money(file)
        about = file.proposal.proposalId
        file.add_event(EventAction.PROPOSED, ActorRole.SYSTEM, about, proposalId=about)

    def _end_money(self, file: CaseFile) -> None:
        for split in [s for s in file.splits if s.status == SplitStatus.SHOWN]:
            file.change_split(split, status=SplitStatus.CANCELLED)
        self._parts.waiting.end(AwaitedKind.PRICE, case_id=file.case_id)

    def _follow_approval(self, file: CaseFile) -> None:
        proposal = file.proposal
        if proposal is None or proposal.status != ProposalStatus.APPROVED or file.is_being_changed:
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
        self._end_money(file)
        file.end_change()
        about = file.case.currentProposalId
        file.add_event(EventAction.REJECTED, HEAD, about, proposalId=about)

    # --- Money -----------------------------------------------------------------------------------

    def _follow_prices(self, file: CaseFile) -> None:
        for split in file.splits:
            file.add_event(EventAction.PRICED, HEAD, split.splitId, splitId=split.splitId, reason=split.changeReason)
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
        """One decision message for each case and resident (BR10.1, now BR10.5), and nothing before
        it (BR10.3). Who reported after the decision gets none (BR6.3)."""
        proposal, split = file.proposal, file.open_split
        if file.case.state not in (CaseState.DECIDED, CaseState.CLOSED) or proposal is None:
            return
        shares = dict(split.shares) if split else {}
        for resident_id in self._reported_in_time(file):
            cause = f"{file.case_id}:{resident_id}"
            if self._parts.outbox.is_prepared(MessageKind.DECISION, cause):
                continue
            chat = self._parts.identity.account_of(resident_id)
            apartment = self._parts.identity.apartment_of(resident_id)
            if chat is None or apartment is None:
                log_failure("tell resident", "the resident has no linked account", file.case_id)
                continue
            citation = self._parts.building.citation(proposal.clauseId) if proposal.clauseId else None
            by_hand = split is not None and split.changeReason is not None
            text = texts.decision(file.case, proposal, citation, shares.get(apartment), by_hand)
            about = About(cause, file.case_id, proposal.proposalId)
            self._parts.outbox.to_resident(MessageKind.DECISION, about, chat, text)

    def _tell_of_closing(self, file: CaseFile) -> ClosingNotice | None:
        """One closing message for everyone with a report on the case, also for who joined late (BR18.1, BR18.2).
        Gives what is left to be marked as finished. A case that was closed before stays silent (BR18.4)."""
        closing = self._store.get(ClosingNotice, caseId=file.case_id) if file.case.state == CaseState.CLOSED else None
        if closing is None or closing.finishedAt is not None:
            return None
        count = 0
        for resident_id in dict.fromkeys(report.residentId for report in file.reports):
            count += self._prepare_closing(file, resident_id)
        file.add_event(EventAction.CLOSING_SENT, HEAD, reason=texts.notice_history(count))
        return closing

    def _prepare_closing(self, file: CaseFile, resident_id: str) -> bool:
        """The shares come from the recorded charges only; nothing is charged here (BR18.5)."""
        cause = f"{file.case_id}:{resident_id}"
        if self._parts.outbox.is_prepared(MessageKind.CLOSING, cause):
            return True
        chat = self._parts.identity.account_of(resident_id)
        apartment = self._parts.identity.apartment_of(resident_id)
        if chat is None or apartment is None:
            log_failure("tell resident", "the resident has no linked account", file.case_id)
            return False
        own = self._own_cases.with_details(file.case, apartment)
        if own.decided is None:
            log_failure("tell resident", "a closed case has no decision", file.case_id)
            return False
        text = texts.closing(file.case, own.decided, own.citation, own.share, own.all_take_part, apartment)
        self._parts.outbox.to_resident(MessageKind.CLOSING, About(cause, file.case_id), chat, text)
        return True

    def _end_unsent_notice(self, file: CaseFile) -> None:
        """Nobody can send a notice about a case that has ended; one that is being sent goes on (BR17.17)."""
        for notice in self._store.find(Notice, caseId=file.case_id):
            if notice.status in NOT_SENT:
                self._store.update(notice.moved(NoticeStatus.ENDED))

    def _reported_in_time(self, file: CaseFile) -> list[str]:
        """The residents whose report was on the case before the decision, by the order of the history."""
        split = file.open_split
        if split:
            decided = file.event_id(EventAction.CONFIRMED, split.splitId)
        else:
            decided = file.event_id(EventAction.APPROVED, file.case.currentProposalId)
        history = list(file.events)
        before = set(history[: history.index(decided)]) if decided in history else set()
        residents = []
        for report in file.reports:
            opened = file.opened_with(report)
            joined = file.event_id(EventAction.JOINED, report.reportId)
            if (file.event_id(EventAction.REPORTED) if opened else joined) in before:
                residents.append(report.residentId)
        return list(dict.fromkeys(residents))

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
                    notes = self._proposals.lines(file, proposal)
                    text, buttons = texts.proposal_message(file.case, file.origin, proposal, citation, notes)
                    self._to_head(file, MessageKind.PROPOSAL, key, text, buttons)
            case CaseState.WAITING_FOR_PRICE:
                split = file.open_split
                if split is None:  # once for each proposal; after a cancelled price the press itself asks again
                    text, buttons = texts.waiting_for_price(case_id, number)
                    self._to_head(file, MessageKind.WAITING_FOR_PRICE, key, text, buttons)
                elif split.status == SplitStatus.SHOWN:
                    text, buttons = texts.show_shares(split, self._shares.changed_by_hand(split))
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
