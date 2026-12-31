"""Settings: BR11.9 (each copy has its own settings; a missing one is named, without a value)."""

import pytest

from fairshare.settings import SettingMissing, load_settings

COMPLETE = {
    "FAIRSHARE_SECRET": "invented-secret",
    "COMMITTEE_HEAD_TELEGRAM_ID": "111",
    "FAIRSHARE_NOCODB_URL": "http://tables/",
    "FAIRSHARE_NOCODB_EMAIL": "tester@fairshare.example",
    "FAIRSHARE_NOCODB_PASSWORD": "invented-password",
    "FAIRSHARE_BASE": "Copy A",
    "FAIRSHARE_DATA_DIR": "/data",
    "FAIRSHARE_AI_PROVIDER": "gemini",
    "GEMINI_API_KEY": "invented-key",
    "FAIRSHARE_GEMINI_MODEL": "some-model",
    "FAIRSHARE_GEMINI_LARGER_MODEL": "larger-model",
    "FAIRSHARE_FINGERPRINT_KEY": "invented-fingerprint-key",
    "FAIRSHARE_FIRST_CASE_NUMBER": "101",
    "GMAIL_CLIENT_ID": "invented-client-id",
    "GMAIL_CLIENT_SECRET": "invented-client-secret",
    "FAIRSHARE_GOOGLE_SIGNIN_FILE": "/data/signin.json",
}
OPTIONAL = {
    "COMMITTEE_HEAD_TELEGRAM_ID",
    "FAIRSHARE_AI_PROVIDER",
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "FAIRSHARE_GOOGLE_SIGNIN_FILE",
}


def test_br11_9_every_copy_reads_its_own_settings():
    settings = load_settings(COMPLETE)
    assert settings.stores.base == "Copy A"
    assert settings.stores.nocodb_url == "http://tables"
    assert settings.committee_head == "111"


@pytest.mark.parametrize("name", [n for n in COMPLETE if n not in OPTIONAL])
def test_br11_9_a_missing_setting_is_named_without_any_value(name):
    with pytest.raises(SettingMissing) as error:
        load_settings({**COMPLETE, name: "  "})
    assert name in str(error.value)
    assert not any(value in str(error.value) for value in COMPLETE.values())


def test_br8_5_the_committee_head_may_be_missing():
    assert load_settings({**COMPLETE, "COMMITTEE_HEAD_TELEGRAM_ID": ""}).committee_head == ""


def test_br11_8_printed_settings_show_no_secret():
    printed = repr(load_settings(COMPLETE))
    for name in ("FAIRSHARE_SECRET", "GEMINI_API_KEY", "FAIRSHARE_NOCODB_PASSWORD"):
        assert COMPLETE[name] not in printed
