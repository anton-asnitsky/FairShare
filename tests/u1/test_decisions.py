"""From a proposal to charges: workflows 6, 7 and 8."""

from dataclasses import replace
from datetime import timedelta

import pytest

from fairshare.conversation_router import Result
from fairshare.model import Case, Charge, HandledMessage, Report, Split
from fairshare.outbox import Outcome
from tests.u1.helpers import HEAD, START, STRANGER, account
from tests.u1.world import World

ME = account(5)  # 90 square metres
SHARES_OF_4400 = {**dict.fromkeys(range(1, 5), 35000), **dict.fromkeys(range(5, 9), 45000), 9: 60000, 10: 60000}


@pytest.fixture
def world():
    return World()


def open_prepared_case(world, place, fault):
    """A case as only the committee can open it in U2, saved directly."""
    world.store.insert_once(
        Report(
            reportId="report-x", messageKey="x", residentId="res-05", text="prepared", place=place, fault=fault,
            receivedAt=START, readingResult="read",
        )
    )  # fmt: skip
    world.timer()


# --- The whole way -------------------------------------------------------------------------------


def test_ac1_from_report_to_ten_charges(world):
    world.shown_shares(ME)
    assert world.charges() == {}  # BR9.4: nothing before Confirm
    assert world.press("confirm:1:1") is Result.DONE
    assert world.charges() == SHARES_OF_4400
    assert (world.case().state, world.case().confirmedSplitId) == ("decided", "s-1-1")
    decisions = world.messages("decision")
    assert [m.recipientChat for m in decisions] == [ME]  # BR10.1
    assert "Your share: ₪450.00" in decisions[0].text
    assert world.press("close:1") is Result.DONE
    assert world.case().state == "closed" and world.case().closedAt
    lines = ["reported", "proposed", "approved", "priced", "confirmed", "closed", "closingSent"]
    assert world.history() == lines  # BR11.11, and BR18.2 for the last one


def test_br8_7_a_decision_does_not_close_the_case(world):
    world.write(ME, "The lift doors open slowly")
    assert world.press("close:1") is Result.REFUSED  # not decided yet
    world.press("approve:1:1")
    world.clock.move(days=30)
    world.timer()
    assert (world.case().state, world.case().closedAt) == ("decided", None)
    assert world.press("close:1") is Result.DONE
    assert world.case().state == "closed"


def test_the_messages_arrive_in_their_order(world):
    world.shown_shares(ME)
    world.press("confirm:1:1")
    world.press("close:1")
    kinds = [m.kind for m in world.deliver() if m.recipientChat == HEAD]
    assert kinds == ["proposal", "waitingForPrice", "askPrice", "showShares", "caseDecided", "caseClosed"]


def test_ac2_the_ground_floor_is_exempt_from_a_lift_repair(world):
    open_prepared_case(world, "lift", "liftRepairOutsideContract")
    world.press("approve:1:1")
    world.press("price:1:1")
    world.write(HEAD, "3700")
    assert "Apartment 1: ₪0.00 (exempt:" in world.messages("showShares")[0].text
    world.press("confirm:1:1")
    assert world.charges() == {1: 0, 2: 0, **{n: SHARES_OF_4400[n] for n in range(3, 11)}}


@pytest.mark.parametrize(
    "text", ["The lift doors open slowly", "A pipe burst in apartment 6 and it leaks into my flat"]
)
def test_ac4_ac5_br7_4_no_price_for_covered_and_private(world, text):
    world.write(ME, text)
    world.press("approve:1:1")
    assert world.case().state == "decided"
    message = world.messages("decision")[0].text
    assert "No share is charged." in message
    assert "apartment 6" not in message  # BR10.4
    assert world.press("price:1:1") is Result.REFUSED
    assert world.all(Split) == [] and world.charges() == {}


# --- Rejecting -----------------------------------------------------------------------------------


@pytest.mark.parametrize("moment", ["before approval", "after approval", "price awaited", "shares shown"])
def test_ac15_br8_3_rejecting_is_quiet(world, moment):
    if moment == "before approval":
        world.write(ME, "The roof is leaking")
    elif moment == "shares shown":
        world.shown_shares(ME)
    else:
        world.approved_roof(ME)
        if moment == "price awaited":
            world.press("price:1:1")
    assert world.press("reject:1:1") is Result.DONE
    assert world.case().state == "rejected" and world.case().closedAt
    assert world.proposal().status == ("rejected" if moment == "before approval" else "approved")
    assert world.splits() == (["cancelled"] if moment == "shares shown" else [])
    assert world.awaited() == [] and world.charges() == {}
    assert [m for m in world.messages() if m.audience == "resident"] == []
    assert world.press("confirm:1:1") is Result.REFUSED


