"""The closing message: everyone who reported a case hears once that it is closed (workflow 32, step 11)."""

from dataclasses import replace

import pytest

from fairshare.conversation_router import Result
from fairshare.model import CaseEvent, Charge, ClosingNotice
from fairshare.outbox import Outcome
from tests.u4.world import HEAD, ME, OTHER, World, account

ROOF = "The roof is leaking"
LATE = account(9)
SHARED = "Decided: the cost is shared by all apartments (Bylaws, version 2, clause 3.1)."


def closing(world):
    """The closing messages by chat, without their first line."""
    return {message.recipientChat: message.text.partition("\n")[2] for message in world.messages("closing")}


def closed_roof(world):
    """Two reports, 4,400 confirmed, a third report after that, and Close."""
    world.write(ME, ROOF)
    world.write(OTHER, ROOF)
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    world.write(LATE, ROOF)
    return world.press("close:1")


def test_ac27_br18_1_everyone_who_reported_gets_it_with_the_recorded_share():
    world = World()
    assert closed_roof(world) is Result.DONE
    assert closing(world) == {
        ME: f"Case 1 is closed: roof, leak.\n{SHARED}\nYour share: ₪350.00.",
        OTHER: f"Case 1 is closed: roof, leak.\n{SHARED}\nYour share: ₪450.00.",
        LATE: f"Case 1 is closed: roof, leak.\n{SHARED}\nYour share: ₪600.00.",
    }
    assert all(message.text.startswith("To the resident\n") for message in world.messages("closing"))
    assert {m.recipientChat for m in world.messages("decision")} == {ME, OTHER}  # BR6.3: the late one got none


def test_ac27_br18_5_fr14_5_closing_twice_changes_no_charge_and_sends_nothing_twice():
    world = World()
    closed_roof(world)
    charges = world.all(Charge)
    assert world.press("close:1") is Result.REFUSED
    for _ in range(2):
        world.restart()
        world.timer()
    assert world.all(Charge) == charges and len(charges) == 10 and sum(world.charges().values()) == 440_000
    assert {world.charges()[n] for n in world.charges()} == {35_000, 45_000, 60_000}
    assert len(world.messages("closing")) == 3 and world.history().count("closingSent") == 1


def test_br18_2_the_order_and_the_trace():
    world = World()
    closed_roof(world)
    kinds = [message.kind for message in world.messages() if message.kind in ("decision", "closing", "caseClosed")]
    assert kinds == ["decision", "decision", "closing", "closing", "closing", "caseClosed"]
    assert world.history()[-2:] == ["closed", "closingSent"]
    line = world.all(CaseEvent, caseId=1)[-1]
    assert (line.actorRole, line.reason) == ("committeeHead", "To 3 residents")
    notice = world.store.get(ClosingNotice, caseId=1)
    assert notice.finishedAt is not None


def test_br18_2_two_reports_of_one_resident_give_one_message():
    world = World()
    for _ in range(2):
        world.write(ME, ROOF)
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    world.press("close:1")
    assert len(world.messages("closing")) == 1


def test_br18_2_a_resident_without_an_account_is_logged_and_left_out(capture_logs):
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.write(OTHER, "The lift doors open slowly")
    world.press("approve:1:1")
    world.unlink(4)
    assert world.press("close:1") is Result.DONE
    assert set(closing(world)) == {OTHER} and "no linked account" in capture_logs()
    assert world.all(CaseEvent, caseId=1)[-1].reason == "To 1 resident"
    assert world.store.get(ClosingNotice, caseId=1).finishedAt is not None


NO_SHARE = "No share is charged."


