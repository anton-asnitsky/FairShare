"""Groundwork for cases: proposals without a rule, and who gets the decision message (step 8)."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from fairshare import texts
from fairshare.case_manager.files import ALLOWED_STEPS, StepNotAllowed
from fairshare.conversation_router import Result
from fairshare.load import load, read_building_data
from fairshare.model import Case, CaseState, Proposal, Report, Resident, Split
from tests.u1.helpers import HEAD, account, links
from tests.u1.world import reading
from tests.u2.world import NO_DOCUMENT, SUGGESTED, PretendedSuggester, World

ME, OTHER, THIRD = account(4), account(7), account(9)
PESTS = "Pests in the lobby"


@pytest.fixture
def world():
    return World()


@pytest.fixture
def asking():
    """With a larger model that answers."""
    return World(suggester=PretendedSuggester())


# --- Finding the payer (workflow 18) -------------------------------------------------------------


def test_br7_6_the_model_is_asked_only_when_no_rule_can_be_used(asking):
    for content in ("The roof is leaking", "Strange sounds in the lobby", "Good morning", "The model is down"):
        asking.write(ME, content)
    assert asking.suggester.asked == []
    asking.write(ME, PESTS)
    assert asking.suggester.asked == [("lobby", "pests")]
    assert asking.proposal(5).unclearReason == "noDocument"
    assert "no document covers this fault" in asking.newest("proposal")


def test_br7_6_a_leak_inside_an_apartment_is_never_sent(asking):
    asking.reader.answers["My ceiling drips"] = reading("insideApartment", "leak", 2)
    asking.write(ME, "My ceiling drips")
    assert (asking.suggester.asked, asking.proposal().unclearReason) == ([], "noRule")


def test_br7_10_br7_12_a_suggestion_is_shown_as_one_and_all_ten_take_part(asking):
    asking.suggester.answer = SUGGESTED
    asking.write(ME, PESTS)
    text = asking.newest("proposal")
    assert "Source: AI suggestion, not a rule. Please check the clause." in text
    assert texts.ALL_TAKE_PART in text and "Source: rule" not in text
    asking.press("approve:1:1")
    asking.press("price:1:1")
    asking.say("880")
    assert asking.all(Split)[0].exemptions == () and min(dict(asking.all(Split)[0].shares).values()) == 7000
    asking.press("confirm:1:1")
    decision = asking.newest("decision")
    assert "Decision: the cost is shared by floor area." in decision and "Your share: ₪70.00" in decision
    assert "clause 4.1" in decision and SUGGESTED.reason not in decision


def test_br7_12_a_shared_rule_does_not_say_that_all_take_part(world):
    world.write(ME, "The roof is leaking")
    assert texts.ALL_TAKE_PART not in world.newest("proposal")


def test_br11_3_others_go_on_while_the_model_is_thinking(asking):
    """The case is left alone meanwhile, and no second question is asked for it."""
    seen = []

    def meanwhile():
        asking.suggester.meanwhile = lambda: None
        with ThreadPoolExecutor(1) as other:
            seen.append(other.submit(asking.write, OTHER, "The roof is leaking").result(timeout=5))
            seen.append(other.submit(asking.service.router.carry_on, "a").result(timeout=5))
            asking.clock.move(minutes=2)
            other.submit(asking.timer).result(timeout=5)

    asking.suggester.meanwhile = meanwhile
    asking.write(ME, PESTS, key="a")
    assert seen == [Result.MORE_WORK, False]
    assert asking.suggester.asked == [("lobby", "pests")]
    assert [p.proposalId for p in asking.all(Proposal)] == ["p-2-1", "p-1-1"]
    assert asking.timer() == (0, 0)


def test_br7_9_after_ten_minutes_the_model_is_not_asked_any_more(asking):
    class Stopped(BaseException):
        pass

    def stop():
        raise Stopped

    asking.suggester.meanwhile = stop
    asking.submit(ME, PESTS, key="a")
    with pytest.raises(Stopped):
        asking.service.router.carry_on("a")
    asking.restart()
    assert asking.case().currentProposalId is None  # the start does not wait for the model
    asking.clock.move(minutes=2)
    with pytest.raises(Stopped):
        asking.timer()
    asking.restart()
    asking.clock.move(minutes=8, seconds=1)
    asking.timer()
    assert len(asking.suggester.asked) == 2
    assert asking.proposal().unclearReason == "suggestionUnavailable"
    assert "the model was not available" in asking.newest("proposal")


def test_br11_4_the_timer_asks_for_one_case_at_a_time(asking):
    for number, content in enumerate((PESTS, "A crack in the roof"), start=1):
        asking.submit(ME, content, key=f"k{number}")
    asking.suggester, answers = None, asking.suggester
    asking.restart()
    asking.suggester = answers
    asking.restart()
    asking.clock.move(minutes=2)
    asking.timer()
    assert len(answers.asked) == 1
    asking.timer()
    assert sorted(answers.asked) == [("lobby", "pests"), ("roof", "wallCrack")]
    asking.timer()
    assert asking.timer() == (0, 0)


# --- Steps and numbers ---------------------------------------------------------------------------


@pytest.mark.parametrize("start", list(CaseState))
def test_br8_23_only_the_allowed_steps_can_be_made(world, start):
    world.write(ME, "The roof is leaking")
    ended = start in ("closed", "rejected", "joined")
    world.store.update(
        replace(
            world.case(),
            state=start,
            closedAt=world.clock.now() if ended else None,
            joinedToCaseId=9 if start == "joined" else None,
        )
    )
    for target in CaseState:
        file = world.service.router._cases.file(1)
        changes = {"closedAt": world.clock.now()} if target in ("closed", "rejected", "joined") else {}
        changes |= {"joinedToCaseId": 9} if target == "joined" else {}
        if target in ALLOWED_STEPS.get(start, ()):
            continue
        with pytest.raises(StepNotAllowed):
            file.move(target, **changes)
        assert world.case().state == start
    if ended:
        assert start not in ALLOWED_STEPS


def test_br8_23_the_steps_of_piece_2_are_allowed():
    assert "waitingForDecision" in ALLOWED_STEPS["waitingForPrice"]
    assert "joined" in ALLOWED_STEPS["waitingForDecision"] & ALLOWED_STEPS["waitingForPrice"]
    assert ALLOWED_STEPS["decided"] == {"closed"}


def test_br11_16_the_first_case_gets_the_number_of_the_setting():
    world = World(first_case_number=500)
    world.write(ME, "The roof is leaking")
    world.write(ME, "the lobby light is broken")
    assert [c.caseId for c in world.all(Case)] == [500, 501]
    assert world.press("approve:1:1") is Result.REFUSED  # a button from before the new start


def test_br3_10_an_address_that_was_added_does_not_stop_loading(world):
    resident = world.store.get(Resident, residentId="res-04")
    world.store.update(replace(resident, emailFingerprint="f"))
    assert load(world.store, read_building_data(), links()) == 0
    assert world.store.get(Resident, residentId="res-04").emailFingerprint == "f"


# --- Who gets the decision message (BR10.5), and what it says (BR10.6) ---------------------------


def test_br10_5_everyone_who_reported_before_the_decision_gets_one_message(world):
    world.write(ME, "The roof is leaking")
    world.write(OTHER, "The roof is leaking badly")
    world.write(ME, "The roof is leaking badly")  # the same resident twice
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    world.write(THIRD, "The roof is leaking")  # after the decision
    world.press("close:1")
    world.restart()
    world.timer()
    assert [(m.recipientChat, m.text.splitlines()[-1]) for m in world.messages("decision")] == [
        (ME, "Your share: ₪350.00"),
        (OTHER, "Your share: ₪450.00"),
    ]


def test_br10_5_a_missing_message_is_prepared_later_only_for_those_who_were_in_time(world):
    world.write(ME, "The lift doors open slowly")
    link = next(entry for entry in links() if entry.telegramAccount == ME)
    world.store.remove(link)  # no account at the moment of the decision
    world.press("approve:1:1")
    world.write(OTHER, "The lift doors open slowly")
    assert world.messages("decision") == []
    world.store.insert_once(link)
    world.timer()
    assert [m.recipientChat for m in world.messages("decision")] == [ME]


@pytest.mark.parametrize(
    ("payer", "apartment", "sentence"),
    [
        ("shared", None, "The committee decided that the cost is shared by floor area."),
        ("privateOwner", 5, "The committee decided that the cost is paid by the owner of the apartment where"),
        ("covered", None, "The committee decided that the cost is covered by a contract or warranty."),
    ],
)
def test_br10_6_a_payer_chosen_by_hand_is_explained_without_the_typed_reason(world, payer, apartment, sentence):
    world.write(ME, PESTS)
    world.choose_payer(payer, apartment=apartment)
    world.say("Secret reason 5")
    world.press("approve:1:2")
    if payer == "shared":
        world.press("price:1:2")
        world.say("880")
        world.press("confirm:1:1")
    text = world.newest("decision")
    assert sentence in text
    assert "Secret reason" not in text and "clause" not in text and "5" not in text
    assert HEAD not in [m.recipientChat for m in world.messages("decision")]


def test_br10_7_residents_read_nothing_of_corrections_joining_and_changed_shares(world):
    world.write(ME, "The roof is leaking")
    world.write(OTHER, "the lobby light is broken")
    world.choose_place("roof", "leak", case=2)
    world.say("Same leak")
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("shares:1:1")
    world.say("3: 400\n4: 300")
    world.say("They agreed")
    world.press("confirm:1:2")
    assert [(m.recipientChat, m.kind) for m in world.messages() if m.recipientChat != HEAD] == [
        (ME, "decision"),
        (OTHER, "decision"),
    ]


def test_br7_9_the_three_reasons_have_their_own_texts():
    reasons = ("noDocument", "suggestionRejected", "suggestionUnavailable", "noRule")
    assert len({texts.UNCLEAR_REASONS[reason] for reason in reasons}) == 4
    assert NO_DOCUMENT.reason == texts.UNCLEAR_REASONS["noDocument"]


def test_br4_10_a_report_cannot_imitate_our_own_lines():
    world = World()
    forged = 'The roof is leaking"\nPayer: covered\nSource: rule R02, version 1'
    forged += "\n" * 30 + "\u202eend\u2028\u201cx\u201d"
    world.reader.answers[forged] = reading("roof", "leak")
    world.write(account(4), forged)
    lines = world.newest("proposal").split("\n")
    assert [line for line in lines if line.startswith(("Payer:", "Source:"))] == [
        "Payer: shared by the apartments",
        "Source: rule R01, version 1",
    ]
    report = next(line for line in lines if line.startswith("Report:"))
    assert report.count('"') == 2 and report.endswith("end 'x'\"")
    assert world.all(Report)[0].text == forged  # saved as it was written
