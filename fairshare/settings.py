"""Settings from the environment. A missing one is named, never shown (BR11.9)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

OLLAMA_URL = "http://host.docker.internal:11434"  # Ollama on this PC, as a container sees it
SEARCH_MODEL = "embeddinggemma"
OPENAI_MODEL = "gpt-6-luna"


class AiProvider(StrEnum):
    OPENAI = "openai"  # the default
    GEMINI = "gemini"  # the way back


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
class SearchSettings:
    """The model on this PC that turns clauses and questions into numbers. FairShare also starts without it (BR14.6)."""

    ollama_url: str
    model: str


@dataclass(frozen=True)
class AiSettings:
    """The provider of the everyday model, with its key. Only a person changes it, never the program (BR13.19)."""

    provider: str
    key: str = field(repr=False)
    model: str
    larger_model: str  # asked only when no rule can be used (BR7.6); with OpenAI it is the same one


@dataclass(frozen=True)
class Settings:
    stores: StoreSettings
    secret: str = field(repr=False)
    committee_head: str = field(repr=False)  # empty: nobody may act on a case (BR8.5)
    ai: AiSettings
    fingerprint_key: str = field(repr=False)  # without it an address or a code cannot be guessed (BR11.13)
    first_case_number: int  # above every case number that this bot has used before (BR11.16)
    google: GoogleSettings
    search: SearchSettings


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


def _address(env: Mapping[str, str], name: str, default: str) -> str:
    """The address of a program on this PC. A wrong one is named without its value."""
    value = (_optional(env, name) or default).rstrip("/")
    try:
        parts = urlsplit(value)
        fits = parts.scheme in ("http", "https") and bool(parts.hostname) and parts.port != 0
    except ValueError:
        fits = False
    if not fits or parts.username or parts.path or parts.query or parts.fragment:
        raise SettingMissing(f"The setting {name} is not an address such as {OLLAMA_URL}.")
    return value


def load_search_settings(env: Mapping[str, str]) -> SearchSettings:
    return SearchSettings(
        ollama_url=_address(env, "FAIRSHARE_OLLAMA_URL", OLLAMA_URL),
        model=_optional(env, "FAIRSHARE_SEARCH_MODEL") or SEARCH_MODEL,
    )


def load_ai_settings(env: Mapping[str, str]) -> AiSettings:
    """Only the key of the chosen provider is needed (BR13.19)."""
    provider = _optional(env, "FAIRSHARE_AI_PROVIDER") or AiProvider.OPENAI
    if provider == AiProvider.OPENAI:
        model = _optional(env, "FAIRSHARE_OPENAI_MODEL") or OPENAI_MODEL
        return AiSettings(AiProvider.OPENAI, _required(env, "OPENAI_API_KEY"), model, model)
    if provider == AiProvider.GEMINI:
        return AiSettings(
            AiProvider.GEMINI,
            _required(env, "GEMINI_API_KEY"),
            _required(env, "FAIRSHARE_GEMINI_MODEL"),
            _required(env, "FAIRSHARE_GEMINI_LARGER_MODEL"),
        )
    raise SettingMissing("The setting FAIRSHARE_AI_PROVIDER is not openai or gemini.")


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
        ai=load_ai_settings(env),
        fingerprint_key=_required(env, "FAIRSHARE_FINGERPRINT_KEY"),
        first_case_number=_positive_number(env, "FAIRSHARE_FIRST_CASE_NUMBER"),
        google=GoogleSettings(
            client_id=_optional(env, "GMAIL_CLIENT_ID"),
            client_secret=_optional(env, "GMAIL_CLIENT_SECRET"),
            signin_file=Path(signin_file) if signin_file else None,
        ),
        search=load_search_settings(env),
    )
