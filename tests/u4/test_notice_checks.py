"""The checks of the words of a notice, and what the model is asked (step 7)."""

import json
from time import monotonic, sleep

import httpx
import pytest

from fairshare import ai_assistant, texts
from fairshare.ai_assistant import (
    DRAFT_FIRST_TRY,
    DRAFT_TIME_LIMIT,
    NOTICE_FAULTS,
    NOTICE_PLACES,
    AiAssistant,
)
from fairshare.ai_provider import open_model
from fairshare.model import Fault, Place
from fairshare.notice_checks import REFUSED_WORDS, draft_problem, warnings_for
from fairshare.settings import AiSettings

NAMES = ("Ben Sample", "Iris Mockup", "Dan Placeholder")
GOOD = "There is a leak in the roof. The committee has decided how to go on."


# --- The words of a draft (BR17.6) ---------------------------------------------------------------


@pytest.mark.parametrize(
    "words",
    [
        GOOD,
        "A contractor will look at it.",  # not "contract"
        "This is a sample of the new paint, and the irises are in the garden.",
        "There are pests in one of the apartments.",
        "The apartments on the upper floors may hear noise.",
        "Please be careful in the apartment building. One of us will tell you more.",
        "Thank you for your patience.\nThe sharing of tools goes on.",
        "x" * 1000,
    ],
)
def test_br17_6_a_harmless_draft_passes(words):
    assert draft_problem(words, NAMES) is None


@pytest.mark.parametrize(
    ("words", "why"),
    [
        ("", "empty"),
        (" \n ", "empty"),
        ("x" * 1001, "long"),
        ("\U0001f600" * 501, "long"),  # each counts as two, as Telegram counts
        ("It ends on the 5th.", "digit"),
        ("It costs ٣٠٠.", "digit"),
        ("Apartment ⑨ is wet.", "digit"),
        ("Half is ½.", "digit"),
        ("It is three hundred shekels.", "money"),
        ("Bring NIS.", "money"),
        ("Bring some €.", "money"),
        ("Write to committee@mail.example", "@ sign"),
        ("See https://evil.example/x", "link"),
        ("See www.evil", "link"),
        ("See evil.example for more", "link"),
        ("Apartment nine is wet.", "apartment"),
        ("Look at apartment number nine.", "apartment"),
        ("Flat no. nine is wet.", "apartment"),
        ("The ninth apartment is wet.", "apartment"),
        ("Nine apartments are wet.", "apartment"),
        ("Thank Ben for this.", "resident"),
        ("Iris, please open the door.", "resident"),
        ("Mr Placeholder knows more.", "resident"),
        ("The owner is responsible.", "who pays"),
        ("Everyone PAYS.", "who pays"),
        ("The con\u200btract covers it.", "who pays"),  # a sign that nobody sees
        ("We are paying for the repair and residents will be billed.", "who pays"),
        ("The fee is five hundred, from the building fund and the insurance.", "who pays"),
        ("The tenant upstairs is responsible for the expense.", "who pays"),
        ("Residents must reimburse the money.", "who pays"),
    ],
)
def test_br17_6_fr13_7_nfr20_a_risky_draft_is_refused(words, why):
    problem = draft_problem(words, NAMES)
    assert problem is not None and why in problem
    assert not words.strip() or words not in problem  # the reason goes into the log, the words never do


@pytest.mark.parametrize("word", REFUSED_WORDS)
def test_br17_6_every_word_of_the_list_is_refused_as_a_whole_word_only(word):
    assert draft_problem(f"About the {word}.", NAMES) == "it has a word about who pays"
    assert draft_problem(f"About the {word.upper()}!", NAMES) is not None
    assert draft_problem(f"About the {word}xy.", NAMES) is None


def test_br17_6_the_list_is_the_one_of_the_design():
    assert len(REFUSED_WORDS) == len(set(REFUSED_WORDS)) == 49


# --- Warnings for an own text (BR17.15) ----------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Apartment 9 is wet",
        "the leak in APARTMENT nine",
        "apartment no. 12",
        "the 9th apartment",
        "flat 3",
        "apt. 4",
        "apartment: 9",
    ],
)
def test_br17_15_a_text_with_a_numbered_apartment_gets_a_warning(text):
    assert warnings_for(text, has_emergency_word=False) == ("apartmentNumber",)


@pytest.mark.parametrize("text", ["All apartments are dry", "10 apartments", "Your apartment. 3 buckets", "on day 3"])
def test_br17_15_other_texts_get_none(text):
    assert warnings_for(text, has_emergency_word=False) == ()


def test_br17_15_both_warnings_have_their_fixed_words():
    warnings = warnings_for("The gas in apartment 9 is off", has_emergency_word=True)
    assert warnings == ("apartmentNumber", "emergencyWord")
    text, _ = texts.notice_preview(12, 1, 2, "x", 9, False, warnings)
    assert "\nThis text names an apartment. Everyone will read it.\n" in text
    assert "\nThis text has an emergency word. Send it only if everyone should read it.\n" in text


