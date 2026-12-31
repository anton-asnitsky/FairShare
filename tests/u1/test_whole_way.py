"""The real service process, real tables and one hard stop: AC1 over HTTP (NFR8, NFR9, BR11.8, BR11.9).

The process runs the same command as in the container. A hard stop is SIGKILL, so nothing can be
tidied up. The model is unreachable on purpose: the address of Gemini is replaced by a recorded one.
"""

import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from threading import Thread

import httpx
import pytest

from fairshare.model import Case, CaseEvent, Charge, Report, Split
from tests.u1.helpers import HEAD, account

pytestmark = pytest.mark.nocodb

SECRET = "invented-secret-of-the-test"
KEY = "invented-gemini-key"
TEXT = "The roof is leaking badly over the stairs"
ME = account(4)
URL = "http://127.0.0.1:8000"

# Starts the real service, with recorded answers instead of the network of the model.
START = """
import json, sys, httpx
from fairshare import api
answer = {"reportsFault": "yes", "asksQuestion": "no", "place": "roof", "placeWords": "The roof", "fault": "leak"}
def reply(request):
    parts = [{"text": json.dumps(answer)}]
    return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]})
real, local = api.open_model, api.LocalModel
api.open_model = lambda ai, name, listener: real(ai, name, listener, httpx.MockTransport(reply))
api.LocalModel = lambda url, model: local(url, model, httpx.MockTransport(lambda _: httpx.Response(503)))
sys.exit(api.main())
"""


