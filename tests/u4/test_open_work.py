"""The exchanges with the flows, and work that was cut off (step 14)."""

import pytest
from fastapi.testclient import TestClient

from fairshare import api
from fairshare.conversation_router import Result
from fairshare.model import AwaitedInput, HandledMessage, Resident, TelegramLink
from fairshare.notices import MAX_ATTEMPTS
from tests.u1.helpers import START
from tests.u1.test_stops_and_repeats import Stopped
from tests.u4.world import FIRST_LINES, HEAD, ME, OWN, WORDS, World, account

SECRET = "invented-secret"


@pytest.fixture
def world():
    world = World()
    world.write(ME, "The roof is leaking")
    world.timer()  # the day's reminder is out of the way
    return world


class Flow:
    """What the n8n flows call, with the bodies that they send."""

    def __init__(self, world):
        self.world, self.number = world, 100
        app = api.create_app(world.service, SECRET)
        self.client = TestClient(app, headers={"X-FairShare-Secret": SECRET})

    def call(self, path, body=None):
        answer = self.client.post(path, json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()

    def send(self, **content):
        self.number += 1
        body = {"messageKey": f"tg-{self.number}", "account": HEAD, "receivedAt": START.isoformat(), **content}
        return self.call("/submit", {"kind": next(iter(content)), **body})["result"]

    def go_on(self):
        return self.call("/continue", {"messageKey": f"tg-{self.number}"})["result"]

    def deliver(self):
        sent = []
        while messages := self.call("/collect")["messages"]:
            for message in messages:
                sent.append(message)
                self.call("/delivery", {"id": message["id"], "outcome": "delivered"})
        return sent


def test_nfr29_nfr30_only_a_draft_needs_the_second_call_and_the_forms_stay(world):
    flow = Flow(world)
    assert flow.send(button="notice:1") == "more_work"  # the flow answers the press and then calls E2
    assert world.writer.asked == []
    assert flow.go_on() == "done"
    [_, preview] = [message for message in flow.deliver() if message["chat"] == HEAD]
    assert set(preview) == {"id", "chat", "text", "buttons"} and preview["text"].endswith(FIRST_LINES + WORDS)
    assert flow.send(button="notice:1") == "done"  # shown again, without the model
    assert flow.send(button="ownnotice:1:1") == "done"
    assert flow.send(text=OWN) == "done"
    assert flow.send(button="sendnotice:1:2") == "done"
    sent = flow.deliver()
    copies = [message for message in sent if message["text"] == FIRST_LINES + OWN]
    assert len(copies) == 10 and all(message["buttons"] == [] for message in copies)
    # BR17.13: E6 of the last copy prepares the summary, without waiting for the timer.
    assert "delivered to 10 residents. 0 could not be reached." in sent[-1]["text"]
    assert flow.call("/timer") == {"finished": 0, "left": 0}
    assert len(world.writer.asked) == 1


@pytest.mark.parametrize("is_restarted", [True, False])
def test_br17_7_a_draft_that_was_cut_off_is_written_by_the_timer(world, is_restarted):
    world.clock.move(minutes=1)  # after the start of the service
    assert world.press("notice:1", key="tg-50") is Result.MORE_WORK
    world.timer()
    assert world.writer.asked == [] and world.notices() == [(1, 1, "drafting")]  # its own call may still come
    if is_restarted:
        world.restart()  # then nobody else can be working on it
    else:
        world.clock.move(minutes=2)
    world.timer()
    assert world.notices() == [(1, 1, "unsent")] and len(world.messages("noticePreview")) == 1
    assert world.press("notice:1", key="tg-50") is Result.DONE  # the flow calls late
    world.service.router.carry_on("tg-50")
    assert len(world.writer.asked) == 1 and len(world.messages("noticePreview")) == 1


def test_br17_7_the_timer_asks_no_second_time_while_the_first_call_works(world):
    def meanwhile():
        world.writer.meanwhile = lambda: None
        world.clock.move(minutes=5)
        world.timer()

    world.writer.meanwhile = meanwhile
    world.do("notice:1")
    assert len(world.writer.asked) == 1 and world.notices() == [(1, 1, "unsent")]


def test_nfr28_copies_that_are_missing_after_a_stop_are_added_once(world):
    world.do("notice:1")
    world.store.update(  # Send has counted, and the stop came before the first copy
        world.notice().moved(
            "sending", sentAt=world.clock.now(), endKey="tg-1", recipients=("res-01", "res-02", "res-03")
        )
    )
    world.restart()
    world.timer()
    world.timer()
    assert set(world.copies()) == {account(1), account(2), account(3)}
    assert len(world.messages("notice")) == 3 and world.history().count("noticeSent") == 1


def test_br17_9_the_waiting_for_a_notice_ends_only_after_the_time_and_a_grace(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    world.clock.move(minutes=30, seconds=30)
    world.timer()
    assert len(world.all(AwaitedInput)) == 1  # a text of the last second may still be on its way
    world.clock.move(minutes=2)
    world.timer()
    assert world.all(AwaitedInput) == [] and world.notice().status == "unsent"


def test_nfr29_without_the_everyday_model_the_rest_works(world):
    """The last resort: the head writes, sends, and everyone gets it, while no model answers."""
    world.writer.meanwhile = lambda: 1 / 0
    send = world.own_notice()[0]
    assert world.do(send) is Result.DONE
    world.deliver()
    assert world.notice(1, 2).status == "finished" and len(world.copies()) == 10


def test_nfr30_forty_apartments_get_their_copies_and_one_summary():
    world = World()
    world.write(ME, "The roof is leaking")
    pattern = world.store.get(Resident, residentId="res-01")
    for number in range(11, 41):
        world.store.insert_once(
            TelegramLink(telegramAccount=account(number), residentId=f"res-{number}", linkedAt=world.clock.now())
        )
        world.store.insert_once(type(pattern)(**{**vars(pattern), "residentId": f"res-{number}"}))
    world.do("notice:1")
    assert "40 residents would get it." in world.newest("noticePreview")
    assert world.do("sendnotice:1:1") is Result.DONE
    world.deliver()
    assert len(world.copies()) == 40
    assert "delivered to 40 residents." in world.newest("noticeSummary")


def test_br8_6_no_message_about_a_notice_stays_open(world):
    for value in ("notice:1", "ownnotice:1:1", "dropnotice:1:1", "sendnotice:1:1"):
        world.do(value)
    assert {handled.status for handled in world.all(HandledMessage)} == {"finished"}
    assert world.service.open_work.timer() == (0, 0)


def test_br17_7_a_draft_that_is_cut_off_again_and_again_ends_without_words(world):
    def cut_off():
        raise Stopped

    world.writer.meanwhile = cut_off
    world.clock.move(minutes=1)
    world.press("notice:1", key="tg-50")
    with pytest.raises(Stopped):
        world.service.router.carry_on("tg-50")
    for _ in range(4):
        world.restart()
        try:
            world.timer()
        except Stopped:
            pass
    assert len(world.writer.asked) == MAX_ATTEMPTS and world.notices() == [(1, 1, "noDraft")]
    assert "there is no draft" in world.newest("noticePreview")
    assert {handled.status for handled in world.all(HandledMessage)} == {"finished"}