@pytest.mark.parametrize("kind", ["covered", "private", "private, the owner", "by hand", "shares by hand", "exempt"])
def test_br18_3_fr14_2_the_fixed_text_for_every_kind_of_decision(kind):
    world, reader = World(), ME
    if kind == "covered":
        world.write(ME, "The lift doors open slowly")
        world.press("approve:1:1")
    elif kind.startswith("private"):
        reader = account(6) if kind.endswith("owner") else ME
        world.write(reader, "A pipe burst in apartment 6 and it leaks into my flat")
        world.press("approve:1:1")
    elif kind == "by hand":
        world.write(ME, ROOF)
        world.choose_payer("covered")
        world.say("Secret reason")
        world.press("approve:1:2")
    elif kind == "shares by hand":
        world.shown_shares(ME)
        world.do("shares:1:1")
        world.say("4: 500.00\n3: 200.00")
        world.say("Secret reason")
        world.press("confirm:1:2")
        assert sum(world.charges().values()) == 440_000
    else:
        reader = account(1)
        world.reader.answers["The lift rope is torn"] = replace(
            world.reader.answers["The lift doors open slowly"], fault="liftRepairOutsideContract"
        )
        world.write(reader, "The lift rope is torn")
        world.press("approve:1:1")
        world.press("price:1:1")
        world.say("3700")
        world.press("confirm:1:1")
    assert world.press("close:1") is Result.DONE
    first, decided, *rest = closing(world)[reader].splitlines()
    expected = {
        "covered": ("lift, routine lift fault", "Decided: covered by a contract or warranty (", [NO_SHARE]),
        "private": (
            "inside an apartment, burst pipe",
            "Decided: paid by the owner of the apartment where the fault started (",
            ["No share is charged to the others."],
        ),
        "private, the owner": ("inside your apartment, burst pipe", "Decided: paid by you (", []),
        "by hand": ("roof, leak", "Decided by the committee: covered by a contract or warranty.", [NO_SHARE]),
        "shares by hand": ("roof, leak", SHARED, ["Your share: ₪500.00."]),
        "exempt": (
            "lift, lift repair outside contract",
            "Decided: the cost is shared by the apartments that take part (",
            ["Your share: ₪0.00."],
        ),
    }[kind]
    assert first == f"Case 1 is closed: {expected[0]}." and decided.startswith(expected[1]) and rest == expected[2]
    text = closing(world)[reader]
    assert not any(word in text for word in ("Secret", "repaired", "apartment 6", "pipe burst"))


def test_br18_1_reports_of_a_joined_case_get_the_message_of_the_last_case():
    world = World()
    world.write(ME, ROOF)
    world.write(OTHER, "the lobby light is broken")
    world.choose_place("roof", "leak", case=2)
    world.say("The same")
    assert world.case(2).state == "joined" and closing(world) == {}  # BR18.4: joining is silent
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    world.press("close:1")
    assert set(closing(world)) == {ME, OTHER}
    assert all(text.startswith("Case 1 is closed: roof, leak.") for text in closing(world).values())


def test_br18_4_fr14_4_a_rejected_case_stays_silent():
    world = World()
    world.write(ME, ROOF)
    world.press("reject:1:1")
    world.timer()
    assert closing(world) == {} and world.all(ClosingNotice) == []


def test_br18_4_a_case_that_was_closed_before_stays_silent():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    world.store.update(replace(world.case(), state="closed", closedAt=world.clock.now()))  # by part 1
    world.restart()
    world.timer()
    assert world.history()[-1] == "closed"
    assert closing(world) == {} and world.all(ClosingNotice) == []


def test_br18_1_a_second_close_after_a_stop_keeps_the_first_notice():
    """The stop came between the two saves; meanwhile the clock went on."""
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    due = world.store.insert_once(ClosingNotice(caseId=1, dueAt=world.clock.now()))
    world.clock.move(hours=1)
    world.restart()
    world.timer()
    assert world.case().state == "decided" and closing(world) == {}  # it counts for nothing yet
    assert world.press("close:1") is Result.DONE
    saved = world.store.get(ClosingNotice, caseId=1)
    assert saved.dueAt == due.dueAt and saved.finishedAt == world.clock.now() and set(closing(world)) == {ME}


def test_br18_6_fr14_1_the_committee_head_knows_what_close_does():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    last = world.newest("caseDecided").splitlines()[-1]
    assert last == "Close it when everything is done. Everyone who reported it then gets a message."


def test_br18_6_a_closing_message_that_cannot_be_delivered_causes_a_warning():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    world.deliver()
    world.press("close:1")
    while found := world.service.outbox.collect():
        outcome = Outcome.UNREACHABLE if found[0].kind == "closing" else Outcome.DELIVERED
        world.service.outbox.report_delivery(found[0].messageId, outcome)
        world.service.outbox.report_failures(HEAD)
    assert world.newest("deliveryProblem").endswith("Case 1: the message to the resident could not be delivered.")
    assert len(world.messages("deliveryProblem")) == 1


def test_fr8_8_only_the_committee_head_closes_and_so_informs():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    assert world.press("close:1", account=ME) is Result.REFUSED
    world.timer()
    assert closing(world) == {}
