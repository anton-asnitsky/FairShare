"""BR11.2, BR11.3, BR11.4, NFR8, NFR9: a stop after every single save, and the same request twice.

Each scenario runs once without a stop. Then it runs again for save 1, 2, 3 and so on: the storage
stops there, a new service starts on the same data, the interrupted step comes again, and the rest
follows. The end result must be the same every time.
"""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Barrier

import pytest

from fairshare.conversation_router import Result
from fairshare.model import Case, HandledMessage
from fairshare.record_store import OutcomeUnknown, RecordStore, StoreError, StoreUnavailable
from fairshare.record_store.memory import MemoryStore
from tests.u1.helpers import HEAD, account, loaded_store
from tests.u1.world import World, reading

ME = account(4)
LOADED = loaded_store()


def new_world():
    """Loading takes most of the time, so the loaded stores are copied."""
    copies = []
    for loaded in (LOADED.tables, LOADED.private):
        copy = MemoryStore(loaded.name)
        for name, rows in loaded.tables.items():
            copy.tables[name] = {f"loaded {row_id}": dict(row) for row_id, row in rows.items()}
        copies.append(copy)
    world = World(RecordStore(*copies))
    world.stopped_at = None
    return world


class Stopped(BaseException):
    """The process is gone. Nothing may catch this."""


class FaultyStorage:
    """Does something at save number n, counted over both stores."""

    def __init__(self, store, number, mode):
        self.count = 0
        self.hit = False
        for part in (store.tables, store.private):
            for name in ("_insert", "_update", "_delete"):
                setattr(part, name, self._wrap(getattr(type(part), name).__get__(part), number, mode))
        self.parts = (store.tables, store.private)

    def _wrap(self, save, number, mode):
        def faulty(*args):
            self.count += 1
            if self.count != number:
                return save(*args)
            self.hit = True
            if mode == "not saved":
                raise StoreUnavailable("The tables do not answer.")
            save(*args)
            raise Stopped if mode.startswith("stop") else OutcomeUnknown("No answer came.")

        return faulty

    def repair(self):
        for part in self.parts:
            for name in ("_insert", "_update", "_delete"):
                delattr(part, name)


# --- Scenarios: lists of steps, each a function that can be repeated -----------------------------


def text(key, content, sender=ME):
    """E1 for a text, and E2."""

    def step(world):
        result = world.submit(sender, content, key=key)
        if result is Result.MORE_WORK:
            world.service.router.carry_on(key)

    return step


AGAIN = "-again"


def press(key, value):
    """A press. If nothing of it was saved, the head is asked to look at the case and presses again: a new key."""

    def step(world):
        saved = world.stopped_at
        if world.press(value, key=key) is Result.NOT_SAVED:
            assert saved, "only a press that was stopped can end like this"
            before, stopped = saved
            assert without_presses(stopped) == without_presses(before), "something of it was saved"
            world.press(value, key=key + AGAIN)

    return step


def without_presses(snapshot):
    """Also without a ClosingNotice: it is saved just before the case is closed, and counts for nothing until then."""
    handled = [m for m in snapshot["HandledMessage"] if "'button'" not in m]
    return {**snapshot, "HandledMessage": handled, "ClosingNotice": []}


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
    "shared with a question, a wrong price, a change and two cancels": [
        text("a", "There's a leak"),
        text("b", "on the roof"),
        press("c", "approve:1:1"),
        press("d", "price:1:1"),
        text("e", "about 4000", HEAD),
        text("f", "4400", HEAD),
        press("g", "change:1:1"),
        text("h", "3700", HEAD),
        press("i", "cancelsplit:1:2"),
        press("j", "price:1:1"),
        press("k", "cancelprice:1:1"),
        press("l", "price:1:1"),
        text("m", "4,400.05", HEAD),
        press("n", "confirm:1:3"),
        press("o", "close:1"),
        deliver,
    ],
    "an answer that is a new report, and two rejections": [
        text("a", "There's a leak"),
        text("b", "the lobby light is broken"),
        press("c", "reject:1:1"),
        press("d", "approve:2:1"),
        press("e", "price:2:1"),
        text("f", "100", HEAD),
        press("g", "reject:2:1"),
    ],
    "an answer that is a new report with its own question": [
        text("a", "There's a leak"),
        text("b", "a light is broken"),
        text("c", "in the lobby"),
        press("d", "approve:2:1"),
    ],
    "private and covered": [
        text("a", "A pipe burst in apartment 6 and it leaks into my flat"),
        press("b", "approve:1:1"),
        press("c", "close:1"),
        text("d", "The lift doors open slowly"),
        press("e", "approve:2:1"),
    ],
    "no answer, no help, no model and nobody known": [
        text("a", "There's a leak"),
        after(minutes=33),
        text("b", "Water is dripping somewhere"),
        text("c", "no idea, but the leak is getting worse"),
        text("d", "The model is down"),
        text("e", "Good morning", account(99)),
        press("f", "approve:1:1"),
        press("g", "reject:1:1"),
    ],
}


