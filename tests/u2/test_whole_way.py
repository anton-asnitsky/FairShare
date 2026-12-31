"""The real service process and real tables: from signing in to changed shares, with one hard stop (step 17).

As in tests/u1/test_whole_way.py. No model and no Google is reached: their answers are recorded, and
the emails go into a file of the test.
"""

import json
import re
import signal
import subprocess
import sys
import time

import pytest

from fairshare.model import Case, CaseEvent, Charge, Emergency, Report
from tests.u1.helpers import HEAD, STRANGER, account
from tests.u1.test_whole_way import KEY, SECRET, Process, load_into, new_environment

pytestmark = pytest.mark.nocodb

FIRST, SECOND, NOBODY = STRANGER, "988888888", "977777777"
ADDRESSES = {"res-04": "resident4@mail.example", "res-07": "resident7@mail.example"}

START = """
import json, os, sys, httpx
from fairshare import api
answer = {"reportsFault": "yes", "asksQuestion": "no", "place": "roof", "placeWords": "The roof", "fault": "leak"}
def reply(request):
    parts = [{"text": json.dumps(answer)}]
    return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]})
def no_model(request):
    return httpx.Response(400)
class Mailer:
    def send_code(self, address, code):
        with open(os.environ["TEST_MAILS"], "a") as file:
            file.write(f"{address} {code}\\n")
        return True
real, local, replies = api.open_model, api.LocalModel, {"some-model": reply, "larger-model": no_model}
api.open_model = lambda ai, name, listener: real(ai, name, listener, httpx.MockTransport(replies[name]))
api.LocalModel = lambda url, model: local(url, model, httpx.MockTransport(no_model))
api.open_mailer = lambda google: Mailer()
sys.exit(api.main())
"""


@pytest.fixture
def service(nocodb, tmp_path):
    addresses = tmp_path / "addresses.json"
    addresses.write_text(json.dumps([{"residentId": who, "address": where} for who, where in ADDRESSES.items()]))
    environment = {
        **new_environment(nocodb, tmp_path),
        "FAIRSHARE_ADDRESSES_FILE": str(addresses),
        "TEST_MAILS": str(tmp_path / "mails"),
    }
    printed = load_into(environment, tmp_path, [])
    assert "2 addresses" in printed and "@" not in printed
    process = Process(environment, START)
    process.tables = nocodb.store(environment["FAIRSHARE_BASE"])
    process.mails = tmp_path / "mails"
    process.start()
    yield process
    if process.running.poll() is None:
        process.stop()


def code_for(service, resident):
    """The email is sent in the background, so it can come a little after the reply."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        lines = service.mails.read_text().splitlines() if service.mails.exists() else []
        for line in lines:
            if line.startswith(ADDRESSES[resident]):
                return line.split()[1]
        time.sleep(0.05)
    raise AssertionError("no email came")


def sign_in(service, key, sender, resident):
    assert service.submit(f"{key}1", sender, text=ADDRESSES[resident]) == "done"
    code = code_for(service, resident)
    assert service.submit(f"{key}2", sender, text=code) == "done"
    return code


def write(service, key, sender, text):
    assert service.submit(key, sender, text=text) == "more_work"
    assert service.call("POST", "/continue", {"messageKey": key}) == {"result": "done"}


def press(service, key, *values):
    for number, value in enumerate(values):
        assert service.submit(f"{key}{number}", HEAD, button=value) == "done", value


def test_ac7_ac11_from_signing_in_to_changed_shares_with_a_hard_stop(service, tmp_path):
    assert service.submit("tg-10", FIRST, text="The roof is leaking") == "refused"
    codes = [sign_in(service, "tg-11", FIRST, "res-04"), sign_in(service, "tg-12", SECOND, "res-07")]
    assert service.submit("tg-13", NOBODY, text="nobody@mail.example") == "done"
    assert service.call("POST", "/sender", {"account": SECOND}) == {"signedIn": True, "apartment": 7}

    write(service, "tg-20", FIRST, "The roof is leaking over the stairs")
    write(service, "tg-21", SECOND, "The roof is leaking badly")
    assert [report.caseId for report in service.tables.find(Report)] == [1, 1]

    # Correct. The hard stop comes when the decision counts, but nothing of it has been applied.
    press(service, "tg-30", "correct:1:1", "fixplace:1:1", "setplace:1:1:lobby", "setfault:1:1:brokenLight")
    assert service.submit("tg-31", HEAD, text="It was the lamp") == "more_work"
    service.stop()
    assert "corrected" not in [event.action for event in service.tables.find(CaseEvent)]
    service.start()
    assert service.call("POST", "/continue", {"messageKey": "tg-31"}) == {"result": "done"}
    assert [(case.place, case.fault) for case in service.tables.find(Case)] == [("lobby", "brokenLight")]

    press(service, "tg-40", "approve:1:2", "price:1:2")
    assert service.submit("tg-41", HEAD, text="880") == "done"
    press(service, "tg-42", "shares:1:1")
    assert service.submit("tg-43", HEAD, text="3: 80\n4: 60") == "done"
    assert service.submit("tg-44", HEAD, text="They agreed") == "done"
    press(service, "tg-45", "confirm:1:2")
    charges = {charge.apartmentNumber: charge.amount for charge in service.tables.find(Charge)}
    assert (len(charges), charges[3], charges[4], sum(charges.values())) == (10, 8000, 6000, 88000)

    # An emergency in between, and its case.
    emergency = {"messageKey": "tg-50", "account": FIRST, "receivedAt": "2026-12-28T10:00:00Z", "text": "Gas 123456"}
    assert service.call("POST", "/emergency", emergency) == {"result": "done"}
    press(service, "tg-51", "open:tg-50")
    assert [(e.text, e.caseId) for e in service.tables.find(Emergency)] == [("Gas [number hidden]", 2)]
    assert service.slowest < 5  # NFR12, the part of the service

    sent = []
    while messages := service.call("POST", "/collect")["messages"]:
        for message in messages:
            sent.append(message)
            service.call("POST", "/delivery", {"id": message["id"], "outcome": "delivered"})
    decisions = {message["chat"]: message["text"] for message in sent if "Your share" in message["text"]}
    assert set(decisions) == {FIRST, SECOND} and "₪60.00" in decisions[FIRST]
    assert not any(is_in(code, message["text"]) for code in codes for message in sent)

    # NFR4, NFR5, BR11.13: nothing private in the logs, the stores or a backup.
    service.stop(signal.SIGTERM)
    backup = tmp_path / "backup.json"
    command = [sys.executable, "-m", "fairshare.record_store.backup", "backup", str(backup)]
    made = subprocess.run(command, env=service.environment, capture_output=True, text=True, timeout=120)
    assert made.returncode == 0, made.stdout
    private_store = b"".join(path.read_bytes() for path in (tmp_path / "data").iterdir() if path.is_file())
    stored = backup.read_text(encoding="utf-8") + private_store.decode("latin-1")
    assert "res-07" in stored
    for text in (service.log + made.stdout + made.stderr, stored):
        for private in (SECRET, KEY, service.environment["FAIRSHARE_FINGERPRINT_KEY"], "@mail.example", "Gas 123456"):
            assert private not in text
        assert not any(is_in(code, text) for code in codes)
    assert not any(person in service.log for person in (FIRST, SECOND, NOBODY, HEAD, account(4)))


def is_in(code, text):
    """As a word of its own; a time of day can have the same six digits after its point."""
    return re.search(rf"(?<![.\w]){code}(?!\w)", text) is not None
