"""Emergencies: saving them, "Open a case", and reading a returned alert (workflows 13 and 14)."""

import json
from datetime import timedelta
from functools import partial
from pathlib import Path
from time import perf_counter

import pytest

from fairshare import texts
from fairshare.case_manager.emergencies import hidden, read_alert
from fairshare.conversation_router import Result
from fairshare.model import Case, Emergency, HandledMessage, Report, Resident
from tests.u1.helpers import START, STRANGER, account
from tests.u1.test_stops_and_repeats import at_once
from tests.u2.world import World

ME, OTHER = account(4), account(7)
SAMPLES = json.loads((Path(__file__).parents[2] / "flows/tests/u2/alert-samples.json").read_text(encoding="utf-8"))


def joined(pieces):
    """A long text is a list of pieces; a piece can be ["x", 3]."""
    if isinstance(pieces, str):
        return pieces
    return "".join(piece if isinstance(piece, str) else piece[0] * piece[1] for piece in pieces)


def alert(text="I smell gas", sender="apartment 4", continued=""):
    heading = 'To the committee head\nEMERGENCY MESSAGE\nNo case is open yet. Press "Open a case" to open one.\n'
    return f"{heading}{continued}From: {sender}\n\n{text}"


@pytest.fixture
def world():
    return World()


# --- Saving (BR5.6) ------------------------------------------------------------------------------


def test_br5_6_an_emergency_is_saved_once_and_opens_no_case(world):
    alerted = START + timedelta(seconds=2)
    for _ in range(2):
        world.emergency("tg-1", "I smell gas", ME, alerted_at=alerted)
    saved = world.all(Emergency)
    assert [(e.emergencyId, e.messageKey, e.text, e.senderApartment, e.alertedAt) for e in saved] == [
        ("emergency-tg-1", "tg-1", "I smell gas", 4, alerted)
    ]
    assert saved[0].caseId is None
    assert world.all(Case) == [] and world.reports() == [] and world.messages() == []
    assert world.reader.asked == []


def test_br5_6_two_saves_at_once_give_one_emergency(world):
    at_once(*[partial(world.emergency, "tg-1") for _ in range(5)])
    assert len(world.all(Emergency)) == 1


def test_br5_6_the_apartment_is_empty_for_a_sender_who_is_not_signed_in(world):
    world.emergency("tg-1", account=STRANGER)
    assert world.all(Emergency)[0].senderApartment is None


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Gas! Write to me@mail.example now", "Gas! Write to [address hidden] now"),
        ("Fire, my code is 123456", "Fire, my code is [number hidden]"),
        ("Fire, call 050-123-4567 at once", "Fire, call [number hidden] at once"),
        ("Fire on floor 3, flat 12345", "Fire on floor 3, flat 12345"),
        ("Smoke \u0661\u0662\u0663\u0664\u0665\u0666", "Smoke [number hidden]"),
        ("Smoke 123\u2013456", "Smoke [number hidden]"),
    ],
)
def test_br5_6_addresses_and_codes_are_hidden_before_saving(world, text, shown):
    world.emergency("tg-1", text)
    assert world.all(Emergency)[0].text == shown


@pytest.mark.parametrize("piece", ["a", "@", "1 ", "a@", "1-", "12345 x"])
def test_br5_6_hiding_a_hostile_text_takes_no_time(piece):
    started = perf_counter()
    hidden((piece * 10_000)[:10_000])
    assert perf_counter() - started < 1


# --- "Open a case" (BR5.7) -----------------------------------------------------------------------


def test_ac10_br5_7_an_emergency_of_a_resident_becomes_an_urgent_case(world):
    world.emergency("tg-1", "I smell gas", ME)
    assert world.open_case("tg-1") is Result.DONE
    case = world.case()
    assert (case.place, case.fault, case.urgency, case.originKey) == ("unknown", "unknown", "urgent", "emergency-tg-1")
    assert (world.proposal().payer, world.proposal().unclearReason) == ("unclear", "placeOrFaultUnknown")
    assert [(r.residentId, r.caseId, r.text) for r in world.all(Report)] == [("res-04", 1, "I smell gas")]
    assert world.all(Emergency)[0].caseId == 1
    assert "I smell gas" in world.newest("proposal")
    assert world.reader.asked == []  # no AI model sees an emergency
    assert world.choose_place("roof", "leak") is Result.DONE  # Correct fills in what is unknown


