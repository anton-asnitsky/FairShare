"""Shares that the committee head changes by hand (workflow 17)."""

from dataclasses import replace

from fairshare import texts
from fairshare.case_manager.files import Answer, CaseFile, Parts
from fairshare.cost_splitter import UnreadableShares, parse_shares, split_price
from fairshare.model import (
    AwaitedKind,
    Draft,
    DraftKind,
    MessageKind,
    Split,
    SplitStatus,
    split_key,
)
from fairshare.outbox import About
from fairshare.waiting import WAITING_TIME


class ChangedShares:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        self._store = parts.store

    def begin(self, file: CaseFile, sequence: int, key: str, again: bool) -> Answer:
        """Change shares: a draft for the split that is shown, and the question."""
        draft = Draft(
            caseId=file.case_id, kind=DraftKind.SHARES, basedOn=sequence, lastKey=key, expiresAt=file.now + WAITING_TIME
        )
        if not file.allows(draft):
            return Answer.INACTIVE
        if not (again and file.draft and file.draft.lastKey == key):
            file.end_change()
            file.save_draft(draft)
        self._parts.waiting.start(self._chat, AwaitedKind.SHARES, case_id=file.case_id)
        text, buttons = texts.ask_shares(file.case_id, sequence)
        self._say(file, MessageKind.ASK_SHARES, key, text, buttons)
        return Answer.DONE

    def read(self, file: CaseFile, text: str) -> tuple[tuple[int, int], ...] | str:
        """The ten new shares, or the text that says what is wrong (BR9.8, BR9.9)."""
        split = file.split(file.draft.basedOn) if file.draft else None
        if split is None:
            raise ValueError("There is no split to change.")
        try:
            shares = {**dict(split.shares), **parse_shares(text)}
        except UnreadableShares as error:
            return texts.shares_not_read(file.case_id, error.problem, error.line)
        if sum(shares.values()) != split.price:  # the difference is shown, never filled in
            return texts.wrong_sum(file.case_id, sum(shares.values()), split.price)
        if shares == dict(split.shares):
            return texts.same_shares(file.case_id)
        return tuple(sorted(shares.items()))

    def ask_reason(self, file: CaseFile, key: str) -> None:
        """The shares are saved in the draft; the reason follows (BR9.10)."""
        if file.draft is None:
            return
        self._parts.waiting.start(self._chat, AwaitedKind.REASON, case_id=file.case_id)
        text, buttons = texts.ask_reason_for_shares(file.case_id, file.draft.basedOn)
        self._say(file, MessageKind.ASK_REASON, key, text, buttons)

    def save_typed(self, file: CaseFile, shares: tuple[tuple[int, int], ...], key: str) -> None:
        if file.draft:
            file.save_draft(replace(file.draft, shares=shares, lastKey=key, expiresAt=file.now + WAITING_TIME))

    def apply(self, file: CaseFile) -> None:
        """A decided change (step 5): the old split ends, and a new one gets the next number."""
        draft = file.draft
        old = file.split(draft.basedOn) if draft else None
        if draft is None or draft.shares is None or old is None:
            return
        sequence = draft.basedOn + 1
        if file.split(sequence) is None:
            if old.status == SplitStatus.SHOWN:
                old = file.change_split(old, status=SplitStatus.REPLACED)
            split = Split(
                splitId=split_key(file.case_id, sequence),
                caseId=file.case_id,
                sequence=sequence,
                priceKey=draft.lastKey,  # the message with the reason
                price=old.price,
                shares=draft.shares,
                exemptions=old.exemptions,
                changeReason=draft.reason,
            )
            file.splits.append(self._store.insert_once(split))

    def changed_by_hand(self, split: Split) -> set[int]:
        """The apartments whose share differs from the calculated one, to mark them (BR9.10)."""
        if split.changeReason is None:
            return set()
        calculated = split_price(split.price, self._parts.building.floor_areas(), dict(split.exemptions))
        return {apartment for apartment, share in split.shares if share != calculated[apartment]}

    @property
    def _chat(self) -> str:
        return self._parts.identity.committee_head_chat or ""

    def _say(self, file: CaseFile, kind: MessageKind, key: str, text: str, buttons: texts.Buttons) -> None:
        about = About(key, file.case_id, file.case.currentProposalId)
        self._parts.outbox.to_committee_head(kind, about, self._chat, text, buttons)
