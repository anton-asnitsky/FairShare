"""Settings of the experiment. It needs the key of OpenAI, as the bot does; nothing else gets it (BR15.10)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from fairshare.settings import OPENAI_MODEL, SearchSettings, SettingMissing, load_search_settings

LOCAL_MODEL = "gemma4:e4b"
PRICE = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,6})?")


@dataclass(frozen=True)
class Prices:
    """Dollars for a million tokens."""

    input: Decimal
    output: Decimal


@dataclass(frozen=True)
class ExperimentSettings:
    search: SearchSettings
    local_model: str
    openai_model: str
    openai_key: str = field(repr=False)
    prices: Prices


def load_experiment_settings(env: Mapping[str, str]) -> ExperimentSettings:
    """A missing one is named, never shown. No price is guessed: the limit of $2 would mean nothing (BR15.8)."""
    return ExperimentSettings(
        search=load_search_settings(env),
        local_model=env.get("FAIRSHARE_LOCAL_MODEL", "").strip() or LOCAL_MODEL,
        openai_model=env.get("FAIRSHARE_OPENAI_MODEL", "").strip() or OPENAI_MODEL,
        openai_key=_required(env, "OPENAI_API_KEY"),
        prices=Prices(_price(env, "FAIRSHARE_OPENAI_INPUT_PRICE"), _price(env, "FAIRSHARE_OPENAI_OUTPUT_PRICE")),
    )


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise SettingMissing(f"The setting {name} is missing.")
    return value


def _price(env: Mapping[str, str], name: str) -> Decimal:
    value = _required(env, name)
    if not PRICE.fullmatch(value) or Decimal(value) == 0:
        raise SettingMissing(f"The setting {name} is not a price in dollars for a million tokens, such as 0.25.")
    return Decimal(value)
