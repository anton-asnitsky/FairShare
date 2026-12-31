"""Identity: who is writing, who is the committee head, and signing in with a code by email (workflow 12).

A code exists only in the email and in memory (BR11.13). What is stored are fingerprints, made with
a private key, so neither a code nor an address can be found by trying all of them.
"""

import hmac
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from threading import Thread

from fairshare.clock import Clock
from fairshare.logs import log_failure
from fairshare.mailer import Mailer
from fairshare.model import CodeStatus, Resident, SignInCode, TelegramLink, code_key
from fairshare.record_store import RecordStore

VALID_FOR = timedelta(minutes=10)
ATTEMPTS = 3
COUNTED_FOR = timedelta(hours=1)
EMAILS_IN_THAT_TIME = 10  # to one address, whoever asks
CODES_IN_THAT_TIME = 3

ADDRESS = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}")
CODE = re.compile(r"[0-9]{6}")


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
        """The chat of a resident. With several accounts, the one linked last (BR3.8)."""
        links = sorted(self._store.find(TelegramLink, residentId=resident_id), key=lambda link: link.linkedAt)
        return links[-1].telegramAccount if links else None

    def signed_in(self) -> tuple[str, ...]:
        """All residents with a linked account, each once (BR17.12)."""
        linked = {link.residentId for link in self._store.find(TelegramLink)}
        return tuple(sorted(r.residentId for r in self._store.find(Resident) if r.residentId in linked))

    def names(self) -> list[str]:
        """The names of all residents, only to find them in a text (BR17.6)."""
        return [resident.name for resident in self._store.find(Resident)]

    def apartment_of(self, resident_id: str) -> int | None:
        resident = self._store.get(Resident, residentId=resident_id)
        return resident.apartmentNumber if resident else None

    def resident_in(self, apartment: int) -> str | None:
        found = self._store.find(Resident, apartmentNumber=apartment)
        return found[0].residentId if found else None


# --- Addresses, codes and their fingerprints -----------------------------------------------------


def read_address(text: str) -> str | None:
    """The address, if the text is only an email address. A "+" part stays (BR3.5)."""
    address = text.strip().lower()
    return address if ADDRESS.fullmatch(address) else None


def read_code(text: str) -> str | None:
    """The digits, if the text is exactly six of them."""
    digits = text.strip()
    return digits if CODE.fullmatch(digits) else None


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


class Fingerprints:
    def __init__(self, key: str) -> None:
        self._key = key.encode()

    def of_address(self, address: str) -> str:
        return self._make("address", address)

    def of_code(self, code: str, account: str) -> str:
        return self._make("code", account, code)

    def _make(self, *parts: str) -> str:
        if not self._key:
            raise ValueError("There is no key for fingerprints.")
        return hmac.new(self._key, "\n".join(parts).encode(), "sha256").hexdigest()


# --- Signing in ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Letter:
    """A code on its way to the email. Never stored, and never shown when it is printed."""

    address: str = field(repr=False)
    code: str = field(repr=False)
    is_known: bool = field(repr=False)


def in_a_thread(work: Callable[[], object]) -> None:
    Thread(target=work, daemon=True, name="background").start()