def test_br5_7_without_a_signed_in_sender_there_is_no_report(world):
    world.emergency("tg-1")
    world.open_case("tg-1")
    assert world.reports() == [] and world.all(Emergency)[0].caseId == 1
    assert "I smell gas" in world.newest("proposal")


def test_br5_7_a_second_press_names_the_case(world):
    world.emergency("tg-1")
    world.open_case("tg-1", "a")
    for _ in range(2):
        assert world.open_case("tg-1", "b") is Result.REFUSED
    assert len(world.all(Case)) == len(world.messages("buttonRefused")) == 1
    assert "already has a case: case 1." in world.newest("buttonRefused")


def test_br5_7_the_same_press_twice_is_no_second_press(world):
    world.emergency("tg-1")
    assert [world.open_case("tg-1", "a") for _ in range(2)] == ["done", "done"]
    assert world.messages("buttonRefused") == []


def test_br5_7_presses_at_once_open_one_case():
    for _ in range(10):
        world = World()
        world.emergency("tg-1", account=ME)
        results = at_once(*[partial(world.open_case, "tg-1", key) for key in "abc"])
        assert sorted(results) == ["done", "refused", "refused"]
        assert len(world.all(Case)) == len(world.all(Report)) == 1


def test_br8_5_nobody_else_can_open_a_case(world):
    world.emergency("tg-1", account=ME)
    before = world.snapshot()
    for number, sender in enumerate([ME, STRANGER, OTHER]):
        assert world.open_case("tg-1", f"x{number}", sender, alert()) is Result.REFUSED
        assert world.open_case("tg-9", f"y{number}", sender, alert()) is Result.REFUSED
    after = world.snapshot()
    assert {**after, "HandledMessage": []} == {**before, "HandledMessage": []}
    world.clock.move(minutes=5)
    world.timer()
    assert world.all(Case) == []


@pytest.mark.parametrize("value", ["open:1:1", "open:", "open:tg-", "open:tg-x", "open:tg-1:1", "open:emergency-tg-1"])
def test_br8_24_only_the_key_of_a_message_opens_a_case(world, value):
    world.emergency("tg-1")
    assert world.press(value) is Result.REFUSED
    assert world.all(Case) == []


# --- Joined and rejected (R-13) ------------------------------------------------------------------


@pytest.fixture
def joined_world(world):
    world.write(OTHER, "The roof is leaking")
    world.emergency("tg-77", "Water everywhere", ME)
    world.open_case("tg-77", "o")
    world.choose_place("roof", "leak", case=2)
    world.say("It is the same leak")
    assert world.case(2).state == "joined"
    return world


def test_r13_the_repair_leaves_a_joined_emergency_case_alone(joined_world):
    world = joined_world
    assert world.all(Emergency)[0].caseId == 1
    assert {report.caseId for report in world.all(Report)} == {1}
    before = world.snapshot()
    for _ in range(3):
        world.timer()
    world.restart()
    after = world.snapshot()
    assert len(after.pop("ReminderDay")) == 1  # the timer has only noted that nothing is due today (BR19.4)
    assert after == before


def test_r13_a_second_press_names_the_case_that_it_joined(joined_world):
    assert joined_world.open_case("tg-77", "again") is Result.REFUSED
    assert "case 2, which has joined case 1." in joined_world.newest("buttonRefused")
    assert len(joined_world.all(Case)) == 2


