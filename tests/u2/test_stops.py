"""BR11.15, NFR8, NFR9: a stop after every single save of Correct, joining and changed shares.

The way of working is that of tests/u1/test_stops_and_repeats.py: each scenario runs once without a
stop, and then with a stop at save 1, 2, 3 and so on. The end result must be the same every time.
"""

import pytest

from fairshare.model import Case, HandledMessage, Report
from fairshare.record_store import RecordStore, StoreError
from fairshare.record_store.memory import MemoryStore
from tests.u1.helpers import HEAD, STRANGER, account
from tests.u1.test_stops_and_repeats import (
    AGAIN,
    LOADED,
    FaultyStorage,
    Stopped,
    as_if_pressed_once,
    differences,
    text,
    without_presses,
)
from tests.u2.world import PretendedSuggester, World, address

ME, OTHER, THIRD = account(4), account(7), account(9)
MODES = ["stop", "stop, then the timer first", "not saved", "saved, but no answer"]


def new_world(asks):
    copies = []
    for loaded in (LOADED.tables, LOADED.private):
        copy = MemoryStore(loaded.name)
        for name, rows in loaded.tables.items():
            copy.tables[name] = {f"loaded {row_id}": dict(row) for row_id, row in rows.items()}
        copies.append(copy)
    world = World(RecordStore(*copies), suggester=PretendedSuggester() if asks else None)
    world.register_addresses()
    world.stopped_at = None
    return world


def press(key, value):
    """A press with E2. If nothing of it was saved, the head looks at the case and presses again."""

    def step(world):
        saved = world.stopped_at
        if world.do(value, key=key) == "not_saved":
            assert saved, "only a press that was stopped can end like this"
            before, stopped = saved
            assert without_presses(stopped) == without_presses(before), "something of it was saved"
            world.do(value, key=key + AGAIN)

    return step


def presses(name, *values):
    return [press(f"{name}{number}", value) for number, value in enumerate(values)]


def lists(name, about, place, fault):
    steps = [f"correct:{about}", f"fixplace:{about}", f"setplace:{about}:{place}", f"setfault:{about}:{fault}"]
    return presses(name, *steps)


def payer(name, about, value):
    return presses(name, f"correct:{about}", f"fixpayer:{about}", f"setpayer:{about}:{value}")


def say(key, content):
    return text(key, content, HEAD)


def new(key, content):
    """The first text of somebody who is not signed in."""
    return text(key, content, STRANGER)


def emergency(key, sender):
    return lambda world: world.emergency(key, "I smell gas", sender)


def open_case(key, of, alert_text=""):
    return lambda world: world.open_case(of, key, alert_text=alert_text)


ALERT = """To the committee head
EMERGENCY MESSAGE
No case is open yet. Press "Open a case" to open one.
From: apartment 9

Smoke in the cellar"""
ROOF, LIGHT = "The roof is leaking", "the lobby light is broken"

