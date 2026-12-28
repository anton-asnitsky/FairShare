"""Shares that are changed by hand (workflow 17, BR9.8 to BR9.12)."""

import pytest

from fairshare.conversation_router import Result
from fairshare.cost_splitter import LineProblem, UnreadableShares, parse_price, parse_shares
from fairshare.model import CaseEvent, Split
from tests.u1.helpers import HEAD, account
from tests.u2.world import World

ME = account(4)


@pytest.fixture
def world():
    """The roof leak for 4400, with its shares shown and Change shares pressed."""
    world = World()
    world.shown_shares(ME)
    assert world.press("shares:1:1") is Result.DONE
    return world


def shares(world, sequence=1):
    return dict(world.store.get(Split, splitId=f"s-1-{sequence}").shares)


# --- Reading the lines (BR9.8) -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "read"),
    [
        ("3: 500.00", {3: 50000}),
        (" 3 :₪ 1,500 \n\n10:0", {3: 150000, 10: 0}),
        ("1: 0.5\r\n2: 0.00", {1: 50, 2: 0}),
    ],
)
def test_br9_8_lines_of_apartment_and_amount(typed, read):
    assert parse_shares(typed) == read


@pytest.mark.parametrize(
    ("typed", "problem", "line"),
    [
        ("3 500", LineProblem.NOT_READ, "3 500"),
        ("3: about 500", LineProblem.NOT_READ, "3: about 500"),
        ("3: -5", LineProblem.NOT_READ, "3: -5"),
        ("3: 10000000", LineProblem.NOT_READ, "3: 10000000"),
        ("3: 100\n0: 100", LineProblem.NO_SUCH_APARTMENT, "0: 100"),
        ("11: 100", LineProblem.NO_SUCH_APARTMENT, "11: 100"),
        ("3: 100\n4: 5\n3: 200", LineProblem.TWICE, "3: 200"),
        ("  ", LineProblem.NOT_READ, ""),
    ],
)
def test_br9_8_a_line_that_cannot_be_used_is_named(typed, problem, line):
    with pytest.raises(UnreadableShares) as error:
        parse_shares(typed)
    assert (error.value.problem, error.value.line) == (problem, line)


def test_br9_1_a_price_can_still_not_be_0():
    assert parse_price("0") is None and parse_price("0.00") is None


# --- The example of the design -------------------------------------------------------------------


def test_fr9_5_shares_are_changed_with_a_reason_and_shown_again(world):
    assert world.awaited()[0].kind == "shares"
    assert world.say("3: 400.00\n4: 300.00") is Result.DONE
    assert world.awaited()[0].kind == "reason" and world.splits() == ["shown"]
    assert world.say("They agreed") is Result.DONE
    assert world.splits() == ["replaced", "shown"] and world.draft() is None and world.awaited() == []
    split = world.store.get(Split, splitId="s-1-2")
    assert (split.price, split.changeReason) == (440000, "They agreed")
    assert shares(world, 2) == {**shares(world, 1), 3: 40000, 4: 30000}
    text = world.newest("showShares")
    assert "Apartment 3: ₪400.00 (changed)" in text and text.count("(changed)") == 2
    assert "Reason: They agreed" in text and "Sum: ₪4,400.00" in text
    assert world.all(CaseEvent, action="priced")[-1].reason == "They agreed"
    assert world.charges() == {}
    assert world.press("confirm:1:1") is Result.REFUSED
    assert world.press("confirm:1:2") is Result.DONE
    assert world.charges()[3] == 40000 and sum(world.charges().values()) == 440000


def test_br9_9_a_sum_that_does_not_match_shows_the_exact_difference(world):
    until = world.awaited()[0].expiresAt
    world.clock.move(minutes=1)
    assert world.say("3: 400.00") is Result.REFUSED
    assert "The shares add up to ₪4,450.00. That is ₪50.00 more than the price." in world.newest("inputRefused")
    assert world.say("3: 349.99") is Result.REFUSED
    assert "₪0.01 less than the price" in world.newest("inputRefused")
    assert world.awaited()[0].expiresAt == until and world.draft().shares is None
    assert world.say("3: 400\n4: 300") is Result.DONE


@pytest.mark.parametrize(
    ("typed", "explained"),
    [
        ("three: 500", 'cannot read the line "three: 500"'),
        ("12: 500", "no such apartment"),
        ("3: 400\n3: 300", "there twice"),
        ("3: 350.00", "nothing changed"),
    ],
)
def test_br9_8_br9_9_what_is_wrong_is_explained_and_the_waiting_goes_on(world, typed, explained):
    assert world.say(typed) is Result.REFUSED
    assert explained in world.newest("inputRefused")
    assert world.awaited()[0].kind == "shares" and world.splits() == ["shown"]


