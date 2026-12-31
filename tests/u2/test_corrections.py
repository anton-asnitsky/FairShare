"""Correct: another place, fault or payer (workflow 16, BR8.13 to BR8.24)."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from fairshare.conversation_router import Result
from fairshare.model import (
    ABOUT_A_NOTICE,
    CHOICES_OF_A_TEXT,
    ButtonAction,
    CaseEvent,
    Fault,
    HandledMessage,
    Place,
    Proposal,
    Report,
    Rule,
)
from tests.u1.helpers import HEAD, account
from tests.u2.world import PretendedSuggester, World

ME, OTHER = account(4), account(7)
LIFT_REPAIR = ("lift", "liftRepairOutsideContract")


@pytest.fixture
def world():
    world = World()
    world.write(ME, "The roof is leaking")
    return world


def statuses(world, case=1):
    return [(p.payer, p.status) for p in world.all(Proposal, caseId=case)]


def corrected(world):
    return [event.reason for event in world.all(CaseEvent, action="corrected")]


# --- The lists (BR8.14) --------------------------------------------------------------------------


def test_br8_14_the_lists_offer_everything_except_unknown(world):
    world.do("correct:1:1")
    assert world.buttons("correctStep") == ["fixplace:1:1", "fixpayer:1:1", "canceldraft:1:1"]
    world.do("fixplace:1:1")
    places = [f"setplace:1:1:{p}" for p in Place if p != "unknown"]
    assert world.buttons("correctStep") == [*places, "setplace:1:1:keep", "canceldraft:1:1"]
    world.do("setplace:1:1:insideApartment")
    apartments = [f"setapt:1:1:{n}" for n in range(1, 11)]
    assert world.buttons("correctStep") == [*apartments, "canceldraft:1:1"]
    world.do("setapt:1:1:3")
    faults = [f"setfault:1:1:{f}" for f in Fault if f != "unknown"]
    assert world.buttons("correctStep") == [*faults, "setfault:1:1:keep", "canceldraft:1:1"]
    world.do("fixpayer:1:1")
    payers = [f"setpayer:1:1:{p}" for p in ("shared", "privateOwner", "covered")]
    assert world.buttons("correctStep") == [*payers, "canceldraft:1:1"]
    world.do("setpayer:1:1:privateOwner")
    assert world.buttons("correctStep") == [*apartments, "canceldraft:1:1"]
    assert all(len(row) <= 3 for m in world.messages() for row in m.buttons)
    assert statuses(world) == [("shared", "current")]


def test_br8_14_keep_is_not_offered_and_not_accepted_for_an_unknown_value():
    world = World()
    world.write(ME, "Strange sounds in the lobby")
    world.do("correct:1:1")
    world.do("fixplace:1:1")
    assert "setplace:1:1:keep" in world.buttons("correctStep")
    world.do("setplace:1:1:keep")
    assert "setfault:1:1:keep" not in world.buttons("correctStep")
    assert world.do("setfault:1:1:keep") is Result.REFUSED


def test_ac2_a_lift_repair_chosen_with_correct_leaves_out_the_ground_floor():
    world = World()
    world.write(ME, "The lift doors open slowly")
    assert world.choose_place(*LIFT_REPAIR) is Result.DONE
    assert "Fault: routine lift fault, now lift repair outside contract" in world.newest("askReason")
    world.say("The contractor says so")
    assert world.proposal().ruleId == "R04"
    assert world.about_case() == ("waitingForDecision", "lift", None, "liftRepairOutsideContract")
    world.press("approve:1:2")
    world.press("price:1:2")
    world.say("3700")
    world.press("confirm:1:1")
    charges = world.charges()
    assert (charges[1], charges[2], sum(charges.values())) == (0, 0, 370000)


def test_br8_16_filling_in_unknown_values_needs_no_reason():
    world = World()
    world.write(ME, "The model is down")
    assert world.choose_place("insideApartment", "burstPipe", apartment=6) is Result.DONE
    assert world.messages("askReason") == [] and world.awaited() == []
    assert (world.proposal().payer, world.proposal().responsibleApartment) == ("privateOwner", 6)
    assert corrected(world) == ["Place: unknown, now inside apartment 6; Fault: unknown, now burst pipe"]
    assert world.history() == ["reported", "proposed", "corrected", "proposed"]


def test_br8_16_a_changed_known_value_needs_a_reason_and_the_history_keeps_both(world):
    world.choose_place("lobby", "brokenLight")
    assert world.draft().decidedAt is None and world.proposal().status == "current"
    asked = world.newest("askReason")
    assert "Place: roof, now lobby" in asked and "Fault: leak, now broken light" in asked
    assert world.say("  I looked at it ") is Result.MORE_WORK
    assert world.about_case() == ("waitingForDecision", "lobby", None, "brokenLight")
    assert corrected(world) == ["Place: roof, now lobby; Fault: leak, now broken light. Reason: I looked at it"]
    assert statuses(world) == [("shared", "replaced"), ("shared", "current")]
    assert world.proposal().ruleId == "R10"
    assert world.draft() is None and world.awaited() == []


@pytest.mark.parametrize(("typed", "accepted"), [("x" * 500, True), ("x" * 501, False)])
def test_br8_16_a_reason_has_at_most_500_characters(world, typed, accepted):
    world.choose_payer("covered")
    until = world.awaited()[0].expiresAt
    world.clock.move(minutes=5)
    assert world.say(typed) is (Result.MORE_WORK if accepted else Result.REFUSED)
    if not accepted:
        assert "1 to 500 characters" in world.newest("inputRefused")
        assert world.awaited()[0].expiresAt == until  # the waiting goes on, and is not longer
        assert world.say("Agreed") is Result.MORE_WORK
    assert statuses(world)[-1] == ("covered", "current")


def test_br8_14_nothing_changes_when_everything_is_kept(world):
    before = world.case(), world.all(Proposal), world.history()
    assert world.choose_place("keep", "keep") is Result.DONE
    assert "nothing changed" in world.newest("nothingChanged")
    assert (world.case(), world.all(Proposal), world.history()) == before
    assert world.draft() is None
    assert world.press("approve:1:1") is Result.DONE


def test_r17_choosing_the_present_payer_changes_nothing(world):
    world.choose_payer("shared")
    assert world.messages("nothingChanged") and world.draft() is None
    assert world.messages("askReason") == [] and len(world.all(Proposal)) == 1


def test_br8_14_the_last_press_on_a_list_counts(world):
    """An older list is still in the chat: a new choice there takes back the steps after it."""
    world.choose_place("lobby", "leak")
    assert world.awaited()[0].kind == "reason"
    assert world.do("setplace:1:1:garden") is Result.DONE
    assert world.awaited() == [] and world.draft().fault is None
    assert world.buttons("correctStep")[0] == "setfault:1:1:leak"
    world.do("setfault:1:1:keep")
    assert "Place: roof, now garden" in world.newest("askReason")
    world.say("Agreed")
    assert world.about_case()[1:] == ("garden", None, "leak")


def test_br8_14_a_fault_before_its_place_asks_for_the_place(world):
    world.do("correct:1:1")
    assert world.do("setfault:1:1:pests") is Result.DONE
    assert world.buttons("correctStep")[0] == "setplace:1:1:roof"
    world.do("setplace:1:1:insideApartment")
    world.do("setfault:1:1:pests")
    assert world.buttons("correctStep")[0] == "setapt:1:1:1"


def test_br8_14_choosing_a_payer_drops_the_chosen_place_and_the_other_way_round(world):
    world.do("correct:1:1")
    world.do("fixplace:1:1")
    world.do("setplace:1:1:lobby")
    world.do("setpayer:1:1:covered")
    assert (world.draft().place, world.draft().payer) == (None, "covered")
    world.do("setplace:1:1:lobby")
    assert (world.draft().place, world.draft().payer) == ("lobby", None)
    assert world.awaited() == []


# --- Who pays (BR8.17, BR8.18) -------------------------------------------------------------------


def test_br8_18_a_chosen_payer_has_no_clause_and_the_ended_warranty_is_not_cited(world):
    """FR1.3: "covered" for the roof leak, whose warranty has ended."""
    world.choose_payer("covered")
    world.say("The roofer agreed")
    proposal, text = world.proposal(), world.newest("proposal")
    assert (proposal.payer, proposal.source, proposal.clauseId, proposal.reason) == (
        "covered", "none", None, "The roofer agreed",
    )  # fmt: skip
    assert "Source: your choice" in text and "warranty, clause" not in text and "clause 2.1" not in text
    assert world.about_case() == ("waitingForDecision", "roof", None, "leak")


def test_br8_18_a_rule_that_says_the_same_is_used_again(world):
    world.choose_payer("covered")
    world.say("The roofer agreed")
    world.choose_payer("shared", number=2)
    world.say("No, he did not")
    proposal = world.proposal()
    assert (proposal.proposalId, proposal.source, proposal.ruleId) == ("p-1-3", "rule", "R01")
    assert "No, he did not" in corrected(world)[-1]


def test_br8_18_the_same_payer_with_another_apartment_is_a_choice():
    world = World()
    world.write(ME, "a pipe burst in apartment 6")
    world.choose_payer("privateOwner", apartment=7)
    world.say("It started there")
    assert (world.proposal().source, world.proposal().responsibleApartment) == ("none", 7)


def test_br7_6_a_chosen_payer_is_never_sent_to_the_model():
    world = World(suggester=PretendedSuggester())
    world.write(ME, "Pests in the lobby")
    world.choose_payer("shared")
    world.say("Agreed in the meeting")
    assert len(world.suggester.asked) == 1 and world.proposal().payer == "shared"


def test_br8_18_a_payer_can_be_chosen_while_the_place_is_unknown():
    world = World()
    world.write(ME, "The model is down")
    world.choose_payer("covered")
    world.say("Agreed")
    assert world.press("approve:1:2") is Result.DONE
    assert world.about_case() == ("decided", "unknown", None, "unknown")


def test_br8_18_the_question_for_a_lift_says_when_the_ground_floor_is_left_out():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.choose_payer("shared")
    assert "ground-floor apartments are left out only when" in world.newest("askReason")


def test_br8_17_a_payer_chosen_by_hand_is_dropped_when_the_place_changes(world):
    world.choose_payer("covered")
    world.say("The roofer agreed")
    world.choose_place("lobby", "brokenLight", number=2)
    assert "the payer that you chose no longer counts" in world.newest("askReason")
    world.say("Wrong place")
    assert (world.proposal().payer, world.proposal().ruleId) == ("shared", "R10")


def test_br8_17_a_new_place_without_a_rule_is_sent_to_the_model():
    world = World(suggester=PretendedSuggester())
    world.write(ME, "The roof is leaking")
    world.choose_place("garden", "leak")
    world.say("It is the garden")
    assert world.suggester.asked == [("garden", "leak")]
    assert world.proposal().unclearReason == "noDocument"


# --- Until when, and what becomes of the money (BR8.15, BR8.19) ----------------------------------


@pytest.mark.parametrize("stage", ["approved", "asked", "shown"])
def test_fr8_12_correct_after_the_approval_brings_the_case_back(world, stage):
    world.press("approve:1:1")
    if stage != "approved":
        world.press("price:1:1")
    if stage == "shown":
        world.say("4400")
    world.choose_payer("covered")
    world.say("Agreed")
    assert world.case().state == "waitingForDecision"
    assert statuses(world) == [("shared", "replaced"), ("covered", "current")]
    assert world.splits() == (["cancelled"] if stage == "shown" else [])
    assert world.awaited() == []
    old = ("approve:1:1", "reject:1:1", "price:1:1", "correct:1:1", "confirm:1:1", "change:1:1", "shares:1:1")
    for value in old:  # BR8.19: buttons of the old proposal
        assert world.do(value) is Result.REFUSED, value
    assert world.press("approve:1:2") is Result.DONE
    assert world.case().state == "decided" and world.charges() == {}


def test_br8_13_an_unclear_proposal_has_correct_and_reject_but_no_approve():
    world = World()
    world.write(ME, "The model is down")
    assert world.buttons("proposal") == ["correct:1:1", "reject:1:1", "notice:1"]
    assert world.press("approve:1:1") is Result.REFUSED
    world.choose_payer("covered")
    world.say("Agreed")
    assert world.buttons("proposal") == ["approve:1:2", "correct:1:2", "reject:1:2", "notice:1"]


def test_br8_19_only_the_newest_proposal_can_be_approved(world):
    world.choose_payer("covered")
    world.say("Agreed")
    assert world.press("approve:1:1") is Result.REFUSED
    assert world.about_case()[0] == "waitingForDecision"
    assert world.press("approve:1:2") is Result.DONE


def test_br8_15_after_a_second_shared_approval_enter_price_is_offered_again(world):
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.choose_place("lobby", "brokenLight")
    world.say("Wrong place")
    world.press("approve:1:2")
    assert world.buttons("waitingForPrice") == ["price:1:2", "correct:1:2", "reject:1:2", "notice:1"]
    world.press("price:1:2")
    world.say("880")
    assert world.press("confirm:1:2") is Result.DONE
    assert sum(world.charges().values()) == 88000


def test_br8_15_after_confirm_nothing_can_be_corrected(world):
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    before = world.case(), world.charges()
    for value in ("correct:1:1", "fixplace:1:1", "setpayer:1:1:covered", "shares:1:1"):
        assert world.do(value) is Result.REFUSED
    assert (world.case(), world.charges()) == before


# --- Order of actions (BR8.20 to BR8.22) ---------------------------------------------------------


def test_r18_a_press_on_a_list_without_its_draft_is_no_longer_active(world):
    for value in ("fixplace:1:1", "setplace:1:1:lobby", "setpayer:1:1:covered", "canceldraft:1:1"):
        assert world.do(value) is Result.REFUSED
        assert "no longer active" in world.newest("buttonRefused")
    world.do("correct:1:1")
    world.do("fixplace:1:1")
    world.clock.move(minutes=30, seconds=1)
    assert world.do("setplace:1:1:lobby") is Result.REFUSED


def test_br8_21_cancel_ends_the_draft_and_the_waiting(world):
    world.choose_place("lobby", "leak")
    assert world.press("canceldraft:1:1") is Result.DONE
    assert "nothing changed" in world.newest("draftCancelled")
    assert world.draft() is None and world.awaited() == []
    assert world.say("Too late") is Result.REFUSED  # no awaited value: the head has no apartment here
    assert corrected(world) == []
    assert world.press("approve:1:1") is Result.DONE


@pytest.mark.parametrize("value", ["approve:1:1", "price:1:1", "change:1:1", "confirm:1:1"])
def test_br8_22_while_a_reason_is_awaited_other_steps_are_refused(world, value):
    if value != "approve:1:1":
        world.press("approve:1:1")
    if value in ("change:1:1", "confirm:1:1"):
        world.press("price:1:1")
        world.say("4400")
    before = world.case(), world.splits()
    world.choose_payer("covered")
    assert world.press(value) is Result.REFUSED
    assert "finish it or cancel it first" in world.newest("buttonRefused")
    assert (world.case(), world.splits()) == before
    assert world.say("Agreed") is Result.MORE_WORK  # the reason is still awaited
    assert statuses(world)[-1] == ("covered", "current")


def test_br8_22_an_old_cancel_of_the_price_does_not_end_a_change(world):
    world.press("approve:1:1")
    world.press("price:1:1")
    world.choose_payer("covered")
    assert world.press("cancelprice:1:1") is Result.REFUSED
    assert world.draft() is not None
    assert world.say("Agreed") is Result.MORE_WORK


def test_br8_22_reject_ends_the_change_and_is_carried_out(world):
    world.choose_payer("covered")
    assert world.press("reject:1:1") is Result.DONE
    assert (world.case().state, world.draft(), world.awaited()) == ("rejected", None, [])


def test_br8_22_correct_again_while_a_reason_is_awaited_then_a_text(world):
    before = world.case(), world.all(Proposal)
    world.choose_payer("covered")
    assert world.press("correct:1:1") is Result.DONE
    assert world.awaited() == [] and world.draft().payer is None
    world.say("Agreed")
    assert (world.case(), world.all(Proposal)) == before


def test_br8_22_a_list_alone_does_not_stop_other_actions(world):
    world.do("correct:1:1")
    world.do("fixplace:1:1")
    assert world.press("approve:1:1") is Result.DONE
    assert world.draft() is None
    assert world.do("setplace:1:1:lobby") is Result.REFUSED


def test_br8_21_a_question_about_another_case_ends_the_change(world):
    world.write(ME, "the lobby light is broken")
    world.press("approve:2:1")
    world.choose_payer("covered")
    world.press("price:2:1")
    assert [(a.kind, a.caseId) for a in world.awaited()] == [("price", 2)]
    assert world.draft(1) is None
    world.choose_payer("covered")
    assert [(a.kind, a.caseId) for a in world.awaited()] == [("reason", 1)]
    world.choose_payer("covered", case=2)
    assert [(a.kind, a.caseId) for a in world.awaited()] == [("reason", 2)]
    assert world.draft(1) is None and world.draft(2).payer == "covered"


def test_br8_20_an_awaited_reason_comes_before_a_report():
    """The committee head can live in the building too."""
    world = World(head=ME)
    world.write(OTHER, "The roof is leaking")
    for step in ("correct:1:1", "fixpayer:1:1", "setpayer:1:1:covered"):
        world.do(step, account=ME)
    world.write(ME, "The lift doors open slowly")
    assert world.proposal().reason == "The lift doors open slowly"
    assert len(world.all(Report)) == 1
    world.write(ME, "The lift doors open slowly")
    assert len(world.all(Report)) == 2


def test_br8_16_a_reason_that_comes_too_late_is_no_reason(world):
    world.choose_payer("covered")
    world.clock.move(minutes=30, seconds=1)
    assert world.say("Agreed") is Result.REFUSED
    assert statuses(world) == [("shared", "current")]


def test_br8_21_a_reason_for_a_change_that_is_no_longer_possible_says_so(world):
    world.choose_payer("covered")
    world.store.update(replace(world.draft(), payer=None))  # not complete any more
    assert world.say("Agreed") is Result.REFUSED
    assert "no longer possible" in world.newest("inputRefused")
    assert world.draft() is None and world.awaited() == []


# --- While it is being applied (BR8.22, R-11) ----------------------------------------------------


@pytest.fixture
def slow():
    """A correction for which the model must be asked."""
    world = World(suggester=PretendedSuggester())
    world.write(ME, "The roof is leaking")
    world.choose_place("garden", "leak")
    return world


BUTTONS = (
    "approve:1:1", "reject:1:1", "correct:1:1", "fixplace:1:1", "setplace:1:1:lobby", "setpayer:1:1:shared",
    "canceldraft:1:1",
)  # fmt: skip


def test_br8_22_while_a_change_is_applied_every_action_is_refused(slow):
    assert slow.submit(HEAD, "It is the garden", key="r") is Result.MORE_WORK
    for value in BUTTONS:
        assert slow.press(value) is Result.REFUSED
        assert "being changed. Please try again in a moment" in slow.newest("buttonRefused")
    assert statuses(slow) == [("shared", "current")] and slow.draft().decidedAt
    assert slow.service.router.carry_on("r")
    assert slow.about_case()[1:] == ("garden", None, "leak")
    assert slow.store.get(HandledMessage, messageKey="r").result == "done"


def test_br8_22_two_actions_at_once_while_the_model_is_thinking(slow):
    results = []

    def meanwhile():
        with ThreadPoolExecutor(1) as other:
            results.append(other.submit(slow.press, "approve:1:1").result(timeout=5))
            results.append(other.submit(slow.service.router.carry_on, "r").result(timeout=5))
            results.append(other.submit(slow.submit, HEAD, "Another text").result(timeout=5))

    slow.suggester.meanwhile = meanwhile
    slow.say("It is the garden", key="r")
    assert results == [Result.REFUSED, False, Result.REFUSED]
    assert slow.suggester.asked == [("garden", "leak")]
    assert statuses(slow) == [("shared", "replaced"), ("unclear", "current")]


def test_r11_a_text_cannot_touch_a_decided_change(slow):
    """The awaited reason is still there, as after a stop."""
    awaited = slow.awaited()[0]
    slow.submit(HEAD, "It is the garden", key="r")
    slow.store.insert_once(awaited)
    assert slow.submit(HEAD, "Something else") is Result.REFUSED  # read as usual: the head has no apartment
    assert slow.awaited() == []
    assert slow.draft().reason == "It is the garden"


def test_br11_15_the_timer_completes_a_change_that_nobody_continues(slow):
    slow.submit(HEAD, "It is the garden", key="r")
    slow.clock.move(minutes=2)
    slow.timer()
    assert slow.suggester.asked == [("garden", "leak")]
    assert slow.about_case()[1:] == ("garden", None, "leak")
    slow.timer()
    assert slow.timer() == (0, 0)
    assert slow.store.get(HandledMessage, messageKey="r").result == "done"


def test_br11_15_after_ten_minutes_a_change_is_completed_without_the_model(slow):
    slow.submit(HEAD, "It is the garden", key="r")
    slow.clock.move(minutes=11)
    slow.timer()
    assert slow.suggester.asked == [] and slow.proposal().unclearReason == "suggestionUnavailable"


# --- Who may press (BR8.24) ----------------------------------------------------------------------

NEW_BUTTONS = (*BUTTONS[2:], "fixpayer:1:1", "setfault:1:1:leak", "setapt:1:1:3", "shares:1:1")


@pytest.mark.parametrize("sender", [ME, "999999999"])
@pytest.mark.parametrize("value", NEW_BUTTONS)
def test_br8_24_nfr2_another_account_cannot_press_a_new_button(world, value, sender):
    world.do("correct:1:1")
    before = {**world.snapshot(), "HandledMessage": []}
    assert world.do(value, account=sender) is Result.REFUSED
    assert {**world.snapshot(), "HandledMessage": []} == before


def test_br8_24_every_new_button_was_tried():
    first = {"approve", "reject", "price", "cancelprice", "confirm", "change", "cancelsplit", "close"}
    others = {"open", *CHOICES_OF_A_TEXT, *ABOUT_A_NOTICE}  # those of a notice are tried in tests/u4 (BR17.1)
    assert {value.split(":")[0] for value in NEW_BUTTONS} == set(ButtonAction) - first - others


def test_br8_24_another_account_cannot_type_the_reason(world):
    world.choose_payer("covered")
    world.write(OTHER, "The lift doors open slowly")
    assert world.proposal().payer == "shared" and world.awaited()


@pytest.mark.parametrize(
    "value",
    [
        "setplace:1:1", "setplace:1:1:unknown", "setplace:1:1:Roof", "setapt:1:1:0", "setapt:1:1:11",
        "setpayer:1:1:unclear", "setpayer:1:1:keep", "setfault:1:1:roof", "correct:1", "correct:1:1:roof",
        "approve:1:1:roof", "close:1:1:roof", "open:1:1",
    ],
)  # fmt: skip
def test_br8_24_a_value_that_was_never_offered_is_refused(world, value):
    world.do("correct:1:1")
    before = world.snapshot()
    assert world.do(value) is Result.REFUSED
    assert world.snapshot() == before


# --- Repeats (NFR8) ------------------------------------------------------------------------------


def test_nfr8_every_press_and_text_can_come_twice(world):
    twice, once = world, World()
    once.write(ME, "The roof is leaking")
    steps = ["correct:1:1", "fixplace:1:1", "setplace:1:1:insideApartment", "setapt:1:1:3", "setfault:1:1:burstPipe"]
    for number, step in enumerate(steps):
        once.do(step, key=f"k{number}")
        twice.do(step, key=f"k{number}")
        assert twice.do(step, key=f"k{number}") is Result.DONE
    once.say("Agreed", key="r")
    for _ in range(3):
        twice.say("Agreed", key="r")
    assert twice.snapshot() == once.snapshot()
    assert twice.do("setfault:1:1:burstPipe", key="k4") is Result.DONE  # much later
    assert twice.snapshot() == once.snapshot()


def test_br8_18_a_rule_that_changed_meanwhile_is_looked_up_again(world):
    world.choose_payer("covered")
    rule = world.store.get(Rule, ruleId="R01", version=1)
    world.store.update(replace(rule, status="superseded"))
    world.store.insert_once(replace(rule, version=2, payer="covered"))
    world.say("Agreed")
    assert (world.proposal().source, world.proposal().ruleVersion) == ("rule", 2)