SCENARIOS = {
    "an approved shared case that waits for a price, with covered chosen": [  # R-19
        text("a", ROOF),
        press("b", "approve:1:1"),
        press("c", "price:1:1"),
        *payer("d", "1:1", "covered"),
        say("e", "The roofer agreed"),
        press("f", "approve:1:2"),
    ],
    "shown shares, another place, a second price": [
        text("a", ROOF),
        press("b", "approve:1:1"),
        press("c", "price:1:1"),
        say("d", "4400"),
        *lists("e", "1:1", "lobby", "brokenLight"),
        say("f", "x" * 501),
        say("g", "Wrong place"),
        press("h", "approve:1:2"),
        press("i", "price:1:2"),
        say("j", "880"),
        press("k", "confirm:1:2"),
    ],
    "unknown values filled in, nothing changed, and a cancelled change": [
        text("a", "The model is down"),
        *presses(
            "b", "correct:1:1", "fixplace:1:1", "setplace:1:1:insideApartment", "setapt:1:1:6", "setfault:1:1:burstPipe"
        ),
        *lists("c", "1:2", "keep", "keep"),
        *payer("d", "1:2", "covered"),
        press("e", "canceldraft:1:2"),
        press("f", "approve:1:2"),
    ],
    "the model is asked for a new case and after a correction": [
        text("a", "Pests in the lobby"),
        *lists("b", "1:1", "garden", "keep"),
        say("c", "They live in the garden"),
        press("d", "reject:1:2"),
    ],
    "reports that join, before and after the decision": [
        text("a", ROOF),
        text("b", "The roof is leaking badly", OTHER),
        press("c", "approve:1:1"),
        press("d", "price:1:1"),
        say("e", "4400"),
        press("f", "confirm:1:1"),
        text("g", ROOF, THIRD),
        press("h", "close:1"),
    ],
    "a corrected case joins another one": [
        text("a", ROOF),
        text("b", LIGHT, OTHER),
        text("c", LIGHT, THIRD),
        press("d", "approve:2:1"),
        press("e", "price:2:1"),
        say("f", "880"),
        *lists("g", "2:1", "roof", "leak"),
        say("h", "It is the same leak"),
        press("i", "confirm:2:1"),
        press("j", "approve:1:1"),
        press("k", "price:1:1"),
        say("l", "4400"),
        press("m", "confirm:1:1"),
    ],
    "changed shares, twice wrong and then right, and a new price": [
        text("a", ROOF),
        press("b", "approve:1:1"),
        press("c", "price:1:1"),
        say("d", "4400"),
        press("e", "shares:1:1"),
        say("f", "3: 500"),
        say("g", "3: 400\n4: 300"),
        say("h", "They agreed"),
        press("i", "change:1:2"),
        say("j", "3700"),
        press("k", "shares:1:3"),
        press("l", "canceldraft:1:3"),
        press("m", "confirm:1:3"),
    ],
    "changes that end with reject and with cancel": [
        text("a", ROOF),
        press("b", "approve:1:1"),
        press("c", "price:1:1"),
        say("d", "4400"),
        press("e", "shares:1:1"),
        say("f", "3: 400\n4: 300"),
        press("g", "cancelsplit:1:1"),
        *payer("h", "1:1", "covered"),
        press("i", "reject:1:1"),
    ],
    "signing in with a new address, a wrong and a right code": [  # workflow 12
        new("a", "Hello"),
        new("b", address(4)),
        new("c", address(4)),
        new("d", "999999"),
        new("e", "100002"),
        new("f", "100002"),
        new("g", ROOF),
    ],
    "signing in with an unknown address, and too often": [
        new("a", "nobody@mail.example"),
        new("b", "100001"),
        new("c", "nobody@mail.example"),
        new("d", "nobody@mail.example"),
        new("e", address(4)),
        new("f", ROOF),
    ],
    "emergencies, one of them only in its alert": [  # workflows 13 and 14
        emergency("tg-1", ME),
        open_case("a", "tg-1"),
        open_case("b", "tg-1"),
        open_case("c", "tg-2", ALERT),
        open_case("d", "tg-3"),
        press("e", "reject:2:1"),
    ],
    "an emergency case that joins": [  # R-13
        text("a", ROOF, OTHER),
        emergency("tg-1", ME),
        open_case("b", "tg-1"),
        *lists("c", "2:1", "roof", "leak"),
        say("d", "It is the same leak"),
        open_case("e", "tg-1"),
    ],
}


def run(name, number=0, mode="stop"):
    """Gives the end result, and whether save number n was reached."""
    world = new_world(asks="the model" in name)
    storage = FaultyStorage(world.store, number, mode)
    for step in SCENARIOS[name]:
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
    world.clock.move(minutes=3)
    for _ in range(4):
        world.timer()
    assert world.timer() == (0, 0)
    world.deliver()
    return as_if_pressed_once(world.snapshot()), storage.hit


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("name", SCENARIOS)
def test_br11_15_nfr9_the_end_result_is_the_same_after_every_single_save(name, mode):
    expected, _ = run(name)
    number, hit = 0, True
    while hit:
        number += 1
        result, hit = run(name, number, mode)
        assert differences(result, expected) == [], f"{mode} at save {number}"
    assert number > 20


