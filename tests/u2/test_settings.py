"""Settings of piece 2: BR11.16, BR11.14, NFR4. A missing one is named, never shown."""

from pathlib import Path

import pytest

from fairshare.settings import SettingMissing, load_address_settings, load_google_settings, load_settings
from tests.u1.test_settings import COMPLETE

GOOGLE = ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "FAIRSHARE_GOOGLE_SIGNIN_FILE")
ADDRESSES = {"FAIRSHARE_FINGERPRINT_KEY": "invented-fingerprint-key", "FAIRSHARE_ADDRESSES_FILE": "/private/a.json"}


def test_br11_16_the_first_case_number_is_a_setting():
    assert load_settings({**COMPLETE, "FAIRSHARE_FIRST_CASE_NUMBER": "200"}).first_case_number == 200


@pytest.mark.parametrize("wrong", ["0", "-1", "1.5", "two", "²", "1234567890"])
def test_br11_16_a_wrong_first_case_number_is_named_without_its_value(wrong):
    with pytest.raises(SettingMissing) as error:
        load_settings({**COMPLETE, "FAIRSHARE_FIRST_CASE_NUMBER": wrong})
    assert str(error.value) == "The setting FAIRSHARE_FIRST_CASE_NUMBER is not a whole number from 1 to 999999999."


def test_br7_6_the_larger_model_has_its_own_setting():
    settings = load_settings(COMPLETE)
    assert (settings.gemini_model, settings.larger_model) == ("some-model", "larger-model")


@pytest.mark.parametrize("left_out", GOOGLE)
def test_br11_14_fairshare_starts_without_google(left_out):
    assert load_settings(COMPLETE).google.complete
    without = load_settings({**COMPLETE, left_out: " "}).google
    assert not without.complete


@pytest.mark.parametrize("left_out", GOOGLE)
def test_br11_14_the_sign_in_at_google_names_a_missing_setting_without_any_value(left_out):
    assert load_google_settings(COMPLETE) == load_settings(COMPLETE).google
    with pytest.raises(SettingMissing) as error:
        load_google_settings({**COMPLETE, left_out: " "})
    assert str(error.value) == f"The setting {left_out} is missing."


def test_br3_10_loading_addresses_needs_the_key_and_the_file():
    settings = load_address_settings(ADDRESSES)
    assert settings.file == Path("/private/a.json")
    for name in ADDRESSES:
        with pytest.raises(SettingMissing, match=name):
            load_address_settings({**ADDRESSES, name: ""})


def test_nfr4_printed_settings_of_piece_2_show_no_secret():
    printed = repr(load_settings(COMPLETE)) + repr(load_address_settings(ADDRESSES))
    for name in ("FAIRSHARE_FINGERPRINT_KEY", "GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET"):
        assert COMPLETE[name] not in printed
