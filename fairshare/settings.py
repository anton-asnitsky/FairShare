"""Settings from the environment. A missing one is named, never shown (BR11.9)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


class SettingMissing(Exception):
    """A required setting has no value."""


@dataclass(frozen=True)
class StoreSettings:
    nocodb_url: str
    nocodb_email: str = field(repr=False)
    nocodb_password: str = field(repr=False)
    base: str
    data_dir: Path


@dataclass(frozen=True)
class Settings:
    stores: StoreSettings
    secret: str = field(repr=False)
    committee_head: str = field(repr=False)  # empty: nobody may act on a case (BR8.5)
    gemini_key: str = field(repr=False)
    gemini_model: str


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise SettingMissing(f"The setting {name} is missing.")
    return value


def load_store_settings(env: Mapping[str, str]) -> StoreSettings:
    return StoreSettings(
        nocodb_url=_required(env, "FAIRSHARE_NOCODB_URL").rstrip("/"),
        nocodb_email=_required(env, "FAIRSHARE_NOCODB_EMAIL"),
        nocodb_password=_required(env, "FAIRSHARE_NOCODB_PASSWORD"),
        base=_required(env, "FAIRSHARE_BASE"),
        data_dir=Path(_required(env, "FAIRSHARE_DATA_DIR")),
    )


def load_settings(env: Mapping[str, str]) -> Settings:
    return Settings(
        stores=load_store_settings(env),
        secret=_required(env, "FAIRSHARE_SECRET"),
        committee_head=env.get("COMMITTEE_HEAD_TELEGRAM_ID", "").strip(),
        gemini_key=_required(env, "GEMINI_API_KEY"),
        gemini_model=_required(env, "FAIRSHARE_GEMINI_MODEL"),
    )