def run(steps, number=0, mode="stop"):
    """Gives the end result, and whether save number n was reached."""
    world = new_world()
    storage = FaultyStorage(world.store, number, mode)
    for step in steps:
        before = world.snapshot() if number and not storage.hit else None
        try:
            step(world)
        except Stopped:
            storage.repair()
            world.stopped_at = (before, world.snapshot())
            world.restart()
            if mode == "stop, then the timer first":
                world.timer()
            step(world)
        except StoreError:  # the flow tries once more with the same key
            step(world)
    if not (storage.hit and mode.startswith("stop")):
        storage.repair()
    world.clock.move(minutes=3)  # what was left over is finished by the timer
    for _ in range(3):
        world.timer()
    world.deliver()
    return as_if_pressed_once(world.snapshot()), storage.hit


def as_if_pressed_once(snapshot):
    """Leaves out a press that ended as "not saved", and gives the second one its key."""
    pressed_again = {name: [r.replace(AGAIN, "") for r in records] for name, records in snapshot.items()}
    handled = [m for m in pressed_again["HandledMessage"] if not ("'button'" in m and "'notSaved'" in m)]
    return {**pressed_again, "HandledMessage": handled}


def differences(result, expected):
    return [
        (sign, record)
        for name in {**expected, **result}
        for sign, left, right in (("too much", result, expected), ("missing", expected, result))
        for record in left.get(name, [])
        if left[name].count(record) > right.get(name, []).count(record)
    ]


@pytest.mark.parametrize("mode", ["stop", "stop, then the timer first", "not saved", "saved, but no answer"])
@pytest.mark.parametrize("name", SCENARIOS)
def test_nfr9_the_end_result_is_the_same_after_every_single_save(name, mode):
    steps = SCENARIOS[name]
    expected, _ = run(steps)
    number, hit = 0, True
    while hit:
        number += 1
        result, hit = run(steps, number, mode)
        assert differences(result, expected) == [], f"{mode} at save {number}"
    assert number > 20


def test_the_stop_really_leaves_half_finished_work():
    """Shows that the test above can fail: without finishing open work the result is different."""
    world = new_world()
    world.write(ME, "The roof is leaking")
    storage = FaultyStorage(world.store, 2, "stop")
    with pytest.raises(Stopped):
        world.press("approve:1:1")
    storage.repair()
    assert (world.proposal().status, world.case().state) == ("approved", "waitingForDecision")
    world.restart()
    assert world.case().state == "waitingForPrice"


# --- The same request twice at once --------------------------------------------------------------


def at_once(*calls):
    """Starts all calls at the same moment, in threads."""
    barrier = Barrier(len(calls))

    def start(call):
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return [future.result() for future in [pool.submit(start, call) for call in calls]]


@pytest.mark.parametrize("round_", range(20))
def test_nfr8_two_identical_requests_at_once_and_a_repeat(round_):
    world, expected = new_world(), new_world()
    for step in [
        text("a", "There's a leak"),
        text("b", "on the roof"),
        press("c", "approve:1:1"),
        press("d", "price:1:1"),
        text("e", "4400", HEAD),
        press("f", "confirm:1:1"),
    ]:
        at_once(partial(step, world), partial(step, world))
        step(world)
        step(expected)
    assert world.snapshot() == expected.snapshot()
    assert len(world.charges()) == 10


