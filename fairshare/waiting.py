"""Waiting for a text: an awaited place, price, reason, shares or notice, and the change that waits with it."""

from datetime import timedelta

from fairshare.clock import Clock
from fairshare.model import AwaitedInput, AwaitedKind, Draft
from fairshare.record_store import RecordStore

WAITING_TIME = timedelta(minutes=30)
FROM_HEAD = (AwaitedKind.PRICE, AwaitedKind.REASON, AwaitedKind.SHARES, AwaitedKind.NOTICE_TEXT)
FOR_A_CHANGE = (AwaitedKind.REASON, AwaitedKind.SHARES)


class Waiting:
    def __init__(self, store: RecordStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    def awaited(self, account: str, kind: AwaitedKind) -> AwaitedInput | None:
        return self._store.get(AwaitedInput, telegramAccount=account, kind=kind)

    def start(self, account: str, kind: AwaitedKind, case_id: int | None = None, report_id: str | None = None) -> None:
        """Waits for one value. The committee head is asked for one at a time: an earlier awaited price,
        reason, shares or notice ends, also of another case, and its change with it (BR8.9, BR8.21, BR17.9)."""
        if kind in FROM_HEAD:
            for other in FROM_HEAD:
                earlier = self.awaited(account, other)
                if earlier is None or (other == kind and earlier.caseId == case_id):
                    continue
                # A reason after shares belongs to the same change; a notice never does.
                if other in FOR_A_CHANGE and (earlier.caseId != case_id or kind == AwaitedKind.NOTICE_TEXT):
                    self.end_change(earlier.caseId or 0)
                self._store.remove(earlier)
        now = self._clock.now()
        value = AwaitedInput(
            telegramAccount=account,
            kind=kind,
            caseId=case_id,
            reportId=report_id,
            askedAt=now,
            expiresAt=now + WAITING_TIME,
        )
        if self.awaited(account, kind):
            self._store.update(value)
        else:
            self._store.insert_once(value)

    def end(self, kind: AwaitedKind, case_id: int | None = None, report_id: str | None = None) -> None:
        for awaited in self._store.find(AwaitedInput, kind=kind):
            if (awaited.caseId, awaited.reportId) == (case_id, report_id):
                self._store.remove(awaited)

    def is_asked_for_a_change(self, case_id: int) -> bool:
        """The committee head was asked for the reason or the shares of this case."""
        now = self._clock.now()
        found = [awaited for kind in FOR_A_CHANGE for awaited in self._store.find(AwaitedInput, kind=kind)]
        return any(awaited.caseId == case_id and now <= awaited.expiresAt for awaited in found)

    # --- Changes that have begun -----------------------------------------------------------------

    def draft(self, case_id: int) -> Draft | None:
        return self._store.get(Draft, caseId=case_id)

    def end_change(self, case_id: int) -> None:
        """Ends a change that does not count yet, with its awaited value. A decided one is always
        completed (BR11.15); only its awaited value ends."""
        for kind in FOR_A_CHANGE:
            self.end(kind, case_id=case_id)
        draft = self.draft(case_id)
        if draft and draft.decidedAt is None:
            self._store.remove(draft)