def test_r13_a_rejected_case_gets_no_report_later(world):
    """The apartment got its resident only after the rejection."""
    resident = world.store.get(Resident, residentId="res-04")
    world.emergency("tg-1", account=ME)
    world.store.remove(resident)
    world.open_case("tg-1")
    assert world.do("reject:1:1") is Result.DONE
    world.store.insert_once(resident)
    world.timer()
    assert world.reports() == [] and len(world.all(Case)) == 1


# --- A returned alert (BR5.8) --------------------------------------------------------------------


@pytest.mark.parametrize("sample", SAMPLES["samples"], ids=lambda sample: sample["name"])
def test_br5_8_the_alert_of_the_flow_is_read_back(sample):
    expected, read = sample["readBack"], read_alert(joined(sample["parts"][0]))
    assert (read.apartment, read.shortened, read.text) == (
        expected["apartment"],
        expected["shortened"],
        joined(expected["text"]),
    )


@pytest.mark.parametrize("sample", SAMPLES["unreadable"], ids=lambda sample: sample["name"])
def test_br5_8_from_anything_else_nothing_is_taken(world, sample):
    assert read_alert(sample["alertText"]) is None
    for _ in range(2):
        assert world.open_case("tg-9", "a", alert_text=sample["alertText"]) is Result.REFUSED
    assert world.all(Case) == [] and world.all(Emergency) == []
    assert len(world.messages("buttonRefused")) == 1
    assert "Please report the fault yourself" in world.newest("buttonRefused")


@pytest.mark.parametrize("sender", ["apartment 0", "apartment 04", "apartment 11", "apartment 4 ", "a friend", ""])
def test_br5_8_only_the_senders_of_the_flow_are_known(sender):
    assert read_alert(alert(sender=sender)) is None


def test_br5_8_an_unsaved_emergency_is_opened_from_its_alert(world):
    text = alert("Smoke, write to me@mail.example or 123456")
    assert world.open_case("tg-9", "a", alert_text=text) is Result.DONE
    emergency = world.all(Emergency)[0]
    assert (emergency.emergencyId, emergency.senderApartment, emergency.caseId) == ("emergency-tg-9", 4, 1)
    assert emergency.text == "Smoke, write to [address hidden] or [number hidden]"
    assert [report.residentId for report in world.all(Report)] == ["res-04"]
    world.emergency("tg-9", "Smoke", ME)  # E8 arrives late: what is there stays
    assert len(world.all(Emergency)) == 1 and world.all(Emergency)[0].caseId == 1


def test_br5_8_a_code_split_by_invisible_breaks_is_hidden_too(world):
    world.open_case("tg-9", alert_text=alert("Fire 123\u200b456 me@\u200bmail.\u200bexample"))
    assert world.all(Emergency)[0].text == "Fire [number hidden] [address hidden]"


def test_br5_8_a_shortened_text_says_so(world):
    world.open_case("tg-9", alert_text=alert("Smoke", continued="Continued in the next message\n"))
    assert world.all(Emergency)[0].text == "Smoke" + texts.SHORTENED


def test_br5_8_a_saved_emergency_wins_over_the_alert(world):
    world.emergency("tg-1", "I smell gas", STRANGER)
    world.open_case("tg-1", alert_text=alert("Something else", "apartment 9"))
    assert world.all(Emergency)[0].text == "I smell gas" and world.reports() == []


def test_br5_8_a_forged_heading_in_the_message_gives_no_apartment(world):
    world.open_case("tg-9", alert_text=alert(alert("Gas", "apartment 3"), "not signed in"))
    assert world.all(Emergency)[0].senderApartment is None and world.reports() == []


# --- What nobody sent again (BR11.15) ------------------------------------------------------------


def test_br11_15_a_press_that_saved_nothing_ends_as_not_saved(world):
    world.emergency("tg-1")
    now = world.clock.now()
    world.store.insert_once(HandledMessage(messageKey="a", meaning="openEmergency", receivedAt=now))
    world.clock.move(minutes=2)
    world.timer()
    assert world.store.get(HandledMessage, messageKey="a").result == "notSaved"
    assert world.all(Case) == []
    assert world.open_case("tg-1", "b") is Result.DONE