def test_br8_6_confirm_and_reject_at_once_give_one_result():
    for _ in range(20):
        world = new_world()
        world.shown_shares(ME)
        results = at_once(
            partial(world.press, "confirm:1:1", key="x"),
            partial(world.press, "reject:1:1", key="y"),
        )
        assert sorted(results) == ["done", "refused"]
        decided = world.case().state == "decided"
        assert len(world.charges()) == (10 if decided else 0)
        assert len(world.messages("buttonRefused")) == 1


def test_r15_a_judgement_made_meanwhile_wins():
    """The report was finished while the model was still thinking about it."""
    world = new_world()

    def slow(text_, apartment):
        world.reader.read = lambda *_: reading("lobby", "brokenLight")
        world.service.router._texts._busy.clear()  # as if another process had no idea of this one
        world.service.router.carry_on("a")
        return reading("roof", "leak")

    world.reader.read = slow
    world.submit(ME, "Something", key="a")
    world.service.router.carry_on("a")
    assert [(c.place, c.fault) for c in world.all(Case)] == [("lobby", "brokenLight")]


DIFFERENT = ("The roof is leaking", "the lobby light is broken", "The lift doors open slowly")  # no joining (BR6.1)


def test_nfr8_reports_at_once_get_their_own_case_numbers():
    world = new_world()
    for n in range(1, 11):
        world.reader.answers[f"A pipe burst in apartment {n}"] = reading("insideApartment", "burstPipe", n)
    calls = [lambda n=n: world.write(account(n), f"A pipe burst in apartment {n}", key=f"tg-{n}") for n in range(1, 11)]
    at_once(*calls)
    assert sorted(c.caseId for c in world.all(Case)) == list(range(1, 11))
    assert {h.result for h in world.all(HandledMessage)} == {"done"}


def test_br11_3_the_timer_lets_others_in_between_two_cases():
    world = new_world()
    for content in DIFFERENT[:2]:
        world.write(ME, content)
    recovery, seen = world.service.router._cases.recovery, []
    complete = recovery.complete

    def free():
        with ThreadPoolExecutor(1) as other:
            return other.submit(lambda: world.store._change.acquire(timeout=0.1) and not world.store._change.release())

    def watched(file):
        seen.append(file.case_id)
        assert free().result() is False  # nobody changes this case meanwhile
        complete(file)

    recovery.complete = watched
    real_try = world.service.open_work._try

    def between(*args, **options):
        assert free().result() is True
        return real_try(*args, **options)

    world.service.open_work._try = between
    world.timer()
    assert seen == [1, 2]


def test_br11_4_a_finished_case_is_left_alone_after_a_pass_that_found_nothing():
    world = new_world()
    for content in DIFFERENT:
        world.write(ME, content)
    world.press("reject:1:1")
    world.press("reject:2:1")
    event = next(iter(world.store.tables.tables["CaseEvent"]))
    del world.store.tables.tables["CaseEvent"][event]  # the first line of case 1 was not saved
    recovery, seen = world.service.router._cases.recovery, []
    complete = recovery.complete
    recovery.complete = lambda file: (seen.append(file.case_id), complete(file))
    for _ in range(3):
        world.timer()
    assert seen == [1, 2, 3, 1, 3, 3]
    assert world.history(1).count("reported") == 1


def test_br11_4_one_broken_case_does_not_stop_the_others(capture_logs):
    world = new_world()
    world.write(ME, "The roof is leaking")
    world.submit(account(5), "the lobby light is broken", key="b")
    proposals = world.store.tables.tables["Proposal"]
    next(iter(proposals.values()))["payer"] = "nobody"  # damaged by hand
    world.clock.move(minutes=2)
    world.timer()
    assert world.store.get(Case, caseId=2).currentProposalId == "p-2-1"
    assert "DamagedData" in capture_logs()
    event = next(k for k, row in world.store.tables.tables["CaseEvent"].items() if row["caseId"] == 2)
    del world.store.tables.tables["CaseEvent"][event]
    world.restart()  # the start does not stop at the damaged case either
    assert sorted(world.history(2)) == ["proposed", "reported"]
