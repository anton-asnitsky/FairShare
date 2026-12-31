"""The real service process and real tables: a question, an unsure text, a fault and a possible share, with
one hard stop (step 14; NFR1, NFR9, NFR15, NFR31).

As in tests/u1/test_whole_way.py and tests/u2/test_whole_way.py. No model, no Ollama and no Google is
reached: their answers are recorded, and the emails go into a file of the test.
"""

import json
import signal
import time

import pytest

from fairshare.model import Case, CaseEvent, Charge, Report
from tests.u1.helpers import HEAD, STRANGER
from tests.u1.test_whole_way import KEY, SECRET, Process, load_into, new_environment
from tests.u2.test_whole_way import ADDRESSES, sign_in, write

pytestmark = pytest.mark.nocodb

ME = STRANGER
GATE, UNSURE, SHARE = "Who pays for the parking gate?", "Something about the roof", "How much if the roof costs 4400?"

START = """
import json, os, sys, httpx
from fairshare import api
from tests.u3.numbers import PretendedNumbers
NOTHING = {"reportsFault": "no", "asksQuestion": "yes", "fault": "unknown", "place": "unknown"}
ROOF = {"place": "roof", "placeWords": "the roof", "fault": "leak"}
READINGS = {
    "Who pays for the parking gate?": {**NOTHING, "questionKind": "document"},
    "Something about the roof": {**ROOF, "reportsFault": "unsure", "asksQuestion": "unsure"},
    "How much if the roof costs 4400?": {**NOTHING, **ROOF, "questionKind": "possibleShare", "priceWords": "4400"},
}
WORDS = "parking gate is shared by the apartments"
def reply(request):
    if os.path.exists(os.environ["TEST_NO_CREDIT"]):
        error = {"type": "insufficient_quota", "message": "Used up for " + os.environ["OPENAI_API_KEY"]}
        return httpx.Response(429, json={"error": error})
    body = json.loads(request.content)
    is_openai = request.url.host == "api.openai.com"
    message = json.loads(body["input"][1]["content"] if is_openai else body["contents"][0]["parts"][0]["text"])
    if "question" in message:
        numbers = [clause["number"] for clause in message["clauses"] if WORDS in clause["text"]]
        answer = {"number": numbers[0], "words": WORDS}
    else:
        answer = READINGS[message["message"]]
    if is_openai:
        content = [{"type": "output_text", "text": json.dumps(answer)}]
        return httpx.Response(200, json={"status": "completed", "output": [{"type": "message", "content": content}]})
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})
class Mailer:
    def send_code(self, address, code):
        with open(os.environ["TEST_MAILS"], "a") as file:
            file.write(f"{address} {code}\\n")
        return True
real = api.open_model
api.open_model = lambda ai, name, listener: real(ai, name, listener, httpx.MockTransport(reply))
api.LocalModel = lambda url, model: PretendedNumbers()
api.open_mailer = lambda google: Mailer()
sys.exit(api.main())
"""


OPENAI_KEY = "invented-openai-key"
# Each has only its own key. The model of OpenAI has its default.
PROVIDERS = {
    "openai": {"FAIRSHARE_AI_PROVIDER": "openai", "OPENAI_API_KEY": OPENAI_KEY, "GEMINI_API_KEY": ""},
    "gemini": {},
}


@pytest.fixture
def provider():
    return "gemini"


@pytest.fixture
def service(nocodb, tmp_path, provider):
    addresses = tmp_path / "addresses.json"
    addresses.write_text(json.dumps([{"residentId": who, "address": where} for who, where in ADDRESSES.items()]))
    environment = {
        **new_environment(nocodb, tmp_path),
        **PROVIDERS[provider],
        "FAIRSHARE_ADDRESSES_FILE": str(addresses),
        "TEST_MAILS": str(tmp_path / "mails"),
        "TEST_NO_CREDIT": str(tmp_path / "no-credit"),
    }
    load_into(environment, tmp_path, [])
    process = Process(environment, START)
    process.tables = nocodb.store(environment["FAIRSHARE_BASE"])
    process.mails = tmp_path / "mails"
    process.no_credit = tmp_path / "no-credit"
    process.start()
    yield process
    if process.running.poll() is None:
        process.stop()


