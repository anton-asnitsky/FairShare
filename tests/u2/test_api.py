"""E8, and what piece 2 adds to E1 and E5, over HTTP with the memory copy."""

import pytest

from fairshare.model import Emergency
from fairshare.record_store import StoreUnavailable
from tests.u1.helpers import HEAD, START, STRANGER, account
from tests.u1.test_api import SECRET, a_press, a_text, client
from tests.u2.test_emergencies import alert
from tests.u2.world import World

ME = account(4)


@pytest.fixture
def world():
    return World()


def an_emergency(**change):
    body = {"messageKey": "tg-1", "account": ME, "receivedAt": START.isoformat(), "text": "I smell gas"}
    return {**body, **change}


@pytest.mark.parametrize(("secret", "given"), [(SECRET, None), (SECRET, "wrong"), ("", "")])
def test_br11_1_an_emergency_needs_the_secret(world, secret, given):
    answer = client(world, secret, given).post("/emergency", json=an_emergency())
    assert (answer.status_code, answer.json()) == (401, {"error": "refused"})
    assert world.all(Emergency) == []


def test_e8_saves_an_emergency_once(world):
    flow = client(world)
    for _ in range(2):
        assert flow.post("/emergency", json=an_emergency(alertedAt=START.isoformat())).json() == {"result": "done"}
    assert [(e.senderApartment, e.alertedAt) for e in world.all(Emergency)] == [(4, START)]
    assert flow.post("/emergency", json=an_emergency(messageKey="tg-2", text="x" * 10_000)).json()["result"] == "done"
    assert flow.post("/submit", json=a_press("tg-3", "open:tg-1")).json() == {"result": "done"}


@pytest.mark.parametrize(
    "change",
    [
        {"receivedAt": "2026-12-28T10:00:00"}, {"account": "someone"}, {"messageKey": "tg 1"}, {"text": ""},
        {"text": "x" * 10_001}, {"apartment": 4}, {"alertedAt": "soon"},
    ],
)  # fmt: skip
def test_e8_refuses_wrong_fields_without_showing_values(world, capture_logs, change):
    answer = client(world).post("/emergency", json={**an_emergency(text="My private text"), **change})
    assert answer.status_code == 422 and world.all(Emergency) == []
    assert "My private text" not in answer.text + capture_logs()


@pytest.mark.parametrize("problem", [StoreUnavailable("No answer."), RuntimeError("I smell gas")])
def test_e8_says_so_when_nothing_was_saved(world, monkeypatch, capture_logs, problem):
    def fail(*_):
        raise problem

    monkeypatch.setattr(world.service.router, "save_emergency", fail)
    assert client(world).post("/emergency", json=an_emergency()).json() == {"result": "not_saved"}
    assert "I smell gas" not in capture_logs()


def test_br5_8_e1_takes_the_text_of_an_alert(world):
    flow = client(world)
    empty = {**a_press("tg-5", "open:tg-9"), "alertText": ""}
    assert flow.post("/submit", json=empty).json() == {"result": "refused"}
    returned = {**a_press("tg-6", "open:tg-9"), "alertText": alert()}
    assert flow.post("/submit", json=returned).json() == {"result": "done"}
    assert world.all(Emergency)[0].senderApartment == 4


@pytest.mark.parametrize(
    "body",
    [
        {**a_text(), "alertText": "x"},
        {**a_press("tg-5", "approve:1:1"), "alertText": "x"},
        {**a_press("tg-5", "open:tg-9"), "alertText": "x" * 4097},
    ],
)
def test_e1_refuses_an_alert_text_anywhere_else(world, body):
    assert client(world).post("/submit", json=body).status_code == 422


def test_e1_e2_a_correction_is_finished_by_continue(world):
    flow = client(world)
    flow.post("/submit", json=a_text())
    flow.post("/continue", json={"messageKey": "tg-1"})
    for number, value in enumerate(["correct:1:1", "fixpayer:1:1", "setpayer:1:1:covered"]):
        assert flow.post("/submit", json=a_press(f"tg-1{number}", value)).json() == {"result": "done"}
    reason = a_text("tg-20", "The roofer agreed", HEAD)
    assert flow.post("/submit", json=reason).json() == {"result": "more_work"}
    assert flow.post("/continue", json={"messageKey": "tg-20"}).json() == {"result": "done"}
    assert world.proposal().payer == "covered"


def test_e5_a_list_of_places_is_a_message_with_many_buttons(world):
    flow = client(world)
    world.write(ME, "The roof is leaking")
    world.do("correct:1:1")
    world.do("fixplace:1:1")
    messages = []
    while found := flow.post("/collect").json()["messages"]:
        messages += found
        for message in found:
            flow.post("/delivery", json={"id": message["id"], "outcome": "delivered"})
    buttons = [button for row in messages[-1]["buttons"] for button in row]
    assert 6 < len(buttons) <= 12
    assert all(set(button) == {"label", "value"} and len(button["value"]) <= 64 for button in buttons)


def test_br3_4_a_stranger_gets_the_sign_in_and_no_more(world):
    world.register_addresses()
    flow = client(world)
    assert flow.post("/submit", json=a_text("tg-1", "resident4@mail.example", STRANGER)).json() == {"result": "done"}
    code = world.mailer.sent[0][1]
    assert flow.post("/submit", json=a_text("tg-2", "000000", STRANGER)).json() == {"result": "refused"}
    assert flow.post("/submit", json=a_text("tg-3", code, STRANGER)).json() == {"result": "done"}
    assert flow.post("/sender", json={"account": STRANGER}).json() == {"signedIn": True, "apartment": 4}
