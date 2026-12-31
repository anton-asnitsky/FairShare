"""The new settings (NFR4, FR16.10, BR15.10): defaults, and a wrong or missing one named without its value."""

from decimal import Decimal

import pytest

from experiment.settings import load_experiment_settings
from fairshare.settings import SettingMissing, load_settings
from tests.u1.test_settings import COMPLETE

EXPERIMENT = {
    "OPENAI_API_KEY": "invented-openai-key",
    "FAIRSHARE_OPENAI_INPUT_PRICE": "0.25",
    "FAIRSHARE_OPENAI_OUTPUT_PRICE": "2",
}


def test_br14_6_the_search_has_defaults_so_an_older_copy_still_starts():
    search = load_settings(COMPLETE).search
    assert (search.ollama_url, search.model) == ("http://host.docker.internal:11434", "embeddinggemma")
    chosen = {"FAIRSHARE_OLLAMA_URL": "http://127.0.0.1:11434/", "FAIRSHARE_SEARCH_MODEL": "another"}
    search = load_settings({**COMPLETE, **chosen}).search
    assert (search.ollama_url, search.model) == ("http://127.0.0.1:11434", "another")


@pytest.mark.parametrize(
    "wrong",
    ["localhost:11434", "ftp://secret", "http://", "http://me:secret@pc", "http://pc/secret", "http://pc:secret"],
)
def test_nfr4_a_wrong_address_is_named_without_its_value(wrong):
    with pytest.raises(SettingMissing, match="FAIRSHARE_OLLAMA_URL") as error:
        load_settings({**COMPLETE, "FAIRSHARE_OLLAMA_URL": wrong})
    assert "secret" not in str(error.value)


def without(settings, *names):
    return {name: value for name, value in settings.items() if name not in names}


GEMINI = ("GEMINI_API_KEY", "FAIRSHARE_GEMINI_MODEL", "FAIRSHARE_GEMINI_LARGER_MODEL")
WITH_OPENAI = {**without(COMPLETE, "FAIRSHARE_AI_PROVIDER", *GEMINI), "OPENAI_API_KEY": "invented-openai-key"}


@pytest.mark.parametrize("chosen", [{}, {"FAIRSHARE_AI_PROVIDER": " "}, {"FAIRSHARE_AI_PROVIDER": "openai"}])
def test_br13_19_openai_is_the_default_and_needs_no_key_of_gemini(chosen):
    ai = load_settings({**WITH_OPENAI, **chosen}).ai
    assert (ai.provider, ai.key) == ("openai", "invented-openai-key")
    assert ai.model == ai.larger_model == "gpt-6-luna"  # the same one also suggests who pays


def test_br13_19_the_model_of_openai_is_a_setting():
    ai = load_settings({**WITH_OPENAI, "FAIRSHARE_OPENAI_MODEL": "another"}).ai
    assert (ai.model, ai.larger_model) == ("another", "another")


def test_br13_19_the_way_back_to_gemini_is_one_setting_and_its_key():
    ai = load_settings(COMPLETE).ai  # without the key of OpenAI
    assert (ai.provider, ai.key, ai.model, ai.larger_model) == ("gemini", "invented-key", "some-model", "larger-model")


@pytest.mark.parametrize(
    ("provider", "missing"), [("openai", "OPENAI_API_KEY"), ("", "OPENAI_API_KEY"), ("gemini", "GEMINI_API_KEY")]
)
def test_br13_19_a_missing_key_stops_the_start_even_if_the_other_one_is_there(provider, missing):
    both = {**COMPLETE, **WITH_OPENAI, "FAIRSHARE_AI_PROVIDER": provider, missing: ""}
    with pytest.raises(SettingMissing, match=missing) as error:
        load_settings(both)
    assert "invented" not in str(error.value)


@pytest.mark.parametrize("wrong", ["OpenAI", "claude", "openai,gemini", "invented-openai-key"])
def test_br13_19_any_other_provider_stops_the_start_and_is_named(wrong):
    with pytest.raises(SettingMissing, match="FAIRSHARE_AI_PROVIDER") as error:
        load_settings({**COMPLETE, **WITH_OPENAI, "FAIRSHARE_AI_PROVIDER": wrong})
    assert wrong not in str(error.value)


@pytest.mark.parametrize("env", [WITH_OPENAI, COMPLETE])
def test_br15_10_printed_settings_show_no_key(env):
    printed = repr(load_settings(env))
    assert "invented-openai-key" not in printed and "invented-key" not in printed


def test_br15_10_the_models_of_the_experiment_are_settings():
    settings = load_experiment_settings(EXPERIMENT)
    assert (settings.openai_model, settings.local_model) == ("gpt-6-luna", "gemma4:e4b")
    assert (settings.prices.input, settings.prices.output) == (Decimal("0.25"), Decimal("2"))
    assert "invented-openai-key" not in repr(settings)
    assert load_experiment_settings({**EXPERIMENT, "FAIRSHARE_OPENAI_MODEL": "other"}).openai_model == "other"


@pytest.mark.parametrize("name", EXPERIMENT)
def test_br15_8_br15_10_without_key_or_prices_the_experiment_has_no_settings(name):
    with pytest.raises(SettingMissing, match=name) as error:
        load_experiment_settings({**EXPERIMENT, name: " "})
    assert "invented-openai-key" not in str(error.value)


@pytest.mark.parametrize("wrong", ["0", "-1", "free", "1e3", "0.0", "1,5"])
def test_br15_8_a_price_is_a_number_above_zero(wrong):
    with pytest.raises(SettingMissing, match="FAIRSHARE_OPENAI_INPUT_PRICE"):
        load_experiment_settings({**EXPERIMENT, "FAIRSHARE_OPENAI_INPUT_PRICE": wrong})