def test_nfr9_the_old_payer_never_comes_back():
    """R-19: looks into every half-finished state, not only at the end."""
    number, hit = 0, True
    while hit:
        number += 1
        world = new_world(asks=False)
        for step in SCENARIOS["an approved shared case that waits for a price, with covered chosen"][:-2]:
            step(world)
        storage = FaultyStorage(world.store, number, "stop")
        try:
            world.say("The roofer agreed", key="e")
        except Stopped:
            storage.repair()
        hit = storage.hit
        decided = world.draft() is None or world.draft().decidedAt
        world.restart()
        assert world.messages("decision") == [] and world.charges() == {}
        if decided and world.all_corrected():
            assert (world.proposal().payer, world.case().state) == ("covered", "waitingForDecision")
        else:
            assert (world.proposal().payer, world.case().state) == ("shared", "waitingForPrice")
    assert number > 8


def test_br11_15_a_stop_before_the_deciding_save_leaves_everything_as_it_was():
    world = new_world(asks=False)
    world.write(ME, ROOF)
    world.choose_payer("covered")
    before = world.case(), world.proposal(), world.draft()
    storage = FaultyStorage(world.store, 1, "stop")  # save 1 is the key of the message, the decision comes after it
    with pytest.raises(Stopped):
        world.say("Agreed", key="r")
    storage.repair()
    world.restart()
    assert (world.case(), world.proposal(), world.draft()) == before
    world.clock.move(minutes=2)
    world.timer()
    assert world.submit(HEAD, "Agreed", key="r") == "not_saved"  # the flow has told the head so
    assert world.say("Agreed", key="r2") == "more_work"
    assert world.proposal().payer == "covered"


# --- Stopped, and never sent again ---------------------------------------------------------------


def stopped_and_left(prepare, step, number):
    """Stops at save `number` of the step. Nobody repeats it; only the timer finishes what counts."""
    world = new_world(asks=False)
    prepare(world)
    storage = FaultyStorage(world.store, number, "stop")
    try:
        step(world)
    except Stopped:
        pass
    storage.repair()
    world.restart()
    world.clock.move(minutes=2)
    world.timer()
    handled = world.store.get(HandledMessage, messageKey="x")
    return world, handled.result, storage.hit


@pytest.mark.parametrize("alert_text", ["", ALERT])
def test_br11_15_open_a_case_that_nobody_repeats_is_whole_or_nothing(alert_text):
    number, hit, results = 0, True, []
    while hit:
        number += 1
        prepare = (lambda world: None) if alert_text else emergency("tg-1", account(9))
        world, result, hit = stopped_and_left(prepare, open_case("x", "tg-1", alert_text), number)
        results.append(result)
        if result == "done":
            assert (world.case().state, len(world.messages("proposal"))) == ("waitingForDecision", 1), number
            assert [report.caseId for report in world.all(Report)] == [1], number
            assert world.open_case("tg-1") == "refused"
        else:
            assert result == "notSaved" and world.all(Case) == [], number
            assert world.open_case("tg-1", alert_text=alert_text) == "done"
    assert results[0] == "notSaved" and results[-1] == "done"


def test_br11_15_a_refused_opening_that_nobody_repeats():
    results = {stopped_and_left(lambda _: None, open_case("x", "tg-1"), number)[1] for number in range(1, 5)}
    assert results == {"notSaved", "refused"}


@pytest.mark.parametrize("digits", ["100001", "999999"])
def test_br3_7_a_code_that_nobody_repeats(digits):
    """A link that was saved stays; a wrong attempt that was saved stays counted."""
    number, hit, results = 0, True, set()
    while hit:
        number += 1
        world, result, hit = stopped_and_left(new("a", address(4)), new("x", digits), number)
        results.add(result)
        linked = world.service.identity.resident_of(STRANGER)
        assert linked in (None, "res-04") if digits == "100001" else linked is None
        assert result != "done" or linked == "res-04"
        if result == "notSaved":  # the resident sends it again
            assert world.write(STRANGER, digits) == ("done" if digits == "100001" else "refused")
    assert results == {"notSaved", "done" if digits == "100001" else "refused"}
