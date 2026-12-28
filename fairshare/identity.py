"""Identity: who is writing, and who is the committee head."""

from fairshare.model import Resident, TelegramLink
from fairshare.record_store import RecordStore


class Identity:
    def __init__(self, store: RecordStore, committee_head: str) -> None:
        self._store = store
        self._committee_head = committee_head

    @property
    def committee_head_chat(self) -> str | None:
        """The private chat of the committee head; it has the same number as the account."""
        return self._committee_head or None

    def is_committee_head(self, account: str) -> bool:
        """Asked again for every action (BR8.5). Without the setting nobody is."""
        return bool(self._committee_head) and account == self._committee_head

    def resident_of(self, account: str) -> str | None:
        link = self._store.get(TelegramLink, telegramAccount=account)
        return link.residentId if link else None

    def account_of(self, resident_id: str) -> str | None:
        """The chat of a resident. With several accounts, the one linked first."""
        links = sorted(self._store.find(TelegramLink, residentId=resident_id), key=lambda link: link.linkedAt)
        return links[0].telegramAccount if links else None

    def apartment_of(self, resident_id: str) -> int | None:
        resident = self._store.get(Resident, residentId=resident_id)
        return resident.apartmentNumber if resident else None