def test_br9_8_an_apartment_can_pay_nothing(world):
    world.say("1: 0\n2: 700")
    world.say("Agreed")
    assert (shares(world, 2)[1], shares(world, 2)[2]) == (0, 70000)


def test_br10_6_the_resident_reads_that_the_committee_set_the_shares(world):
    world.say("3: 400\n4: 300")
    world.say("Secret reason")
    world.press("confirm:1:2")
    text = world.newest("decision")
    assert "The committee set the shares." in text and "Your share: ₪300.00" in text
    assert "clause 3.1" in text and "Secret" not in text and "by floor area.\nThe" not in text


def test_br9_11_a_share_for_an_exempt_apartment_is_flagged():
    world = World()
    world.write(ME, "The model is down")
    world.choose_place("lift", "liftRepairOutsideContract")
    world.press("approve:1:2")
    world.press("price:1:2")
    world.say("3700")
    assert world.newest("showShares").count("(exempt: ") == 2
    world.press("shares:1:1")
    world.say("1: 100\n3: 250")
    world.say("They used it")
    text = world.newest("showShares")
    assert "Apartment 1: ₪100.00 (changed; exempt by the rule, but pays)" in text
    assert text.count("(exempt: ") == 1
    assert world.press("confirm:1:2") is Result.DONE


def test_br9_12_a_new_price_drops_the_changes_and_says_so(world):
    world.say("3: 400\n4: 300")
    world.say("Agreed")
    assert world.press("change:1:2") is Result.DONE
    assert "changed by hand are dropped" in world.newest("askPrice")
    world.say("4400")
    assert shares(world, 3) == shares(world, 1)
    assert "(changed)" not in world.newest("showShares")
    world.press("change:1:3")
    assert "dropped" not in world.newest("askPrice")


def test_br9_10_changed_shares_can_be_changed_again(world):
    world.say("3: 400\n4: 300")
    world.say("Agreed")
    world.press("shares:1:2")
    world.say("3: 350\n4: 350")
    world.say("Back again")
    assert shares(world, 3) == shares(world, 1) and "(changed)" not in world.newest("showShares")


# --- Order, cancel and limits --------------------------------------------------------------------


@pytest.mark.parametrize("asked_for", ["shares", "reason"])
def test_br8_22_cancel_under_the_question_keeps_the_shares_that_were_shown(world, asked_for):
    if asked_for == "reason":
        world.say("3: 400\n4: 300")
    assert world.press("canceldraft:1:1") is Result.DONE
    assert (world.draft(), world.awaited(), world.splits()) == (None, [], ["shown"])
    assert world.press("confirm:1:1") is Result.DONE


def test_br8_22_cancel_under_the_shares_while_a_reason_is_awaited_then_a_text(world):
    world.say("3: 400\n4: 300")
    assert world.press("cancelsplit:1:1") is Result.DONE
    assert world.draft() is None and world.awaited() == []
    world.say("They agreed")
    assert world.splits() == ["cancelled"]


@pytest.mark.parametrize("value", ["confirm:1:1", "change:1:1", "price:1:1"])
def test_br8_22_while_shares_are_awaited_other_steps_are_refused(world, value):
    assert world.press(value) is Result.REFUSED
    assert "finish it or cancel it first" in world.newest("buttonRefused")
    assert world.splits() == ["shown"] and world.awaited()[0].kind == "shares"


def test_br8_21_correct_ends_the_change_of_shares(world):
    world.do("correct:1:1")
    assert world.awaited() == [] and world.draft().kind == "correction"


def test_br8_15_shares_can_only_be_changed_while_they_are_shown(world):
    world.press("canceldraft:1:1")
    for value in ("shares:1:2", "shares:2:1"):
        assert world.press(value) is Result.REFUSED
    world.press("cancelsplit:1:1")
    assert world.press("shares:1:1") is Result.REFUSED
    assert world.draft() is None


def test_br8_16_a_reason_for_changed_shares_is_needed(world):
    world.say("3: 400\n4: 300")
    assert world.say("x" * 501) is Result.REFUSED
    assert world.splits() == ["shown"] and world.awaited()[0].kind == "reason"


def test_nfr8_repeated_texts_change_nothing_more(world):
    for _ in range(3):
        world.say("3: 400\n4: 300", key="s")
    for _ in range(3):
        world.say("Agreed", key="r")
    assert world.say("3: 400\n4: 300", key="s") is Result.DONE
    assert world.splits() == ["replaced", "shown"] and world.awaited() == []
    assert len(world.messages("askReason")) == 1 and len(world.messages("showShares")) == 2


def test_br8_24_a_resident_cannot_type_the_shares(world):
    world.write(ME, "The lift doors open slowly")
    assert world.splits() == ["shown"] and world.awaited()[0].telegramAccount == HEAD
