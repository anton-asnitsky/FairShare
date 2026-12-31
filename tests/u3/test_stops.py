"""NFR9, BR12.2, BR13.16: a stop after every single save of workflows 19 to 25, and everything twice (step 12).

As in tests/u1/test_stops_and_repeats.py: each scenario runs once without a stop, and then again for
save 1, 2, 3 and so on. The end result must be the same every time.
"""

from functools import partial

import pytest

from fairshare.conversation_router import Result
from fairshare.model import IncomingText
from fairshare.record_store import StoreError
from tests.u1.helpers import HEAD
from tests.u1.test_stops_and_repeats import FaultyStorage, Stopped, at_once, differences
from tests.u3.world import BOTH, GATE, ME, MINE, OTHER, ROOF_4400, World


def text(key, content, sender=ME):
    """E1 and E2. The flow repeats the first call with the same key until it knows the result."""

    def step(world):
        if world.submit(sender, content, key=key) is Result.MORE_WORK:
            world.service.router.carry_on(key)

    return step


def press(key, value, sender=ME):
    def step(world):
        if world.press(value, sender, key) is Result.MORE_WORK:
            world.service.router.carry_on(key)

    return step


def after(**time):
    """Time passes, then the timer runs. Repeated without moving the clock again."""
    moved = []

    def step(world):
        if world not in moved:
            moved.append(world)
            world.clock.move(**time)
        world.timer()

    return step


def deliver(world):
    world.deliver()


SCENARIOS = {
    "questions of every kind": [
        text("tg-1", "The roof is leaking"),
        text("tg-2", GATE),
        text("tg-3", MINE),
        text("tg-4", ROOF_4400),
        text("tg-5", "Tell me a joke"),
        deliver,
    ],
    "unsure: fault, question, a wrong and a second press": [
        text("tg-1", "Lift?"),
        press("tg-2", "fault:tg-1", OTHER),
        press("tg-3", "fault:tg-1"),
        press("tg-4", "question:tg-1"),
        text("tg-5", BOTH),
        deliver,
        press("tg-6", "question:tg-5"),
    ],
    "unsure and nobody presses": [
        text("tg-1", "Lift?"),
        deliver,
        after(minutes=33),
        press("tg-2", "question:tg-1"),
    ],
    "a question and an unsure text while the place is awaited": [
        text("tg-1", "There's a leak"),
        text("tg-2", GATE),
        text("tg-3", "Roof?"),
    ],
    "another fault while the place is awaited": [
        text("tg-1", "There's a leak"),
        text("tg-2", "the lobby light is broken"),
    ],
    "no model, also for the place, and nothing at all": [
        text("tg-1", "The lift is broken"),
        text("tg-2", "There's a leak"),
        text("tg-3", "The model is down"),
        text("tg-4", "Good morning"),
    ],
    "an answer about the place and the 30 minutes": [
        text("tg-1", "There's a leak"),
        text("tg-2", "on the roof"),
        after(minutes=33),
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
    for _ in range(4):
        world.timer()
    world.deliver()
    world.timer()  # empties what was delivered
    return world.snapshot(), storage.hit


@pytest.mark.parametrize("mode", ["stop", "stop, then the timer first", "not saved", "saved, but no answer"])
@pytest.mark.parametrize("name", SCENARIOS)
def test_nfr9_the_end_result_is_the_same_after_every_single_save(name, mode):
    expected, _ = run(SCENARIOS[name])
    assert all("'status': 'done'" in record for record in expected["IncomingText"])
    number, hit = 0, True
    while hit:
        number += 1
        result, hit = run(SCENARIOS[name], number, mode)
        assert differences(result, expected) == [], f"{mode} at save {number}"
    assert number > 8


@pytest.mark.parametrize("answer", ["on the roof", "the lobby light is broken"])
def test_fr12_15_a_stop_after_the_route_and_a_restart_after_the_30_minutes(answer):
    world = World()
    world.write(ME, "There's a leak", key="tg-1")
    world.submit(ME, answer, key="tg-2")
    world.service.router._texts.sort("tg-2")  # the route is saved, and then the PC is off for an hour
    assert world.text("tg-2").route == "placeAnswer"
    world.clock.move(hours=1)
    world.restart()
    world.clock.move(minutes=3)
    world.timer()
    if answer == "on the roof":
        assert world.about_case(1)[1:] == ("roof", None, "leak") and world.case(2) is None
    else:
        assert world.about_case(1)[1:] == ("unknown", None, "leak")
        assert world.about_case(2)[1:] == ("lobby", None, "brokenLight")


@pytest.mark.parametrize("round_", range(10))
def test_nfr8_every_text_and_press_twice_at_once(round_):
    world, expected = World(), World()
    for step in [
        text("tg-1", "Lift?"),
        press("tg-2", "fault:tg-1"),
        text("tg-3", GATE),
        text("tg-4", "There's a leak"),
        text("tg-5", "on the roof"),
    ]:
        at_once(partial(step, world), partial(step, world))
        step(world)
        step(expected)
    assert world.snapshot() == expected.snapshot()
    assert len(world.messages("answer")) == 1


def test_br13_2_two_questions_at_once_cannot_both_be_the_last():
    for _ in range(10):
        world = World()
        for _ in range(9):
            world.ask(GATE)
        at_once(*(partial(text(f"tg-{key}", GATE), world) for key in (101, 102, 103)))
        assert [result for _, result in world.questions()].count("answered") == 10
        assert len(world.messages("questionLimit")) == 2


def test_br12_10_two_answers_about_the_place_at_once():
    for _ in range(10):
        world = World()
        world.write(ME, "There's a leak", key="tg-1")
        at_once(
            partial(text("tg-11", "on the roof"), world),
            partial(text("tg-12", "the lobby light is broken"), world),
        )
        world.clock.move(minutes=3)
        for _ in range(3):
            world.timer()
        found = {(case.place, case.fault) for case in map(world.case, (1, 2)) if case}
        # Whichever came first is judged first; nothing is lost and nothing comes twice.
        assert ("lobby", "brokenLight") in found and len(found) == 2
        assert {t.status for t in world.all(IncomingText)} == {"done"}


def test_br12_6_two_different_presses_at_once_give_one_result():
    for _ in range(10):
        world = World()
        world.write(ME, "Roof?", key="tg-1")
        at_once(partial(press("tg-2", "fault:tg-1"), world), partial(press("tg-3", "question:tg-1"), world))
        assert (world.case() is None) != (world.reply_to("tg-1") is None)
        assert world.press("fault:tg-1", HEAD) is Result.REFUSED
