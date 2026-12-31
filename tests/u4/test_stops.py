"""NFR28: a stop after every single save of workflows 29 to 33, and everything twice.

As in tests/u1/test_stops_and_repeats.py: each scenario runs once without a stop, and then again for
save 1, 2, 3 and so on. The end result must be the same every time.
"""

from functools import partial

import pytest

from fairshare.conversation_router import Result
from fairshare.model import ClosingNotice, Emergency, Notice, ReminderDay
from fairshare.record_store import StoreError
from tests.u1.test_stops_and_repeats import AGAIN, FaultyStorage, Stopped, at_once, differences
from tests.u3.test_stops import after, deliver, text
from tests.u4.world import HEAD, ME, OTHER, OWN, World, account

GAS = "The gas is off on Tuesday, call 054-1234567"
ROOF = "The roof is leaking"


def press(key, value):
    """A press, and E2. If it is over without a result, the head is asked to look and presses again: a new key."""

    def step(world):
        for name in (key, key + AGAIN):
            result = world.press(value, key=name)
            if result is Result.MORE_WORK:
                world.service.router.carry_on(name)
            if result is not Result.NOT_SAVED:
                return
        raise AssertionError("a second press was lost too")

    return step


def emergency(key, content):
    return lambda world: world.emergency(key, content, account=HEAD)


def a_minute_later(world):
    """The timer comes every minute, so what it could not save it does in the next one."""
    world.timer()


def no_draft(world):
    world.writer.answer = None


def decided(*reports):
    return [
        *(text(f"tg-{number}", ROOF, sender) for number, sender in enumerate(reports, 1)),
        press("tg-11", "approve:1:1"),
        press("tg-12", "price:1:1"),
        text("tg-13", "4400", HEAD),
        press("tg-14", "confirm:1:1"),
    ]


SCENARIOS = {
    "a draft, too long a text, an own one, Send and the summary": [
        text("tg-1", ROOF),
        press("tg-20", "notice:1"),
        press("tg-21", "ownnotice:1:1"),
        text("tg-22", "x" * 3001, HEAD),
        text("tg-23", OWN, HEAD),
        press("tg-24", "notice:1"),
        press("tg-25", "sendnotice:1:2"),
        deliver,
    ],
    "an outdated draft, a new one, Discard, and a text for nothing": [
        text("tg-1", ROOF),
        press("tg-20", "notice:1"),
        press("tg-21", "approve:1:1"),
        press("tg-22", "price:1:1"),
        text("tg-23", "4400", HEAD),
        press("tg-24", "confirm:1:1"),
        press("tg-25", "sendnotice:1:1"),
        press("tg-26", "notice:1"),
        press("tg-27", "dropnotice:2:1"),
        press("tg-28", "notice:1"),
        press("tg-29", "ownnotice:3:1"),
        press("tg-30", "sendnotice:3:1"),
        text("tg-31", OWN, HEAD),
        deliver,
    ],
    "no draft, an own text with an emergency word, and Send": [
        no_draft,
        text("tg-1", ROOF),
        press("tg-20", "notice:1"),
        press("tg-21", "ownnotice:1:1"),
        emergency("tg-22", GAS),
        press("tg-23", "sendnotice:1:2"),
        deliver,
    ],
    "an unsent notice when the case is rejected": [
        text("tg-1", ROOF),
        press("tg-20", "notice:1"),
        press("tg-21", "reject:1:1"),
        press("tg-22", "sendnotice:1:1"),
        press("tg-23", "notice:1"),
        deliver,
    ],
    "Close with a late report and an unsent notice": [
        *decided(ME, OTHER),
        text("tg-15", ROOF, account(9)),
        press("tg-20", "notice:1"),
        press("tg-21", "close:1"),
        deliver,
    ],
    "a reminder on two days": [
        a_minute_later,
        a_minute_later,
        text("tg-1", ROOF),
        text("tg-2", "The lift doors open slowly"),
        press("tg-20", "approve:2:1"),
        after(hours=25),
        a_minute_later,
        press("tg-21", "notice:2"),
        after(hours=24),
        a_minute_later,
        deliver,
    ],
}


def run(steps, number=0, mode="stop"):
    """Gives the end result, and whether save number n was reached."""
    world = World()
    storage = FaultyStorage(world.store, number, mode)
    for step in steps:
        try:
            step(world)
        except Stopped:
            storage.repair()
            world.restart()
            if mode == "stop, then the timer first":
                world.timer()
            step(world)
        except StoreError:  # the flow tries once more with the same key
            step(world)
    if not (storage.hit and mode.startswith("stop")):
        storage.repair()
    world.clock.move(minutes=3)
    for _ in range(3):
        world.timer()
    world.deliver()
    world.timer()
    return as_if_pressed_once(world.snapshot()), storage.hit


def as_if_pressed_once(snapshot):
    """Leaves out a press that ended as "not saved", and gives the second one its key."""
    renamed = {name: [record.replace(AGAIN, "") for record in records] for name, records in snapshot.items()}
    handled = [m for m in renamed["HandledMessage"] if not ("utton'" in m and "'notSaved'" in m)]
    return {**renamed, "HandledMessage": handled}


@pytest.mark.parametrize("mode", ["stop", "stop, then the timer first", "not saved", "saved, but no answer"])
@pytest.mark.parametrize("name", SCENARIOS)
def test_nfr28_the_end_result_is_the_same_after_every_single_save(name, mode):
    expected, _ = run(SCENARIOS[name])
    number, hit = 0, True
    while hit:
        number += 1
        result, hit = run(SCENARIOS[name], number, mode)
        assert differences(result, expected) == [], f"{mode} at save {number}"
    assert number > 15