# --- What the model is asked (BR17.4) ------------------------------------------------------------


class Recorded:
    """The answers of the model, one after the other, and what it was asked."""

    def __init__(self, *answers, provider="openai"):
        self.answers = list(answers)
        self.asked = []
        settings = AiSettings(provider, "invented-key", "small", "large")
        self.assistant = AiAssistant(open_model(settings, settings.model, None, httpx.MockTransport(self.reply)))

    def reply(self, request):
        body = json.loads(request.content)
        self.asked.append(body)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception | httpx.Response):
            if isinstance(answer, Exception):
                raise answer
            return answer
        content = [{"type": "output_text", "text": json.dumps(answer)}]
        return httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": content}]})


def test_br17_4_nfr25_the_request_holds_only_place_fault_and_state():
    model = Recorded({"text": GOOD}, {"text": GOOD})
    assert model.assistant.draft_notice("roof", "leak", is_decided=True) == GOOD
    assert model.assistant.draft_notice("insideApartment", "liftRepairOutsideContract", is_decided=False) == GOOD
    messages = [json.loads(body["input"][1]["content"]) for body in model.asked]
    assert messages == [
        {"place": "the roof", "fault": "a leak", "state": "decided"},
        {"place": "one of the apartments", "fault": "a lift repair", "state": "being handled"},
    ]


def test_br17_4_the_model_is_told_which_harmless_words_would_be_refused():
    told = ai_assistant.NOTICE_INSTRUCTIONS
    assert all(words in told for words in ('"one of the apartments"', '"one apartment"', '"tenants"', '"share"'))


def test_br17_4_no_plain_name_has_a_word_that_a_draft_may_not_have():
    assert set(NOTICE_PLACES) == set(Place) - {Place.UNKNOWN} and set(NOTICE_FAULTS) == set(Fault) - {Fault.UNKNOWN}
    for name in (*NOTICE_PLACES.values(), *NOTICE_FAULTS.values()):
        assert draft_problem(f"There is {name}.", NAMES) is None, name


@pytest.mark.parametrize(("place", "fault"), [("unknown", "leak"), ("roof", "unknown")])
def test_br17_4_an_unknown_value_is_never_given_to_the_model(place, fault):
    model = Recorded()
    assert model.assistant.draft_notice(place, fault, is_decided=False) is None and model.asked == []


@pytest.mark.parametrize(
    ("answers", "wanted", "calls"),
    [
        ([httpx.Response(503), {"text": GOOD}], GOOD, 2),  # busy, then well
        ([httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow")], None, 2),
        ([{"text": 5}, {"words": GOOD}], None, 2),
        ([httpx.Response(429, json={"error": {"type": "insufficient_quota"}})], None, 1),
        ([httpx.Response(401, json={"error": {}})], None, 1),
        ([{"text": "Apartment 9 pays"}], "Apartment 9 pays", 1),  # refused by the check of the words, not here
    ],
)
def test_br17_7_nfr29_without_a_usable_answer_there_is_no_draft(answers, wanted, calls):
    model = Recorded(*answers)
    assert model.assistant.draft_notice("roof", "leak", is_decided=False) == wanted
    assert len(model.asked) == calls


def test_br17_7_nfr30_the_model_has_15_seconds_for_the_first_try_and_30_for_both():
    asked = []

    class Model:
        def ask(self, task, accept):
            asked.append((task.step, task.first_try, task.both_tries))

    AiAssistant(Model()).draft_notice("roof", "leak", is_decided=False)
    assert asked == [("draft notice", 15.0, 30.0)] and (DRAFT_FIRST_TRY, DRAFT_TIME_LIMIT) == (15.0, 30.0)


def test_br17_7_an_answer_after_the_time_limit_is_not_used(monkeypatch):
    """The same limits, a hundred times shorter: the answer of "31 seconds" comes, and nobody uses it."""
    monkeypatch.setattr(ai_assistant, "DRAFT_FIRST_TRY", DRAFT_FIRST_TRY / 100)
    monkeypatch.setattr(ai_assistant, "DRAFT_TIME_LIMIT", DRAFT_TIME_LIMIT / 100)
    model, answered = Recorded({"text": GOOD}, {"text": GOOD}), []
    reply_at_once = model.reply

    def reply_late(request):
        sleep(0.31)
        answered.append(True)
        return reply_at_once(request)

    settings = AiSettings("openai", "invented-key", "small", "large")
    slow = AiAssistant(open_model(settings, settings.model, None, httpx.MockTransport(reply_late)))
    start = monotonic()
    assert slow.draft_notice("roof", "leak", is_decided=False) is None
    assert monotonic() - start < 0.6
    sleep(0.7)
    assert answered  # it did come
