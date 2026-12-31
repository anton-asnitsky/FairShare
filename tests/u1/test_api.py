"""E1 to E7 over HTTP, with the memory copy."""

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from fairshare import api
from fairshare.logs import start_logging
from fairshare.model import Report
from fairshare.record_store import StoreUnavailable
from tests.u1.helpers import HEAD, START, STRANGER, account
from tests.u1.world import World

SECRET = "invented-secret"
ME = account(4)
CALLS = [
    ("POST", "/submit"), ("POST", "/continue"), ("POST", "/sender"), ("POST", "/timer"), ("POST", "/collect"),
    ("POST", "/delivery"), ("GET", "/health"),
]  # fmt: skip


@pytest.fixture
def world():
    return World()


def client(world, secret=SECRET, given=SECRET):
    headers = {} if given is None else {"X-FairShare-Secret": given}
    return TestClient(api.create_app(world.service, secret), headers=headers, raise_server_exceptions=False)


def a_text(key="tg-1", text="The roof is leaking", sender=ME):
    return {"messageKey": key, "kind": "text", "account": sender, "receivedAt": START.isoformat(), "text": text}


def a_press(key, value):
    return {"messageKey": key, "kind": "button", "account": HEAD, "receivedAt": START.isoformat(), "button": value}


# --- The secret ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path"), CALLS)
@pytest.mark.parametrize(("secret", "given"), [(SECRET, None), (SECRET, "wrong"), (SECRET, ""), ("", ""), ("", "x")])
def test_br11_1_no_call_works_without_the_right_secret(world, method, path, secret, given):
    before = world.snapshot()
    answer = client(world, secret, given).request(method, path, json=a_text())
    assert (answer.status_code, answer.json()) == (401, {"error": "refused"})
    assert world.snapshot() == before


def test_br11_1_the_secret_is_checked_before_the_fields(world):
    assert client(world, given="wrong").post("/submit", content="not JSON").status_code == 401
    assert client(world).post("/submit", content="not JSON").status_code == 422


def test_there_are_no_other_pages(world):
    for path in ("/", "/docs", "/openapi.json", "/redoc"):
        assert client(world).get(path).status_code == 404


# --- The calls -----------------------------------------------------------------------------------


def test_the_fields_and_answers_are_those_of_the_design(world):
    flow = client(world)
    assert flow.post("/submit", json=a_text()).json() == {"result": "more_work"}
    assert flow.post("/continue", json={"messageKey": "tg-1"}).json() == {"result": "done"}
    assert flow.post("/sender", json={"account": ME}).json() == {"signedIn": True, "apartment": 4}
    assert flow.post("/sender", json={"account": STRANGER}).json() == {"signedIn": False, "apartment": None}
    message = flow.post("/collect").json()["messages"][0]
    assert set(message) == {"id", "chat", "text", "buttons"}
    assert message["buttons"] == [
        [
            {"label": "Approve", "value": "approve:1:1"},
            {"label": "Correct", "value": "correct:1:1"},
            {"label": "Reject", "value": "reject:1:1"},
        ],
        [{"label": "Draft a notice", "value": "notice:1"}],  # BR17.2
    ]
    delivered = {"id": message["id"], "outcome": "delivered"}
    assert flow.post("/delivery", json=delivered).json() == {"result": "done"}
    assert flow.post("/collect").json() == {"messages": []}
    assert flow.post("/submit", json=a_press("tg-2", "approve:1:1")).json() == {"result": "done"}
    assert flow.post("/submit", json=a_press("tg-3", "approve:1:1")).json() == {"result": "refused"}
    assert flow.post("/submit", json=a_text("tg-4", " ")).json() == {"result": "ignored"}
    assert flow.post("/timer").json() == {"finished": 0, "left": 0}
    assert flow.get("/health").json() == {"service": "ok", "tables": "ok", "privateStore": "ok"}