# --- Price ---------------------------------------------------------------------------------------


def test_br8_9_br8_12_enter_cancel_enter_two_wrong_prices_and_a_right_one(world):
    world.approved_roof(ME)
    assert world.press("price:1:1") is Result.DONE
    assert world.press("cancelprice:1:1") is Result.DONE
    assert world.awaited() == []
    world.press("price:1:1")
    end = world.awaited()[0].expiresAt
    world.clock.move(minutes=5)
    for wrong in ("about 4000", "0"):
        assert world.write(HEAD, wrong) is Result.REFUSED
    assert world.awaited()[0].expiresAt == end  # still waiting, no longer than before
    assert world.write(HEAD, "₪4,400") is Result.DONE
    kinds = [m.kind for m in world.messages()][2:]
    expected = ["askPrice", "waitingForPrice", "askPrice", "priceRefused", "priceRefused", "showShares"]
    assert kinds == expected
    assert world.splits() == ["shown"] and world.awaited() == []
    assert world.history()[3:] == ["priceCancelled", "priced"]


def test_br9_4_a_new_price_replaces_the_shown_shares_at_once(world):
    world.shown_shares(ME)
    world.press("change:1:1")
    assert world.splits() == ["replaced"]
    assert world.press("confirm:1:1") is Result.REFUSED
    world.write(HEAD, "3700")
    world.press("price:1:1")  # the old Enter price button does the same
    world.write(HEAD, "4400")
    assert world.splits() == ["replaced", "replaced", "shown"]
    assert world.press("confirm:1:3") is Result.DONE
    assert sum(world.charges().values()) == 440000


def test_br8_12_cancelling_the_shares_offers_enter_price_again(world):
    world.shown_shares(ME)
    assert world.press("cancelsplit:1:1") is Result.DONE
    assert (world.splits(), world.case().state) == (["cancelled"], "waitingForPrice")
    assert world.buttons("waitingForPrice") == ["price:1:1", "correct:1:1", "reject:1:1", "notice:1"]
    assert world.press("price:1:1") is Result.DONE


def test_br8_9_enter_price_on_another_case_ends_the_first_waiting(world):
    world.approved_roof(ME)
    world.write(account(4), "the lobby light is broken")
    world.press("approve:2:1")
    world.press("price:1:1")
    world.press("price:2:1")
    assert [a.caseId for a in world.awaited()] == [2]
    world.write(HEAD, "4400")
    assert (world.splits(1), world.splits(2)) == ([], ["shown"])


def test_br8_9_after_30_minutes_a_text_is_no_price(world):
    world.approved_roof(ME)
    world.press("price:1:1")
    world.write(HEAD, "4400", at=START + timedelta(minutes=30, seconds=1))
    assert world.all(Split) == []
    world.clock.move(minutes=33)
    world.timer()
    assert world.awaited() == [] and world.messages()[-1].kind != "buttonRefused"  # ends without a message
    assert world.press("price:1:1") is Result.DONE


def test_br8_9_a_price_for_a_case_that_no_longer_waits_is_no_report(world):
    world.approved_roof(ME)
    world.press("price:1:1")
    world.store.update(replace(world.case(), state="rejected", closedAt=START))  # changed behind its back
    assert world.write(HEAD, "4400") is Result.REFUSED
    assert world.messages()[-1].kind == "buttonRefused"
    assert len(world.reports()) == 1 and world.awaited() == []


def test_br8_4_no_price_before_the_approval(world):
    world.write(ME, "The roof is leaking")
    assert world.press("price:1:1") is Result.REFUSED
    assert world.awaited() == []


def test_nfr8_a_repeated_price_gives_one_split_and_no_report(world):
    world.approved_roof(ME)
    world.press("price:1:1")
    for _ in range(2):
        assert world.write(HEAD, "4400", key="tg-price") is Result.DONE
    assert world.splits() == ["shown"] and len(world.reports()) == 1


# --- Buttons -------------------------------------------------------------------------------------


def test_br8_6_a_second_press_of_the_same_button_is_no_longer_active(world):
    world.write(ME, "The roof is leaking")
    assert world.press("approve:1:1", key="tg-a") is Result.DONE
    assert world.press("approve:1:1", key="tg-a") is Result.DONE  # Telegram delivered it twice
    assert world.messages("buttonRefused") == []
    assert world.press("approve:1:1", key="tg-b") is Result.REFUSED
    assert len(world.messages("buttonRefused")) == 1
    assert world.history().count("approved") == 1