def index_is_ready(service, times=1):
    """BR14.3: calls are accepted before it is."""
    deadline = time.monotonic() + 20
    while service.log.count("build index") < times:
        assert time.monotonic() < deadline, service.log
        time.sleep(0.05)


def sent_messages(service, chat=ME):
    sent = []
    while messages := service.call("POST", "/collect")["messages"]:
        for message in messages:
            sent.append(message)
            service.call("POST", "/delivery", {"id": message["id"], "outcome": "delivered"})
    return [message for message in sent if message["chat"] == chat]


@pytest.mark.parametrize("provider", ["openai"])
def test_br13_19_br13_20_br15_10_with_openai_until_the_credit_is_used_up(service):
    sign_in(service, "tg-11", ME, "res-04")
    index_is_ready(service)
    sent_messages(service)
    write(service, "tg-20", ME, GATE)
    assert "Bylaws, version 2, clause 7.4" in sent_messages(service)[0]["text"]

    service.no_credit.touch()
    write(service, "tg-21", ME, UNSURE)
    service.stop()
    service.start()
    write(service, "tg-22", ME, SHARE)
    assert [report.text for report in service.tables.find(Report)] == [UNSURE, SHARE]  # nothing is lost
    to_head = [message["text"] for message in sent_messages(service, HEAD)]
    assert sum("the prepaid credit at OpenAI is used up" in text for text in to_head) == 1

    assert OPENAI_KEY not in json.dumps([service.call("GET", "/health"), to_head])
    service.stop(signal.SIGTERM)
    assert "the prepaid credit is used up" in service.log
    assert OPENAI_KEY not in service.log and "Used up for" not in service.log


def test_ac16_ac19_ac21_the_way_of_questions_with_a_hard_stop(service):
    code = sign_in(service, "tg-11", ME, "res-04")
    index_is_ready(service)
    sent_messages(service)

    write(service, "tg-20", ME, GATE)
    answer = sent_messages(service)
    assert len(answer) == 1 and "Bylaws, version 2, clause 7.4" in answer[0]["text"]

    write(service, "tg-21", ME, UNSURE)
    asked = sent_messages(service)[0]
    values = [button["value"] for row in asked["buttons"] for button in row]
    assert values == ["question:tg-21", "fault:tg-21"]
    assert service.tables.find(Case) == []

    # The choice counts, and nothing of it has been carried out when the process is killed.
    assert service.submit("tg-22", ME, button="fault:tg-21") == "more_work"
    service.stop()
    assert service.tables.find(Report) == []
    service.start()
    index_is_ready(service, 2)
    assert service.call("POST", "/continue", {"messageKey": "tg-22"}) == {"result": "done"}
    assert service.submit("tg-22", ME, button="fault:tg-21") == "done"  # the same press again
    assert service.submit("tg-23", ME, button="question:tg-21") == "refused"
    assert [(case.place, case.fault) for case in service.tables.find(Case)] == [("roof", "leak")]
    assert [report.text for report in service.tables.find(Report)] == [UNSURE]

    write(service, "tg-24", ME, SHARE)
    share = sent_messages(service)
    assert len(share) == 1 and "your share would be ₪350.00. This is not decided." in share[0]["text"]
    assert service.tables.find(Charge) == []
    assert sorted(event.action for event in service.tables.find(CaseEvent)) == ["proposed", "reported"]
    assert service.call("POST", "/timer")["left"] == 0
    assert service.slowest < 5  # NFR12, the part of the service

    service.stop(signal.SIGTERM)
    for private in (SECRET, KEY, GATE, UNSURE, SHARE, "4400", "350.00", ME, HEAD, code, "@mail.example"):
        assert private not in service.log
    assert '"question"' in service.log
