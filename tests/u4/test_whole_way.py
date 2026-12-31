"""The real service process and real tables: a report, the approval, an own notice to three residents, Close
and the reminder, with one hard stop while the notice is being sent (step 15; NFR28, NFR31).

As in the earlier tests of the whole way. No model and no Telegram is reached: the answers are recorded.
"""

import json
import signal
import time
from datetime import UTC, datetime, timedelta
from threading import Thread
from zoneinfo import ZoneInfo

import httpx
import pytest

from fairshare.model import Case, CaseEvent, Charge
from tests.u1.helpers import HEAD, account
from tests.u1.test_whole_way import KEY, SECRET, Process, load_into, new_environment
from tests.u2.test_whole_way import write

pytestmark = pytest.mark.nocodb

RESIDENTS = [account(4), account(7), account(9)]
ROOF, LAMP = "The roof is leaking over the stairs", "The lamp in the lobby is broken"
OWN = "The water is off on Tuesday morning, also in apartment 9."

START = """
import json, os, sys, httpx
from datetime import timedelta
from fairshare import api
READ = {"reportsFault": "yes", "asksQuestion": "no"}
READINGS = {
    "The roof is leaking over the stairs": {**READ, "place": "roof", "placeWords": "The roof", "fault": "leak"},
    "The lamp in the lobby is broken": {**READ, "place": "lobby", "placeWords": "the lobby", "fault": "brokenLight"},
}
def reply(request):
    message = json.loads(json.loads(request.content)["contents"][0]["parts"][0]["text"])
    if "state" in message:
        assert message == {"place": "the roof", "fault": "a leak", "state": "being handled"}
        answer = {"text": "There is a leak in the roof. The committee is dealing with it."}
    else:
        answer = READINGS[message["message"]]
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})
class LaterClock(api.SystemClock):
    def now(self):
        return super().now() + timedelta(seconds=float(os.environ["TEST_SECONDS_LATER"]))
real, local = api.open_model, api.LocalModel
api.open_model = lambda ai, name, listener: real(ai, name, listener, httpx.MockTransport(reply))
api.LocalModel = lambda url, model: local(url, model, httpx.MockTransport(lambda _: httpx.Response(503)))
api.SystemClock = LaterClock
sys.exit(api.main())
"""


@pytest.fixture
def service(nocodb, tmp_path):
    environment = {**new_environment(nocodb, tmp_path), "TEST_SECONDS_LATER": "0"}
    links = [
        {"telegramAccount": RESIDENTS[i], "residentId": who} for i, who in enumerate(("res-04", "res-07", "res-09"))
    ]
    load_into(environment, tmp_path, links)
    process = Process(environment, START)
    process.tables = nocodb.store(environment["FAIRSHARE_BASE"])
    process.start()
    yield process
    if process.running.poll() is None:
        process.stop()


def deliver(service):
    sent = []
    while messages := service.call("POST", "/collect")["messages"]:
        for message in messages:
            sent.append((message["chat"], message["text"], message["buttons"]))
            service.call("POST", "/delivery", {"id": message["id"], "outcome": "delivered"})
    return sent


def values(message):
    return [button["value"] for row in message[2] for button in row]


def in_two_days_at_ten():
    """Seconds until 10:00 in Israel, two days from now."""
    now = datetime.now(UTC)
    day = now.astimezone(ZoneInfo("Asia/Jerusalem")) + timedelta(days=2)
    return (day.replace(hour=10, minute=0) - now).total_seconds()


def test_ac24_ac27_ac28_the_way_of_a_notice_with_a_hard_stop(service):
    write(service, "tg-1", RESIDENTS[0], ROOF)
    write(service, "tg-2", RESIDENTS[1], LAMP)
    assert service.submit("tg-10", HEAD, button="notice:1") == "more_work"
    assert service.call("POST", "/continue", {"messageKey": "tg-10"}) == {"result": "done"}
    preview = deliver(service)[-1]
    assert values(preview) == ["sendnotice:1:1", "ownnotice:1:1", "dropnotice:1:1"]
    assert "3 residents would get it." in preview[1] and "The committee is dealing with it." in preview[1]

    assert service.submit("tg-11", HEAD, button="ownnotice:1:1") == "done"
    assert service.submit("tg-12", HEAD, text=OWN) == "done"
    assert "This text names an apartment." in deliver(service)[-1][1]

    # A hard stop somewhere in Send. The flow then tries again with the same key.
    pressing = Thread(target=_press_and_lose_the_answer, args=(service,))
    pressing.start()
    time.sleep(0.02)
    service.stop()
    pressing.join()
    service.start()
    if service.submit("tg-13", HEAD, button="sendnotice:1:2") == "not_saved":
        assert service.submit("tg-14", HEAD, button="sendnotice:1:2") == "done"
    sent = deliver(service)
    copies = [(chat, text) for chat, text, _ in sent if text.endswith(OWN)]
    assert sorted(copies) == [
        (chat, "To the resident\nNotice from the building committee\n" + OWN) for chat in RESIDENTS
    ]
    assert "Case 1: the notice was delivered to 3 residents. 0 could not be reached." in sent[-1][1]
    assert service.submit("tg-15", HEAD, button="sendnotice:1:2") == "refused"

    for key, content in enumerate(({"button": "approve:1:1"}, {"button": "price:1:1"}, {"text": "4400"}), 20):
        assert service.submit(f"tg-{key}", HEAD, **content) == "done"
    assert service.submit("tg-23", HEAD, button="confirm:1:1") == "done"
    assert service.submit("tg-24", HEAD, button="close:1") == "done"
    closing = [message for message in deliver(service) if "is closed: roof, leak." in message[1]]
    assert [chat for chat, *_ in closing] == [RESIDENTS[0]] and "Your share: ₪350.00." in closing[0][1]
    assert [case.state for case in service.tables.find(Case)] == ["closed", "waitingForDecision"]
    assert sum(charge.amount for charge in service.tables.find(Charge)) == 440_000
    actions = [event.action for event in service.tables.find(CaseEvent, caseId=1)]
    assert actions.count("noticeSent") == actions.count("closingSent") == 1

    # Two days later, at 10:00.
    service.stop(signal.SIGTERM)
    service.environment["TEST_SECONDS_LATER"] = str(in_two_days_at_ten())
    service.start()
    for _ in range(2):
        assert service.call("POST", "/timer")["left"] == 0
    [reminder] = [message for message in deliver(service) if "Good morning." in message[1]]
    assert reminder[0] == HEAD and "Case 2: lobby, broken light. Waits for a decision, " in reminder[1]
    assert values(reminder) == ["notice:2"] and "Case 1" not in reminder[1]
    assert service.slowest < 5  # NFR12, the part of the service

    service.stop(signal.SIGTERM)
    for private in (SECRET, KEY, OWN, "dealing with it", ROOF, *RESIDENTS, HEAD, "350.00"):
        assert private not in service.log
    history = json.dumps([event.reason for event in service.tables.find(CaseEvent)])
    assert "water" not in history and "To 3 residents" in history


def _press_and_lose_the_answer(service):
    try:
        service.submit("tg-13", HEAD, button="sendnotice:1:2")
    except httpx.TransportError:
        pass
