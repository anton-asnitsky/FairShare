"""One message to the committee head with the reason why the AI cannot be used (BR13.20)."""

import httpx
import pytest

from fairshare import texts
from fairshare.ai_alert import AiAlert
from fairshare.ai_assistant import AiAssistant
from fairshare.ai_provider import open_model
from fairshare.model import AiProblem
from fairshare.record_store import StoreUnavailable
from fairshare.settings import AiSettings
from tests.u1.helpers import HEAD
from tests.u1.test_ai_assistant import ROOF
from tests.u3.test_ai_provider import from_openai
from tests.u3.world import ME, World

CREDIT = "FairShare cannot use the AI: the prepaid credit at OpenAI is used up."
NO_CREDIT = httpx.Response(429, json={"error": {"type": "insufficient_quota", "message": "invented-key"}})
WRONG_KEY = httpx.Response(401)
WORKS = from_openai(ROOF)


class Desk(World):
    """The whole service with the real connection to OpenAI, and one reply of it for every call."""

    def __init__(self, **options):
        self.reply = NO_CREDIT
        super().__init__(**options)

    def restart(self):
        self.alert = AiAlert(self.store, self.clock, self.head, "openai")
        self.answers = self.reader
        ai = AiSettings("openai", "invented-key", "some-model", "some-model")
        transport = httpx.MockTransport(lambda _: self.reply)
        self.reader = AiAssistant(open_model(ai, ai.model, self.alert, transport))
        self.reader.answers = {}  # what the world of the other tests fills
        super().restart()

    def texts(self, reply=None):
        """Writes a text, and gives the first lines of all alerts so far that still have words."""
        self.reply = reply or self.reply
        self.write(ME, "The roof is leaking")
        return self.alerts()

    def alerts(self):
        return [message.text.splitlines()[1] for message in self.messages("aiProblem") if message.text]


@pytest.fixture
def desk():
    return Desk()


def test_br13_20_the_committee_head_hears_the_cause_and_the_text_is_kept(desk):
    assert desk.texts() == [CREDIT]
    alert = desk.messages("aiProblem")[0]
    assert (alert.recipientChat, alert.audience, alert.buttons) == (HEAD, "committeeHead", ())
    assert alert.text.startswith("To the committee head\n") and "invented-key" not in alert.text
    assert [report.text for report in desk.reports()] == ["The roof is leaking"]
    assert desk.case(1) is not None


@pytest.mark.parametrize("provider", ["openai", "gemini"])
@pytest.mark.parametrize("cause", list(AiProblem))
def test_br13_20_every_cause_has_words_for_each_provider(cause, provider):
    company, other = ("OpenAI", "Google") if provider == "openai" else ("Google", "OpenAI")
    text = texts.ai_problem(cause, provider)
    assert company in text and other not in text and "{" not in text


def test_br13_20_once_in_24_hours_while_it_lasts(desk):
    for _ in range(3):
        assert desk.texts() == [CREDIT]
        desk.deliver()
    desk.clock.move(hours=23, minutes=59)
    assert len(desk.texts()) == 1
    desk.clock.move(minutes=1)
    assert len(desk.texts()) == 2
    assert len(desk.texts()) == 2


def test_br13_20_a_restart_does_not_repeat_it(desk):
    desk.texts()
    desk.deliver()
    desk.restart()
    assert desk.texts() == [CREDIT]
    desk.restart()
    desk.clock.move(hours=24)
    assert len(desk.texts()) == 2


@pytest.mark.parametrize("restarts", [False, True])
def test_br13_20_again_at_once_if_it_worked_in_between(desk, restarts):
    desk.texts()
    desk.deliver()
    if restarts:
        desk.restart()
    assert desk.texts(WORKS) == []
    desk.clock.move(minutes=5)
    if restarts:
        desk.restart()
    assert desk.texts(NO_CREDIT) == [CREDIT]
    assert len(desk.messages("aiProblem")) == 2


def test_br13_20_an_alert_that_waits_is_still_sent_after_the_model_worked(desk):
    desk.texts()
    desk.texts(WORKS)
    assert CREDIT in "".join(message.text for message in desk.deliver())
    assert desk.texts() == []  # it is over now


def test_br13_20_another_cause_is_told_too(desk):
    desk.texts()
    assert desk.texts(WRONG_KEY) == [CREDIT, "FairShare cannot use the AI: OpenAI does not accept the key."]
    assert len(desk.texts(NO_CREDIT)) == 2


def test_br13_20_a_slow_or_broken_model_gives_no_message(desk):
    for reply in (httpx.Response(500), httpx.Response(404), httpx.Response(200, text="x")):
        assert desk.texts(reply) == []


def test_br13_20_two_models_with_the_same_problem_give_one_message(desk):
    for model in ("small", "large"):
        desk.alert.refused(AiProblem.LIMIT, model)
    assert len(desk.alerts()) == 1
    desk.deliver()
    desk.alert.worked("large")  # says nothing about the small one
    desk.alert.refused(AiProblem.LIMIT, "small")
    assert len(desk.alerts()) == 1


def test_br13_20_without_a_committee_head_nothing_breaks():
    desk = Desk(head=None)
    assert desk.texts() == []
    assert len(desk.reports()) == 1
    desk.head = HEAD
    desk.restart()
    assert desk.texts() == [CREDIT]


def test_br13_20_tables_that_do_not_answer_stop_nothing(desk, monkeypatch, capture_logs):
    def fail(*_, **__):
        raise StoreUnavailable("The tables do not answer.")

    monkeypatch.setattr(desk.store, "find", fail)
    desk.alert.refused(AiProblem.CREDIT, "some-model")
    desk.alert.worked("some-model")
    assert "tell about the model" in capture_logs()
