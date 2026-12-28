"""Settings from the environment. A missing one is named, never shown (BR11.9)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


class SettingMissing(Exception):
    """A required setting has no value, or one that cannot be used."""


@dataclass(frozen=True)
class StoreSettings:
    nocodb_url: str
    nocodb_email: str = field(repr=False)
    nocodb_password: str = field(repr=False)
    base: str
    data_dir: Path


@dataclass(frozen=True)
class GoogleSettings:
    """For the emails with sign-in codes. Without them FairShare runs, but nobody new can sign in."""

    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)
    signin_file: Path | None  # the saved sign-in of the script; it lies outside Git (BR11.14)

    @property
    def complete(self) -> bool:
        return bool(self.client_id and self.client_secret and self.signin_file)


@dataclass(frozen=True)
class AddressSettings:
    """What loading the residents' addresses needs (BR3.10)."""

    fingerprint_key: str = field(repr=False)
    file: Path


@dataclass(frozen=True)
class Settings:
    stores: StoreSettings
    secret: str = field(repr=False)
    committee_head: str = field(repr=False)  # empty: nobody may act on a case (BR8.5)
    gemini_key: str = field(repr=False)
    gemini_model: str
    larger_model: str  # asked only when no rule can be used (BR7.6)
    fingerprint_key: str = field(repr=False)  # without it an address or a code cannot be guessed (BR11.13)
    first_case_number: int  # above every case number that this bot has used before (BR11.16)
    google: GoogleSettings


def _optional(env: Mapping[str, str], name: str) -> str:
    return env.get(name, "").strip()


def _required(env: Mapping[str, str], name: str) -> str:
    value = _optional(env, name)
    if not value:
        raise SettingMissing(f"The setting {name} is missing.")
    return value


def _positive_number(env: Mapping[str, str], name: str) -> int:
    value = _required(env, name)
    if not (value.isascii() and value.isdigit() and len(value) <= 9 and int(value) >= 1):
        raise SettingMissing(f"The setting {name} is not a whole number from 1 to 999999999.")
    return int(value)


def load_store_settings(env: Mapping[str, str]) -> StoreSettings:
    return StoreSettings(
        nocodb_url=_required(env, "FAIRSHARE_NOCODB_URL").rstrip("/"),
        nocodb_email=_required(env, "FAIRSHARE_NOCODB_EMAIL"),
        nocodb_password=_required(env, "FAIRSHARE_NOCODB_PASSWORD"),
        base=_required(env, "FAIRSHARE_BASE"),
        data_dir=Path(_required(env, "FAIRSHARE_DATA_DIR")),
    )


def load_address_settings(env: Mapping[str, str]) -> AddressSettings:
    return AddressSettings(
        fingerprint_key=_required(env, "FAIRSHARE_FINGERPRINT_KEY"),
        file=Path(_required(env, "FAIRSHARE_ADDRESSES_FILE")),
    )


def load_google_settings(env: Mapping[str, str]) -> GoogleSettings:
    """For the sign-in at Google, which cannot work without them."""
    return GoogleSettings(
        client_id=_required(env, "GMAIL_CLIENT_ID"),
        client_secret=_required(env, "GMAIL_CLIENT_SECRET"),
        signin_file=Path(_required(env, "FAIRSHARE_GOOGLE_SIGNIN_FILE")),
    )


def load_settings(env: Mapping[str, str]) -> Settings:
    signin_file = _optional(env, "FAIRSHARE_GOOGLE_SIGNIN_FILE")
    return Settings(
        stores=load_store_settings(env),
        secret=_required(env, "FAIRSHARE_SECRET"),
        committee_head=_optional(env, "COMMITTEE_HEAD_TELEGRAM_ID"),
        gemini_key=_required(env, "GEMINI_API_KEY"),
        gemini_model=_required(env, "FAIRSHARE_GEMINI_MODEL"),
        larger_model=_required(env, "FAIRSHARE_GEMINI_LARGER_MODEL"),
        fingerprint_key=_required(env, "FAIRSHARE_FINGERPRINT_KEY"),
        first_case_number=_positive_number(env, "FAIRSHARE_FIRST_CASE_NUMBER"),
        google=GoogleSettings(
            client_id=_optional(env, "GMAIL_CLIENT_ID"),
            client_secret=_optional(env, "GMAIL_CLIENT_SECRET"),
            signin_file=Path(signin_file) if signin_file else None,
        ),
    )