@pytest.mark.parametrize(
    "value", ["approve:1:2", "reject:1:2", "confirm:1:9", "close:1", "approve:77:1", "cancelsplit:1:1"]
)
def test_br8_6_a_button_that_does_not_fit_changes_nothing(world, value):
    world.write(ME, "The roof is leaking")
    state = world.case()
    assert world.press(value) is Result.REFUSED
    assert world.case() == state
    assert world.messages()[-1].kind == "buttonRefused"


@pytest.mark.parametrize(
    "value", ["", "approve", "approve:1", "close:1:1", "joined:1:1", "approve:0:1", "approve:1:1:1"]
)
def test_br8_6_an_unknown_button_is_refused(world, value):
    assert world.press(value) is Result.REFUSED
    assert world.messages() == []


BUTTONS = [
    ("proposal", "approve:1:1"), ("proposal", "reject:1:1"), ("approved", "price:1:1"), ("approved", "reject:1:1"),
    ("price awaited", "cancelprice:1:1"), ("shown", "confirm:1:1"), ("shown", "change:1:1"),
    ("shown", "cancelsplit:1:1"), ("decided", "close:1"),
]  # fmt: skip


@pytest.mark.parametrize(("stage", "value"), BUTTONS)
@pytest.mark.parametrize("sender", [ME, STRANGER])
def test_br8_5_nfr2_only_the_committee_head_can_press(world, capture_logs, stage, value, sender):
    if stage == "proposal":
        world.write(ME, "The roof is leaking")
    elif stage in ("approved", "price awaited"):
        world.approved_roof(ME)
        if stage == "price awaited":
            world.press("price:1:1")
    else:
        world.shown_shares(ME)
        if stage == "decided":
            world.press("confirm:1:1")
    before = world.snapshot()
    assert world.press(value, account=sender, key="tg-foreign") is Result.REFUSED
    world.clock.move(minutes=3)
    world.timer()  # the timer does not complete it either
    after = world.snapshot()
    refused = [m for m in after["HandledMessage"] if "tg-foreign" in m]
    assert len(refused) == 1 and "refused" in refused[0]
    after["HandledMessage"].remove(refused[0])
    assert len(after.pop("ReminderDay")) == 1  # the timer has only noted that nothing is due today (BR19.4)
    assert after == before
    assert sender not in capture_logs()
    assert world.press(value) is Result.DONE  # the button itself was a working one


def test_br8_5_without_the_setting_nobody_can_act():
    world = World(head="")
    world.write(ME, "The roof is leaking")
    assert world.press("approve:1:1") is Result.REFUSED
    assert world.press("approve:1:1", account="") is Result.REFUSED
    assert world.case().state == "waitingForDecision"


def test_br8_5_a_resident_cannot_type_the_price(world):
    world.approved_roof(ME)
    world.press("price:1:1")
    world.reader.answers["4400"] = world.reader.answers["Good morning"]
    world.write(ME, "4400")
    assert world.all(Split) == [] and len(world.awaited()) == 1


# --- Charges -------------------------------------------------------------------------------------


def test_br9_5_a_changed_charge_stops_the_confirmation(world, capture_logs):
    world.shown_shares(ME)
    world.store.insert_once(Charge(caseId=1, apartmentNumber=3, splitId="s-1-1", amount=1))
    world.press("confirm:1:1")
    for _ in range(2):
        world.clock.move(minutes=3)
        world.timer()
    assert (world.splits(), world.case().state) == (["confirming"], "waitingForPrice")
    assert world.charges() == {3: 1}  # nothing added to a wrong set
    assert len(world.messages("chargeProblem")) == 1 and world.messages("decision") == []
    for value in ("reject:1:1", "change:1:1", "cancelsplit:1:1", "price:1:1"):  # BR9.6
        assert world.press(value) is Result.REFUSED
    assert world.splits() == ["confirming"]
    assert "saved charge differs" in capture_logs()
    world.store.update(Charge(caseId=1, apartmentNumber=3, splitId="s-1-1", amount=35000))  # corrected by hand
    world.timer()
    assert world.case().state == "decided" and world.charges() == SHARES_OF_4400


def test_br9_6_reject_after_a_started_confirmation_finishes_it_first(world):
    world.shown_shares(ME)
    split = world.all(Split)[0]
    world.store.update(replace(split, status="confirming"))  # stopped right after the first save
    assert world.press("reject:1:1") is Result.REFUSED
    assert world.case().state == "decided" and world.charges() == SHARES_OF_4400


