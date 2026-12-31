"""Approve, reject, confirm and close (workflows 6 and 8).

Each function checks the button (BR8.6), saves the one thing that makes the action count, and lets
Recovery complete the rest. It returns False if the button is no longer active.

`again` is true for a press that was started before and not finished. If its action already counts,
there is nothing left to check.
"""

from fairshare.case_manager.files import CaseFile
from fairshare.case_manager.recovery import Recovery
from fairshare.model import CaseState, ClosingNotice, Payer, ProposalStatus, SplitStatus


class Decisions:
    def __init__(self, recovery: Recovery) -> None:
        self._recovery = recovery

    def approve(self, file: CaseFile, number: int, again: bool) -> bool:
        proposal = file.proposal if file.is_current(number) else None
        if proposal is None:
            return False
        if again and proposal.status == ProposalStatus.APPROVED:
            return True
        is_open = file.case.state == CaseState.WAITING_FOR_DECISION and proposal.status == ProposalStatus.CURRENT
        if not is_open or proposal.payer == Payer.UNCLEAR:  # BR8.2, now BR8.13
            return False
        file.change_proposal(proposal, status=ProposalStatus.APPROVED)
        self._recovery.complete(file)
        return True

    def reject(self, file: CaseFile, number: int, again: bool) -> bool:
        if not file.is_current(number):
            return False
        if again and file.case.state == CaseState.REJECTED:
            return True
        waits = file.case.state in (CaseState.WAITING_FOR_DECISION, CaseState.WAITING_FOR_PRICE)
        if not waits or file.is_confirming:
            return False
        file.move(CaseState.REJECTED, closedAt=file.now)
        self._recovery.complete(file)
        return True

    def confirm(self, file: CaseFile, sequence: int, again: bool) -> bool:
        split = file.split(sequence)
        if split is None:
            return False
        if again and split.status in (SplitStatus.CONFIRMING, SplitStatus.CONFIRMED):
            return True
        if file.case.state != CaseState.WAITING_FOR_PRICE or split.status != SplitStatus.SHOWN:
            return False
        file.change_split(split, status=SplitStatus.CONFIRMING)  # from here on it cannot be undone (BR9.6)
        self._recovery.complete(file)
        return True

    def close(self, file: CaseFile, again: bool) -> bool:
        """A step of its own; no decision closes a case (BR8.7). It counts from the state on; the notice that
        is saved before it says that everyone who reported the case has to hear of it (workflow 32)."""
        if again and file.case.state == CaseState.CLOSED:
            return True
        if file.case.state != CaseState.DECIDED:
            return False
        store = file.parts.store
        if store.get(ClosingNotice, caseId=file.case_id) is None:  # an earlier press may have saved it (BR18.1)
            store.insert_once(ClosingNotice(caseId=file.case_id, dueAt=file.now))
        file.move(CaseState.CLOSED, closedAt=file.now)
        self._recovery.complete(file)
        return True
