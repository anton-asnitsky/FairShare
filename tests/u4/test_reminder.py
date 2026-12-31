"""The daily reminder: when it is due, its two groups, and once a day (workflow 33, step 13)."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from fairshare.model import Case, CaseEvent, ReminderDay
from fairshare.record_store import StoreUnavailable
from tests.u1.helpers import MovedClock
from tests.u1.test_stops_and_repeats import at_once
from tests.u1.world import reading
from tests.u4.world import HEAD, ME, World

ISRAEL = ZoneInfo("Asia/Jerusalem")
PLACES = ("lobby", "stairwell", "parking", "garden", "outsideWalls", "mainPipes")


def at(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=ISRAEL).astimezone(UTC)


def world_at(moment):
    return World(clock=MovedClock(moment))


def open_cases(world, count):
    """Cases that cannot join, one after the other, a minute apart."""
    kinds = [(place, fault) for fault in ("noise", "wallCrack", "blockedDrain") for place in PLACES]
    for place, fault in kinds[:count]:
        text = f"{fault} in {place}"
        world.reader.answers[text] = reading(place, fault)
        world.write(ME, text)
        world.clock.move(minutes=1)


def days(world):
    return [(day.day, day.result) for day in world.all(ReminderDay)]


def test_ac28_br19_2_br19_3_two_groups_with_the_cases_that_wait_for_more_than_a_day():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    world.clock.move(hours=24)
    world.write(ME, "The roof is leaking")
    world.press("approve:2:1")
    world.clock.move(hours=23)
    world.write(ME, "the lobby light is broken")
    world.clock.move(hours=2)
    world.timer()
    [message] = world.messages("reminder")
    assert message.text == (
        "To the committee head\n"
        "Good morning. These cases wait for you.\n"
        "Waiting for a decision or a price:\n"
        "Case 2: roof, leak. Waits for a price, 1 day.\n"
        "Decided, but not closed:\n"
        "Case 1: lift, routine lift fault. Decided 2 days ago."
    )
    assert message.recipientChat == HEAD
    assert message.buttons == ((("Notice: case 1", "notice:1"), ("Notice: case 2", "notice:2")),)  # BR19.5
    assert world.do("notice:1") == "done"
    assert days(world) == [(date(2026, 12, 30), "sent")]


def test_br19_2_exactly_24_hours_are_not_enough_and_days_are_full_ones():
    world = World()
    world.write(ME, "The roof is leaking")
    world.clock.move(hours=24)
    world.timer()
    assert days(world) == [(date(2026, 12, 29), "nothingDue")]
    world.clock.move(hours=23, minutes=59)
    world.timer()
    assert "Case 1: roof, leak. Waits for a decision, 1 day." in world.newest("reminder")
    world.clock.move(hours=24)
    world.timer()
    assert "Waits for a decision, 2 days." in world.newest("reminder")


def test_br19_3_an_empty_group_is_left_out_and_an_ended_case_is_not_listed():
    world = World()
    world.write(ME, "The roof is leaking")
    world.write(ME, "The lift doors open slowly")
    world.write(ME, "the lobby light is broken")
    world.press("approve:2:1")
    world.press("close:2")
    world.press("reject:3:1")
    world.clock.move(hours=25)
    world.timer()
    text = world.newest("reminder")
    assert "Decided, but not closed" not in text and "Case 2" not in text and "Case 3" not in text


def test_br16_4_br19_2_lines_about_notices_do_not_change_the_waiting_time():
    world = World()
    world.write(ME, "The roof is leaking")
    world.clock.move(hours=20)
    world.do("notice:1")
    world.do("sendnotice:1:1")
    world.do("notice:1")
    world.do("dropnotice:2:1")
    assert world.history()[-2:] == ["noticeSent", "noticeDiscarded"]
    world.clock.move(hours=5)
    world.timer()
    assert "Waits for a decision, 1 day." in world.newest("reminder")


def test_br19_3_br19_5_more_than_ten_cases_in_a_group():
    world = World()
    open_cases(world, 11)
    world.write(ME, "The lift doors open slowly")
    world.press("approve:12:1")
    world.clock.move(hours=25)
    world.timer()
    lines = world.newest("reminder").splitlines()
    first = lines.index("Waiting for a decision or a price:") + 1
    assert [line.split(":")[0] for line in lines[first : first + 10]] == [f"Case {number}" for number in range(1, 11)]
    assert lines[first + 10] == "and 1 more" and lines[first + 11] == "Decided, but not closed:"
    values = world.buttons("reminder")
    assert values == [f"notice:{number}" for number in range(1, 11)]  # the ten that wait the longest
    assert all(len(row) <= 3 for row in world.messages("reminder")[-1].buttons)


# --- When it is due (BR19.1, BR19.4) -------------------------------------------------------------


def test_ac29_br19_1_fr15_1_nothing_before_nine_and_once_from_then_on():
    world = world_at(at(2027, 1, 3, 7))
    world.write(ME, "The roof is leaking")
    world.clock.time = at(2027, 1, 4, 8, 59)
    world.timer()
    assert days(world) == [] and world.messages("reminder") == []
    world.clock.time = at(2027, 1, 4, 9)
    for _ in range(3):
        world.timer()
        world.clock.move(minutes=1)
    assert days(world) == [(date(2027, 1, 4), "sent")] and len(world.messages("reminder")) == 1


def test_ac29_br19_1_a_late_start_brings_it_at_once_and_a_lost_day_is_not_made_up_for():
    world = world_at(at(2027, 1, 3, 7))
    world.write(ME, "The roof is leaking")
    world.clock.time = at(2027, 1, 6, 11)  # the PC was off for two whole days
    world.restart()
    assert days(world) == []  # the start itself sends nothing; the timer comes within a minute
    world.timer()
    assert days(world) == [(date(2027, 1, 6), "sent")]


@pytest.mark.parametrize("change", [date(2027, 3, 26), date(2027, 10, 31)])
def test_ac29_br19_1_one_a_day_also_when_the_clocks_change(change):
    before = change - timedelta(days=1)
    world = world_at(at(before.year, before.month, before.day, 6))
    offsets = [at(day.year, day.month, day.day, 9).astimezone(ISRAEL).utcoffset() for day in (before, change)]
    assert offsets[0] != offsets[1]  # the clocks really change in between
    world.write(ME, "The roof is leaking")
    seen = []
    for day in (before, change, change + timedelta(days=1)):
        nine = at(day.year, day.month, day.day, 9)
        for moment in (nine - timedelta(minutes=1), nine, nine + timedelta(hours=5)):
            world.clock.time = moment
            world.timer()
            seen.append(len(world.all(ReminderDay)))
    assert seen == [0, 1, 1, 1, 2, 2, 2, 3, 3]
    texts_ = [message.text.splitlines()[-1] for message in world.messages("reminder")]
    waited = [27 + (-1 if change.month == 3 else 1), 51 + (-1 if change.month == 3 else 1)]
    assert [f"{hours // 24} day" in line for hours, line in zip(waited, texts_, strict=True)] == [True, True]


def test_ac29_br19_4_when_nothing_waits_only_the_day_is_saved():
    world = World()
    world.timer()
    assert days(world) == [(date(2026, 12, 28), "nothingDue")] and world.messages() == []


def test_br19_4_fr15_4_two_timer_calls_at_once_give_one_reminder():
    for _ in range(10):
        world = World()
        world.write(ME, "The roof is leaking")
        world.clock.move(hours=25)
        at_once(world.timer, world.timer)
        assert len(world.messages("reminder")) == 1 and len(days(world)) == 1


def test_ac29_br19_4_without_a_chat_it_is_tried_again():
    world = World(head="")
    world.write(ME, "The roof is leaking")
    world.clock.move(hours=25)
    world.timer()
    assert days(world) == []
    world.head = HEAD
    world.restart()
    world.timer()
    assert days(world) == [(date(2026, 12, 29), "sent")] and len(world.messages("reminder")) == 1


# --- It only reads (BR19.6), and one bad case stops nothing (BR19.2) -----------------------------


def test_br19_6_fr15_5_the_reminder_changes_no_case():
    world = World()
    world.write(ME, "The roof is leaking")
    world.clock.move(hours=25)
    before = world.all(Case), world.all(CaseEvent)
    world.timer()
    assert (world.all(Case), world.all(CaseEvent)) == before
    assert {message.recipientChat for message in world.messages("reminder")} == {HEAD}


@pytest.mark.parametrize(("table", "column"), [("Proposal", "payer"), ("Case", "state")])
def test_br19_2_a_damaged_case_is_left_out_and_logged(capture_logs, table, column):
    world = World()
    world.write(ME, "The roof is leaking")
    world.write(ME, "the lobby light is broken")
    rows = world.store.tables.tables[table]
    next(iter(rows.values()))[column] = "nobody"  # damaged by hand
    world.clock.move(hours=25)
    world.timer()
    text = world.newest("reminder")
    assert "Case 2: lobby, broken light." in text and "Case 1" not in text
    assert '"step": "reminder", "case": 1, "reason": "DamagedData' in capture_logs()


def test_br19_4_while_the_tables_do_not_answer_the_day_is_not_done():
    world = World()
    world.write(ME, "The roof is leaking")
    world.clock.move(hours=25)
    with world.outage(), pytest.raises(StoreUnavailable):  # the flow gets a 503 and comes back
        world.timer()
    assert days(world) == []
    world.timer()
    assert days(world) == [(date(2026, 12, 29), "sent")]


def test_nfr30_the_reminder_does_not_wait_for_a_model():
    world = World()
    world.write(ME, "The roof is leaking")
    world.clock.move(hours=25)
    world.submit(ME, "the lobby light is broken", key="tg-90")  # nobody has asked the model yet
    world.clock.move(minutes=2)
    seen, read = [], world.reader.read
    world.reader.read = lambda *of: (seen.append(len(world.messages("reminder"))), read(*of))[1]
    world.timer()
    assert seen == [1]