def test_br8_11_final_states_stay_final(world):
    world.shown_shares(ME)
    world.press("confirm:1:1")
    world.press("close:1")
    before = world.store.get(Case, caseId=1)
    for value in ("close:1", "reject:1:1", "confirm:1:1", "price:1:1"):
        assert world.press(value) is Result.REFUSED
    assert world.store.get(Case, caseId=1) == before


@pytest.mark.parametrize(("price", "result"), [("4400", "done"), ("much", "refused"), (None, "notSaved")])
def test_br11_4_a_price_that_nobody_sends_again_is_finished(world, price, result):
    world.approved_roof(ME)
    world.press("price:1:1")
    if price:
        world.write(HEAD, price, key="tg-price")
        handled = world.store.get(HandledMessage, messageKey="tg-price")
        world.store.update(replace(handled, status="open", result=None, handledAt=None))
    else:  # stopped before anything of it was saved
        world.store.insert_once(HandledMessage(messageKey="tg-price", meaning="price", caseId=1, receivedAt=START))
    world.clock.move(minutes=2)
    world.timer()
    assert world.store.get(HandledMessage, messageKey="tg-price").result == result
    assert len(world.awaited()) == (0 if price == "4400" else 1)  # the price can still be typed


# --- A press during an outage (workflow 9, R-13) -------------------------------------------------


def result_of(world, key):
    return world.store.get(HandledMessage, messageKey=key).result


@pytest.mark.parametrize("finished_by", ["timer", "restart"])
def test_br11_4_a_confirm_that_saved_nothing_never_takes_effect_later(world, finished_by):
    world.shown_shares(ME)
    world.press_in_outage("confirm:1:1", key="tg-old")
    world.clock.move(hours=10)
    world.restart() if finished_by == "restart" else world.timer()
    assert world.charges() == {} and world.splits() == ["shown"]
    assert world.messages("decision") == [] and result_of(world, "tg-old") == "notSaved"
    assert world.press("confirm:1:1") is Result.DONE  # the button still works, once
    assert world.charges() == SHARES_OF_4400
    assert world.press("confirm:1:1") is Result.REFUSED
    assert len(world.all(Charge)) == 10 and len(world.messages("decision")) == 1


@pytest.mark.parametrize(
    ("stage", "old", "new", "state"),
    [
        ("shown", "confirm:1:1", "reject:1:1", "rejected"),
        ("shown", "confirm:1:1", "confirm:1:1", "decided"),
        ("proposal", "reject:1:1", "approve:1:1", "waitingForPrice"),
        ("proposal", "approve:1:1", "reject:1:1", "rejected"),
        ("decided", "close:1", "close:1", "closed"),
    ],
)
def test_br11_4_the_next_press_counts_and_not_the_one_that_was_not_done(world, stage, old, new, state):
    if stage == "proposal":
        world.write(ME, "The roof is leaking")
    else:
        world.shown_shares(ME)
        if stage == "decided":
            world.press("confirm:1:1")
    world.press_in_outage(old, key="tg-old")
    assert world.press(new) is Result.DONE
    assert world.case().state == state
    assert result_of(world, "tg-old") == "notSaved" and world.messages("buttonRefused") == []


@pytest.mark.parametrize("value", ["price:1:1", "change:1:1", "cancelsplit:1:1"])
def test_br11_4_shown_shares_stay_when_the_press_saved_nothing(world, value):
    world.shown_shares(ME)
    before = world.messages()
    world.press_in_outage(value, key="tg-old")
    world.timer()
    assert world.splits() == ["shown"] and world.awaited() == [] and world.messages() == before
    assert result_of(world, "tg-old") == "notSaved"


@pytest.mark.parametrize("earlier", ["price ended", "price awaited", "replaced", "cancelled"])
def test_br11_4_what_an_earlier_press_did_is_not_taken_for_this_one(world, earlier):
    """Nothing of the new press is saved, although the case looks as if it had been done."""
    value = "price:1:1"
    if earlier.startswith("price"):
        world.approved_roof(ME)
        world.press("price:1:1")
    else:
        world.shown_shares(ME)
        world.press("change:1:1" if earlier == "replaced" else "cancelsplit:1:1")
        value = "price:1:1" if earlier == "replaced" else "cancelsplit:1:1"
    world.clock.move(minutes=5 if earlier == "price awaited" else 40)
    world.timer()
    before = world.snapshot()
    waiting = world.awaited()
    world.press_in_outage(value, key="tg-old")
    world.timer()
    after = world.snapshot()
    assert result_of(world, "tg-old") == "notSaved"
    after["HandledMessage"] = [m for m in after["HandledMessage"] if "tg-old" not in m]
    assert after == before and world.awaited() == waiting