def test_br11_5_a_resident_who_cannot_be_reached_is_reported_at_once(world):
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    flow = client(world)
    chats = {}
    while found := flow.post("/collect").json()["messages"]:
        chats[found[0]["chat"]] = found[0]
    decision = chats[ME]
    flow.post("/delivery", json={"id": decision["id"], "outcome": "unreachable"})
    assert len(world.messages("deliveryProblem")) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"receivedAt": "2026-12-28T10:00:00"},  # no time zone
        {"account": "someone"},
        {"messageKey": "tg 1,eq"},
        {"kind": "photo"},
        {"button": "approve:1:1"},
        {"text": None},
        {"apartment": 4},
    ],
)
def test_wrong_fields_are_refused_without_showing_values(world, capture_logs, change):
    answer = client(world).post("/submit", json={**a_text(text="My private text"), **change})
    assert answer.status_code == 422
    assert "My private text" not in answer.text + capture_logs()
    assert world.all(Report) == []


# --- Failures ------------------------------------------------------------------------------------


def break_tables(world, monkeypatch, private_too=False):
    def unavailable(*_):
        raise StoreUnavailable("The tables do not answer.")

    for store in (world.store.tables, world.store.private)[: 1 + private_too]:
        for name in ("_rows", "_insert", "_update", "check"):
            monkeypatch.setattr(store, name, unavailable)


def test_br11_6_without_tables_the_answer_is_not_saved(world, monkeypatch):
    flow = client(world)
    with monkeypatch.context() as patch:
        # Since BR12.2 a text needs the private store only, so without both of them it is not saved.
        break_tables(world, patch, private_too=True)
        assert flow.post("/submit", json=a_text()).json() == {"result": "not_saved"}
        assert flow.post("/sender", json={"account": ME}).status_code == 503
        assert flow.get("/health").json()["tables"] == "failed"
        assert flow.post("/timer").status_code == 503
    assert flow.post("/submit", json=a_text()).json() == {"result": "more_work"}  # the same key again


def test_br11_6_tables_that_fail_after_the_text_was_saved(world, monkeypatch):
    flow = client(world)
    flow.post("/submit", json=a_text())
    with monkeypatch.context() as patch:
        break_tables(world, patch)
        assert flow.post("/continue", json={"messageKey": "tg-1"}).json() == {"result": "later"}
    world.clock.move(minutes=2)
    flow.post("/timer")
    assert world.case().state == "waitingForDecision"


def test_br11_6_any_other_failure_is_not_saved_too(world, monkeypatch, capture_logs):
    def fail(_):
        raise RuntimeError("My private text")

    monkeypatch.setattr(world.service.router, "submit", fail)
    monkeypatch.setattr(world.service.outbox, "collect", lambda: fail(None))
    flow = client(world)
    assert flow.post("/submit", json=a_text()).json() == {"result": "not_saved"}
    assert flow.post("/collect").status_code == 500
    assert "RuntimeError at test_api.py" in capture_logs()
    assert "My private text" not in capture_logs()


# --- Logs ----------------------------------------------------------------------------------------


def test_br11_8_a_log_line_has_time_step_case_and_reason(capsys):
    logger = logging.getLogger("fairshare")
    before = logger.handlers
    try:
        start_logging()
        api.log_failure("confirm shares", "a reason", 7)
        api.log_failure("submit", httpx.ConnectError("https://secret.example"))
    finally:
        logger.handlers = before
    first, second = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert (first["step"], first["case"], first["reason"]) == ("confirm shares", 7, "a reason")
    assert first["time"].endswith("+00:00")
    assert second["reason"] == "ConnectError"


# --- Start ---------------------------------------------------------------------------------------


def test_br11_9_a_missing_setting_is_named_and_the_service_does_not_start(monkeypatch, capsys):
    for name in ("FAIRSHARE_SECRET", "FAIRSHARE_NOCODB_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FAIRSHARE_NOCODB_PASSWORD", "invented-password")
    handlers = logging.getLogger("fairshare").handlers
    try:
        assert api.main() == 1
    finally:
        logging.getLogger("fairshare").handlers = handlers
    shown = capsys.readouterr().out
    assert "FAIRSHARE_NOCODB_URL is missing" in shown
    assert "invented-password" not in shown