class Process:
    def __init__(self, environment, script=START):
        self.environment = environment
        self.script = script
        self.log = ""
        self.running = None
        self.slowest = 0.0

    def start(self):
        self.running = subprocess.Popen(
            [sys.executable, "-c", self.script],
            env=self.environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.reader = Thread(target=self._read, args=(self.running,))
        self.reader.start()
        for _ in range(300):
            try:
                if self.call("GET", "/health")["tables"] == "ok":
                    return
            except httpx.TransportError:
                time.sleep(0.1)
        raise AssertionError(self.log)

    def _read(self, running):
        for line in running.stdout:
            self.log += line

    def stop(self, how=signal.SIGKILL):
        self.running.send_signal(how)
        self.running.wait(20)
        self.reader.join(5)

    def call(self, method, path, body=None):
        return httpx.request(method, URL + path, json=body, headers={"X-FairShare-Secret": SECRET}, timeout=30).json()

    def submit(self, key, sender, **content):
        body = {"messageKey": key, "account": sender, "receivedAt": datetime.now(UTC).isoformat(), **content}
        start = time.monotonic()
        result = self.call("POST", "/submit", {"kind": next(iter(content)), **body})["result"]
        self.slowest = max(self.slowest, time.monotonic() - start)
        return result


def new_environment(nocodb, folder):
    return {
        **{name: os.environ[name] for name in ("PATH", "PYTHONPATH", "HOME") if name in os.environ},
        "PYTHONUNBUFFERED": "1",
        "FAIRSHARE_SECRET": SECRET,
        "COMMITTEE_HEAD_TELEGRAM_ID": HEAD,
        "FAIRSHARE_NOCODB_URL": nocodb.url,
        "FAIRSHARE_NOCODB_EMAIL": nocodb.login["email"],
        "FAIRSHARE_NOCODB_PASSWORD": nocodb.login["password"],
        "FAIRSHARE_BASE": nocodb.new_base(),
        "FAIRSHARE_DATA_DIR": str(folder / "data"),
        "FAIRSHARE_AI_PROVIDER": "gemini",
        "GEMINI_API_KEY": KEY,
        "FAIRSHARE_GEMINI_MODEL": "some-model",
        "FAIRSHARE_GEMINI_LARGER_MODEL": "larger-model",
        "FAIRSHARE_FINGERPRINT_KEY": "invented-fingerprint-key",
        "FAIRSHARE_FIRST_CASE_NUMBER": "1",
    }


def load_into(environment, folder, links):
    file = folder / "links.json"
    file.write_text(json.dumps(links))
    loading = [sys.executable, "-m", "fairshare.load", str(file)]
    loaded = subprocess.run(loading, env=environment, capture_output=True, text=True, timeout=120)
    assert loaded.returncode == 0, loaded.stdout
    return loaded.stdout + loaded.stderr


@pytest.fixture
def service(nocodb, tmp_path):
    environment = new_environment(nocodb, tmp_path)
    load_into(environment, tmp_path, [{"telegramAccount": ME, "residentId": "res-04"}])
    process = Process(environment)
    process.tables = nocodb.store(environment["FAIRSHARE_BASE"])
    process.start()
    yield process
    if process.running.poll() is None:
        process.stop()


def test_ac1_from_report_to_charges_with_a_hard_stop(service):
    assert service.submit("tg-1", ME, text=TEXT) == "more_work"
    assert service.call("POST", "/continue", {"messageKey": "tg-1"}) == {"result": "done"}
    assert service.submit("tg-2", HEAD, button="approve:1:1") == "done"
    assert service.submit("tg-3", HEAD, button="price:1:1") == "done"
    assert service.submit("tg-4", HEAD, text="4400") == "done"

    assert service.call("POST", "/timer") == {"finished": 0, "left": 0}

    # A hard stop while the ten charges are being written.
    pressing = Thread(target=_press_and_lose_the_answer, args=(service,))
    pressing.start()
    deadline = time.monotonic() + 20
    while not service.tables.find(Charge) and time.monotonic() < deadline:
        pass
    service.stop()
    pressing.join()
    written = len(service.tables.find(Charge))
    assert 0 < written < 10, f"the stop came too late or too early: {written} charges"

    service.start()
    assert service.submit("tg-5", HEAD, button="confirm:1:1") == "done"  # the flow tries again
    charges = {charge.apartmentNumber: charge.amount for charge in service.tables.find(Charge)}
    assert charges == {**dict.fromkeys(range(1, 5), 35000), **dict.fromkeys(range(5, 9), 45000), 9: 60000, 10: 60000}
    assert len(service.tables.find(Charge)) == 10
    assert service.submit("tg-6", HEAD, button="close:1") == "done"
    assert [case.state for case in service.tables.find(Case)] == ["closed"]
    assert [split.status for split in service.tables.find(Split)] == ["confirmed"]
    history = sorted(event.action for event in service.tables.find(CaseEvent))
    assert history == ["approved", "closed", "closingSent", "confirmed", "priced", "proposed", "reported"]
    assert len(service.tables.find(Report)) == 1

    assert service.slowest < 5  # NFR12, the part of the service; the flows wait 8 seconds at most

    sent = []
    while messages := service.call("POST", "/collect")["messages"]:
        for message in messages:
            sent.append(message)
            service.call("POST", "/delivery", {"id": message["id"], "outcome": "delivered"})
    decision, closing = [message["text"] for message in sent if message["chat"] == ME]
    assert "Your share: ₪350.00" in decision and "Case 1 is closed" in closing  # BR18.1

    # BR11.8, NFR4: everything that the process wrote, also while it failed.
    refused = httpx.post(URL + "/submit", json={"text": TEXT}, headers={"X-FairShare-Secret": "wrong"}, timeout=5)
    assert refused.status_code == 401
    service.stop(signal.SIGTERM)
    assert "wrong or missing secret" in service.log
    password = service.environment["FAIRSHARE_NOCODB_PASSWORD"]
    for private in (SECRET, KEY, password, ME, HEAD, TEXT, "Dan Placeholder"):
        assert private not in service.log


def _press_and_lose_the_answer(service):
    try:
        service.submit("tg-5", HEAD, button="confirm:1:1")
    except httpx.TransportError:
        pass


def test_nfr11_backup_and_restore_with_the_commands_of_the_scripts(service, nocodb, tmp_path):
    service.submit("tg-1", ME, text=TEXT)
    service.call("POST", "/continue", {"messageKey": "tg-1"})
    file = str(tmp_path / "backup.json")

    def tool(action, **changes):
        command = [sys.executable, "-m", "fairshare.record_store.backup", action, file]
        environment = {**service.environment, **changes}
        return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=120)

    assert "Another FairShare process" in tool("backup").stdout  # the service has to be stopped first
    service.stop(signal.SIGTERM)
    assert tool("backup").returncode == 0
    assert "This copy is not empty" in tool("restore").stdout

    empty = {"FAIRSHARE_BASE": nocodb.new_base(), "FAIRSHARE_DATA_DIR": str(tmp_path / "restored")}
    restored = tool("restore", **empty)
    assert restored.returncode == 0, restored.stdout
    service.environment.update(empty)
    service.start()  # NFR11: the restored copy goes on where the first one stopped
    assert service.submit("tg-2", HEAD, button="approve:1:1") == "done"
    assert ME not in restored.stdout + restored.stderr


def test_br11_9_a_second_service_on_the_same_data_does_not_start(service):
    second = subprocess.run(
        [sys.executable, "-c", START], env=service.environment, capture_output=True, text=True, timeout=60
    )
    assert second.returncode == 1
    assert "Another FairShare process is using this data" in second.stdout
    assert service.call("GET", "/health")["service"] == "ok"