def test_the_scenarios_reach_what_they_are_about():
    results = {name: run(steps)[0] for name, steps in SCENARIOS.items()}
    copies = [sum("'kind': 'notice'" in message for message in r["OutgoingMessage"]) for r in results.values()]
    assert copies == [10, 10, 10, 0, 0, 0]
    closing = results["Close with a late report and an unsent notice"]["OutgoingMessage"]
    assert sum("'kind': 'closing'" in message for message in closing) == 3
    reminders = results["a reminder on two days"]["OutgoingMessage"]
    assert sum("'kind': 'reminder'" in message for message in reminders) == 2


# --- A stop just before and just after a press counts (BR17.11) ----------------------------------


@pytest.mark.parametrize("value", ["sendnotice:1:1", "dropnotice:1:1", "ownnotice:1:1"])
def test_br17_11_an_interrupted_press_counts_whole_or_never(value):
    number, seen = 0, set()
    while True:
        number += 1
        world = World()
        world.write(ME, ROOF)
        world.do("notice:1")
        storage = FaultyStorage(world.store, number, "stop")
        try:
            world.press(value, key="tg-50")
        except Stopped:
            storage.repair()
        if not storage.hit:
            break
        world.clock.move(hours=1)  # nobody presses again
        world.restart()
        for _ in range(2):
            world.timer()
        notice, waits = world.notice(), len(world.awaited())
        known = world.press(value, key="tg-50")  # only now the same press comes again
        if known is Result.NOT_SAVED:
            assert (notice.status, len(world.copies()), waits) == ("unsent", 0, 0), number
        seen.add((known, notice.status, len(world.copies())))
    counted = {"send": ("finished", "sending"), "drop": ("discarded",), "ownn": ("unsent",)}[value[:4]]
    assert {result for result, *_ in seen} >= {Result.DONE, Result.NOT_SAVED} or number <= 3
    for result, status, copies in seen:
        if result is Result.DONE:
            assert status in counted and copies == (10 if value.startswith("send") else 0)


@pytest.mark.parametrize("mode", ["stop", "not saved"])
def test_br17_16_after_the_retry_of_the_flow_both_are_saved_or_neither(mode):
    """The flow sends the same message once more. Whatever was saved before, both are there then."""
    number = 0
    while True:
        number += 1
        world = World()
        world.write(ME, ROOF)
        world.do("notice:1")
        world.do("ownnotice:1:1")
        storage = FaultyStorage(world.store, number, mode)
        try:
            world.emergency("tg-70", GAS, account=HEAD)
        except Stopped, StoreError:
            storage.repair()
            world.restart()
            has_notice = world.store.get(Notice, originKey="tg-70") is not None
            assert world.all(Emergency) or not has_notice  # never a notice that nobody was warned about
        if not storage.hit:
            break
        world.emergency("tg-70", GAS, account=HEAD)
        assert len(world.all(Emergency)) == 1 and world.notice(1, 2).text.endswith(GAS)
        assert world.notices() == [(1, 1, "replaced"), (1, 2, "unsent")] and world.awaited() == []
    assert number > 4


def test_br18_1_br18_2_a_stop_after_every_save_of_close():
    number, before = 0, set()
    while True:
        number += 1
        world = World()
        for step in decided(ME, OTHER):
            step(world)
        storage = FaultyStorage(world.store, number, "stop")
        try:
            world.press("close:1", key="tg-60")
        except Stopped:
            storage.repair()
        if not storage.hit:
            break
        world.restart()
        world.timer()
        closed = world.case().state == "closed"
        before.add(closed)
        assert len(world.messages("closing")) == (2 if closed else 0), number
        if closed:
            assert world.store.get(ClosingNotice, caseId=1).finishedAt and world.history()[-1] == "closingSent"
        assert len(world.charges()) == 10
    assert before == {True, False}


def test_br19_4_a_stop_between_the_message_and_the_day_gives_no_second_reminder():
    world = World()
    world.write(ME, ROOF)
    world.clock.move(hours=25)
    storage = FaultyStorage(world.store, 1, "stop")
    with pytest.raises(Stopped):
        world.timer()
    storage.repair()
    assert len(world.messages("reminder")) == 1 and world.all(ReminderDay) == []
    world.restart()
    world.timer()
    assert len(world.messages("reminder")) == 1 and [day.result for day in world.all(ReminderDay)] == ["sent"]


@pytest.mark.parametrize("round_", range(10))
def test_nfr28_every_press_and_text_twice_at_once(round_):
    world, expected = World(), World()
    for step in [
        text("tg-1", ROOF),
        press("tg-20", "notice:1"),
        press("tg-21", "ownnotice:1:1"),
        text("tg-22", OWN, HEAD),
        press("tg-23", "sendnotice:1:2"),
        press("tg-24", "notice:1"),
        press("tg-25", "dropnotice:2:1"),
    ]:
        at_once(partial(step, world), partial(step, world))
        step(world)
        step(expected)
    assert world.snapshot() == expected.snapshot()
    assert len(world.messages("notice")) == 10


def test_br17_11_send_and_discard_at_once_give_one_result():
    for _ in range(20):
        world = World()
        world.write(ME, ROOF)
        world.do("notice:1")
        results = at_once(
            partial(world.press, "sendnotice:1:1", key="x"), partial(world.press, "dropnotice:1:1", key="y")
        )
        assert sorted(results) == ["done", "refused"]
        assert len(world.copies()) == (10 if world.notice().status == "sending" else 0)
