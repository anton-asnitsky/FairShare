"""The price and the shares, before they are confirmed (workflow 7)."""

from fairshare import texts
from fairshare.case_manager.files import CaseFile, Parts
from fairshare.case_manager.recovery import Recovery
from fairshare.cost_splitter import split_price
from fairshare.model import (
    ActorRole,
    CaseState,
    EventAction,
    MessageKind,
    Split,
    SplitStatus,
    number_of,
    split_key,
)
from fairshare.outbox import About
from fairshare.record_store import DamagedData


class Prices:
    def __init__(self, parts: Parts, recovery: Recovery) -> None:
        self._parts = parts
        self._recovery = recovery

    def accepts_price(self, file: CaseFile) -> bool:
        waits = file.case.state == CaseState.WAITING_FOR_PRICE and not file.is_being_changed
        return waits and file.open_split is None

    def save_split(self, file: CaseFile, price: int, message_key: str) -> None:
        """Divides the price among the apartments that take part (BR9.2) and shows the shares."""
        exemptions = self._exemptions(file)
        shares = split_price(price, self._parts.building.floor_areas(), dict(exemptions))
        sequence = max((s.sequence for s in file.splits), default=0) + 1
        split = Split(
            splitId=split_key(file.case_id, sequence),
            caseId=file.case_id,
            sequence=sequence,
            priceKey=message_key,
            price=price,
            shares=tuple(shares.items()),
            exemptions=exemptions,
        )
        file.splits.append(self._parts.store.insert_once(split))
        self._recovery.complete(file)

    def _exemptions(self, file: CaseFile) -> tuple[tuple[int, str], ...]:
        """Only a rule can exempt apartments; without one, all ten take part (BR7.12)."""
        proposal = file.proposal
        if proposal is None:
            raise DamagedData("A case waits for a price without a proposal.")
        if proposal.ruleId is None or proposal.ruleVersion is None:
            return ()
        rule = self._parts.building.rule(proposal.ruleId, proposal.ruleVersion)
        return tuple((number, rule.exemptionReason or "") for number in rule.exemptApartments)

    def drops_changed_shares(self, file: CaseFile) -> bool:
        """A new price replaces shares that were changed by hand (BR9.12)."""
        newest = max(file.splits, key=lambda split: split.sequence, default=None)
        return newest is not None and newest.status == SplitStatus.REPLACED and newest.changeReason is not None

    # The four buttons. `again`: the press was started before, so its own change may be there already.

    def withdraw_for_new_price(self, file: CaseFile, number: int) -> bool:
        """Enter price: shares that are shown can no longer be confirmed (BR9.4)."""
        if not self._waits_for_price_of(file, number):
            return False
        if file.open_split:
            file.change_split(file.open_split, status=SplitStatus.REPLACED)
        return True

    def replace_split(self, file: CaseFile, sequence: int, again: bool) -> bool:
        """Change price."""
        return self._withdraw(file, sequence, SplitStatus.REPLACED, again)

    def cancel_question(self, file: CaseFile, number: int, message_key: str) -> bool:
        """Cancel on the price question. The question is over once shares are shown."""
        if not self._waits_for_price_of(file, number) or file.open_split:
            return False
        self._say_cancelled(file, message_key, {"proposalId": file.case.currentProposalId})
        return True

    def cancel_split(self, file: CaseFile, sequence: int, message_key: str, again: bool) -> bool:
        """Cancel on the shown shares."""
        if not self._withdraw(file, sequence, SplitStatus.CANCELLED, again):
            return False
        self._say_cancelled(file, message_key, {"splitId": split_key(file.case_id, sequence)})
        return True

    def _waits_for_price_of(self, file: CaseFile, number: int) -> bool:
        return file.case.state == CaseState.WAITING_FOR_PRICE and file.is_current(number) and not file.is_confirming

    def _withdraw(self, file: CaseFile, sequence: int, status: SplitStatus, again: bool) -> bool:
        split = file.split(sequence)
        if split is None or file.case.state != CaseState.WAITING_FOR_PRICE:
            return False
        if split.status == SplitStatus.SHOWN:
            file.change_split(split, status=status)
            return True
        is_newest = split.sequence == max(s.sequence for s in file.splits)
        return again and split.status == status and is_newest

    def _say_cancelled(self, file: CaseFile, message_key: str, links: dict[str, str | None]) -> None:
        """The case waits for a price again (BR8.12). Once for each press, as the code plan decides."""
        file.add_event(EventAction.PRICE_CANCELLED, ActorRole.COMMITTEE_HEAD, message_key, **links)
        proposal_id = file.case.currentProposalId or ""
        text, buttons = texts.waiting_for_price(file.case_id, number_of(proposal_id))
        self._parts.outbox.to_committee_head(
            MessageKind.WAITING_FOR_PRICE,
            About(message_key, file.case_id, proposal_id),
            self._parts.identity.committee_head_chat,
            text,
            buttons,
        )