class SignIn:
    """Every call but `send` happens inside one change of the router, so attempts cannot overtake each other."""

    def __init__(
        self,
        store: RecordStore,
        clock: Clock,
        fingerprints: Fingerprints,
        mailer: Mailer,
        make_code: Callable[[], str] = new_code,
        in_background: Callable[[Callable[[], None]], None] = in_a_thread,
    ) -> None:
        self._store = store
        self._clock = clock
        self._fingerprints = fingerprints
        self._mailer = mailer
        self._make_code = make_code
        self._in_background = in_background

    # --- An email address ------------------------------------------------------------------------

    def code_for(self, message_key: str) -> SignInCode | None:
        return self._store.get(SignInCode, codeId=code_key(message_key))

    def has_too_many(self, account: str) -> bool:
        """BR3.6. Unknown addresses count too, so the limit does not show which ones are known."""
        since = self._clock.now() - COUNTED_FOR
        recent = [code for code in self._codes_of(account) if code.issuedAt > since]
        return len(recent) >= CODES_IN_THAT_TIME

    def issue(self, message_key: str, account: str, address: str) -> Letter:
        """Saves a new code. The same work and the same saves for an unknown address (BR3.5)."""
        resident_id, code = self._resident_with(address), self._make_code()
        if self._has_enough_emails(resident_id):
            resident_id = None  # no more emails to this address for now; the reply must not show that it is known
        self._store.insert_once(
            SignInCode(
                codeId=code_key(message_key),
                telegramAccount=account,
                residentId=resident_id,
                codeFingerprint=self._fingerprints.of_code(code, account),
                issuedAt=self._clock.now(),
                status=CodeStatus.VALID,
            )
        )
        return Letter(address, code, is_known=resident_id is not None)

    def _has_enough_emails(self, resident_id: str | None) -> bool:
        """Over all accounts, so that nobody can flood a mailbox or guess with many accounts."""
        since = self._clock.now() - COUNTED_FOR
        recent = [code for code in self._store.find(SignInCode) if code.issuedAt > since]
        emails = sum(code.residentId is not None and code.residentId == resident_id for code in recent)
        return emails >= EMAILS_IN_THAT_TIME

    def cancel_earlier(self, code: SignInCode) -> None:
        """Only the newest code counts from its save on; this also shows it on the older ones (BR3.7)."""
        codes = self._codes_of(code.telegramAccount)
        for earlier in codes[: codes.index(code)]:
            if earlier.status == CodeStatus.VALID:
                self._store.update(replace(earlier, status=CodeStatus.CANCELLED))

    def send(self, letter: Letter) -> None:
        """Returns at once, for unknown addresses in the same way, so the reply takes equally long."""
        self._in_background(lambda: self._deliver(letter))

    def _deliver(self, letter: Letter) -> None:
        if not letter.is_known:
            return
        try:
            self._mailer.send_code(letter.address, letter.code)  # it logs its failures itself
        except Exception as error:  # noqa: BLE001  nobody is left to catch it in the background
            log_failure("send code", error)

    def _resident_with(self, address: str) -> str | None:
        """Compares with every resident, so that the time does not show whether one was found."""
        wanted, found = self._fingerprints.of_address(address), None
        for resident in self._store.find(Resident):
            if hmac.compare_digest(resident.emailFingerprint or "", wanted):
                found = resident.residentId
        return found

    # --- Six digits ------------------------------------------------------------------------------

    def is_right(self, account: str, digits: str, received_at: datetime) -> bool:
        """BR3.7, for the newest code of this account."""
        code = self._newest(account)
        if code is None:
            return False
        same = hmac.compare_digest(code.codeFingerprint, self._fingerprints.of_code(digits, account))
        in_time = received_at - code.issuedAt <= VALID_FOR
        return same and in_time and code.status == CodeStatus.VALID and code.residentId is not None

    def count_wrong(self, account: str) -> None:
        code = self._newest(account)
        if code and code.status == CodeStatus.VALID:
            attempts = code.attempts + 1
            status = CodeStatus.BLOCKED if attempts >= ATTEMPTS else CodeStatus.VALID
            self._store.update(replace(code, attempts=attempts, status=status))

    def link(self, account: str) -> None:
        """After a right code: from here on the sign-in counts (BR3.8)."""
        code = self._newest(account)
        if code and code.residentId:
            now = self._clock.now()
            self._store.insert_once(TelegramLink(telegramAccount=account, residentId=code.residentId, linkedAt=now))

    def use(self, account: str) -> None:
        code = self._newest(account)
        if code:
            self._store.update(replace(code, status=CodeStatus.USED))

    def _codes_of(self, account: str) -> list[SignInCode]:
        return self._store.find(SignInCode, telegramAccount=account)

    def _newest(self, account: str) -> SignInCode | None:
        codes = self._codes_of(account)
        return codes[-1] if codes else None