def test_br9_6_a_confirmation_that_was_started_is_completed_and_the_next_press_says_so(world):
    world.shown_shares(ME)
    world.press_in_outage("confirm:1:1", key="tg-old", after=4)  # the start and three charges
    assert len(world.all(Charge)) == 3
    assert world.press("confirm:1:1") is Result.REFUSED
    assert world.charges() == SHARES_OF_4400 and len(world.all(Charge)) == 10
    told = world.messages("buttonRefused")[0].text
    assert "no longer active" in told and "ten charges are saved" in told
    assert result_of(world, "tg-old") == "done" and len(world.messages("decision")) == 1


def test_br8_6_after_a_half_saved_approval_the_next_press_says_what_happened(world):
    world.write(ME, "The roof is leaking")
    world.press_in_outage("approve:1:1", key="tg-old", after=1)
    assert world.press("approve:1:1") is Result.REFUSED
    assert "approved and waits for a price" in world.messages("buttonRefused")[0].text
    assert world.history().count("approved") == 1 and len(world.messages("waitingForPrice")) == 1


@pytest.mark.parametrize(
    ("stage", "phrase"),
    [
        ("proposal", "waits for your decision"),
        ("approved", "approved and waits for a price"),
        ("shown", "newest shares wait"),
        ("confirming", "confirmation has started"),
        ("covered", "nothing is charged"),
        ("rejected", "is rejected"),
        ("closed", "is closed"),
        ("no case", "no such case"),
    ],
)
def test_br8_6_a_refused_button_says_how_the_case_is_now(world, stage, phrase):
    if stage in ("proposal", "rejected"):
        world.write(ME, "The roof is leaking")
        if stage == "rejected":
            world.press("reject:1:1")
    elif stage in ("covered", "closed"):
        world.write(ME, "The lift doors open slowly")
        world.press("approve:1:1")
        if stage == "closed":
            world.press("close:1")
    elif stage == "approved":
        world.approved_roof(ME)
    elif stage != "no case":
        world.shown_shares(ME)
        if stage == "confirming":
            world.store.insert_once(Charge(caseId=1, apartmentNumber=3, splitId="s-1-1", amount=1))
            world.press("confirm:1:1")
    assert world.press("confirm:1:9") is Result.REFUSED
    text = world.messages("buttonRefused")[-1].text
    assert "no longer active" in text and phrase in text


@pytest.mark.parametrize("saved", ["shares replaced", "waiting"])
def test_r13_the_timer_completes_a_price_press_that_was_stopped_in_the_middle(world, saved):
    if saved == "waiting":
        world.approved_roof(ME)
    else:
        world.shown_shares(ME)
    world.clock.move(minutes=2)
    press = HandledMessage(
        messageKey="tg-p", meaning="button", caseId=1, action="price", targetNumber=1, receivedAt=world.clock.now()
    )
    world.store.insert_once(press)
    if saved == "waiting":
        world.service.router._waiting.start(HEAD, "price", case_id=1)
    else:
        world.store.update(replace(world.all(Split)[0], status="replaced"))
    asked = len(world.messages("askPrice"))
    world.timer()
    assert [a.caseId for a in world.awaited()] == [1]
    assert len(world.messages("askPrice")) == asked + 1
    assert result_of(world, "tg-p") == "done"


# --- Reaching the committee head (BR11.5) --------------------------------------------------------


def test_br11_5_a_proposal_arrives_once_the_committee_head_pressed_start(world):
    world.write(ME, "The roof is leaking")
    sent = world.service.outbox.collect()
    world.service.outbox.report_delivery(sent[0].messageId, Outcome.UNREACHABLE)
    world.clock.move(minutes=1)
    world.timer()
    assert [(m.kind, m.recipientChat) for m in world.deliver()] == [("proposal", HEAD)]


def test_br11_5_a_corrected_number_of_the_committee_head_gets_what_was_waiting(world):
    world.write(ME, "The roof is leaking")
    world.head = "900000099"
    world.restart()
    assert [(m.kind, m.recipientChat) for m in world.deliver()] == [("proposal", "900000099")]


def test_br11_5_without_a_number_nothing_goes_to_the_old_one(world):
    world.write(ME, "The roof is leaking")
    world.head = ""
    world.restart()
    assert world.deliver() == []
