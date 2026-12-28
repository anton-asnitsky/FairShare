"""Similar reports: joining, related cases, and a corrected case that matches another (workflow 15)."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from fairshare.conversation_router import Result
from fairshare.model import Case, CaseEvent, Emergency, Report
from tests.u1.helpers import HEAD, START, MovedClock, account
from tests.u2.world import PretendedSuggester, World

ME, OTHER, THIRD = account(4), account(7), account(9)
ROOF, LIGHT = "The roof is leaking", "the lobby light is broken"


@pytest.fixture
def world():
    world = World()
    world.write(ME, ROOF)
    return world


def cases_of(world):
    return [report.caseId for report in world.all(Report)]


def joined_from(world, case):
    return [event.reason for event in world.all(CaseEvent, caseId=case, action="joined")]


# --- A new report joins (15A) --------------------------------------------------------------------


def test_ac7_two_residents_report_the_roof_leak(world):
    world.write(OTHER, "The roof is leaking badly")
    assert len(world.all(Case)) == 1 and cases_of(world) == [1, 1]
    note = world.messages("reportJoined")[0]
    assert (note.recipientChat, note.buttons) == (HEAD, ())
    for part in ("Case 1", "from apartment 7", "waits for your decision", '"The roof is leaking badly"'):
        assert part in note.text
    assert [m for m in world.messages() if m.recipientChat == OTHER] == []  # BR6.4
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    assert world.splits() == ["confirmed"] and len(world.charges()) == 10
    assert [m.recipientChat for m in world.messages("decision")] == [ME, OTHER]


def test_br6_4_the_answer_to_a_joined_report_names_no_other_report(world):
    """Two residents who report the same get the same words, whoever was first."""
    results = [world.submit(sender, ROOF, key=key) for sender, key in ((OTHER, "b"), (account(1), "c"))]
    assert results == [Result.MORE_WORK] * 2
    for key in ("b", "c"):
        world.service.router.carry_on(key)
    assert cases_of(world) == [1, 1, 1]
    assert {m.recipientChat for m in world.messages()} == {HEAD}


def test_br6_3_only_the_urgency_can_rise(world):
    before, proposal = world.case(), world.proposal()
    world.write(OTHER, "The roof is leaking badly")
    assert (world.case(), world.proposal()) == (replace(before, urgency="urgent"), proposal)
    world.write(THIRD, ROOF)
    assert world.case().urgency == "urgent"


def test_fr6_5_a_report_after_the_confirmation_changes_no_money_and_gets_no_message(world):
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    world.press("confirm:1:1")
    charges = world.charges()
    world.write(THIRD, ROOF)
    assert cases_of(world) == [1, 1] and world.charges() == charges
    assert [m.recipientChat for m in world.messages("decision")] == [ME]
    assert "ten charges are saved" in world.newest("reportJoined")


@pytest.mark.parametrize("ending", ["reject:1:1", "close:1"])
def test_br6_1_an_ended_case_is_not_joined(world, ending):
    if ending == "close:1":
        world.choose_payer("covered")
        world.say("Agreed")
        world.press("approve:1:2")
    world.press(ending)
    world.write(OTHER, ROOF)
    assert cases_of(world) == [1, 2]


def test_br6_1_the_apartment_counts_and_the_lowest_number_wins(world):
    world.write(ME, "A pipe burst in apartment 2")
    world.write(OTHER, "A pipe burst in apartment 7")
    assert cases_of(world) == [1, 2, 3]
    world.store.insert_once(replace(world.case(2), caseId=9, originKey="report-old"))  # as from an older version
    world.write(THIRD, "A pipe burst in apartment 2")
    assert cases_of(world) == [1, 2, 3, 2]


def test_br6_2_unknown_never_matches():
    world = World()
    for sender in (ME, OTHER):
        world.write(sender, "Strange sounds in the lobby")
        world.write(sender, "The model is down")
    assert cases_of(world) == [1, 2, 3, 4]
    assert all(p.relatedCaseIds is None for p in map(world.proposal, range(1, 5)))
    assert world.messages("reportJoined") == []


def test_br6_1_an_answer_about_the_place_can_make_a_report_join(world):
    world.write(OTHER, "There's a leak")
    world.write(OTHER, "on the roof")
    assert cases_of(world) == [1, 1] and world.awaited() == []
    assert 'Answer to "Where is it?": "on the roof"' in world.newest("reportJoined")


def test_br10_5_a_report_that_came_too_late_is_noted_as_joined_at_the_moment_of_linking(world):
    """R-16: not at the time of the report."""
    world.submit(OTHER, ROOF, key="late")
    world.clock.move(minutes=5)
    world.service.router.carry_on("late")
    event = world.all(CaseEvent, action="joined")[0]
    assert event.occurredAt == world.clock.now() and world.all(Report)[1].receivedAt == START


def test_nfr8_two_reports_at_once_make_one_case():
    for _ in range(20):
        world = World()
        with ThreadPoolExecutor(5) as pool:
            waiting = [pool.submit(world.write, account(n), ROOF, key=f"k{n}") for n in range(1, 6)]
            for write in waiting:
                write.result(timeout=5)
        assert len(world.all(Case)) == 1 and set(cases_of(world)) == {1}
        assert len(world.messages("reportJoined")) == 4 and world.timer() == (0, 0)


def test_br11_3_a_report_waits_while_its_case_is_being_worked_on():
    world, results = World(suggester=PretendedSuggester()), []

    def meanwhile():
        world.submit(OTHER, "Pests in the lobby", key="b")
        with ThreadPoolExecutor(1) as other:
            results.append(other.submit(world.service.router.carry_on, "b").result(timeout=5))

    world.suggester.meanwhile = meanwhile
    world.write(ME, "Pests in the lobby", key="a")
    assert results == [False] and cases_of(world) == [1, None]
    world.timer()  # completes it, without asking the model again
    assert cases_of(world) == [1, 1] and len(world.suggester.asked) == 1


# --- Cases that are named (BR6.5) ----------------------------------------------------------------


def test_ac8_burst_pipes_in_two_apartments_warn_about_each_other():
    world = World()
    world.write(account(2), "A pipe burst in apartment 2")
    world.write(OTHER, "A pipe burst in apartment 7")
    assert world.proposal(1).relatedCaseIds is None and world.proposal(2).relatedCaseIds == (1,)
    assert "Possible duplicate: case 1, the same fault in apartment 2." in world.newest("proposal")


def test_fr6_2_another_fault_at_the_same_place_is_related(world):
    world.write(OTHER, "A crack in the roof")
    assert "Related: case 1, same place, another fault." in world.newest("proposal")
    world.write(ME, "A pipe burst in apartment 2")
    world.write(ME, "A drain is blocked in apartment 2")
    assert world.proposal(4).relatedCaseIds == (3,)
    world.write(ME, "A pipe burst in apartment 7")
    assert world.proposal(5).relatedCaseIds == (3,)  # not the drain of another apartment


@pytest.mark.parametrize(("days", "named"), [(14, True), (15, False)])
def test_fr6_3_a_case_that_ended_at_most_14_days_ago_is_named(world, days, named):
    world.press("reject:1:1")
    world.clock.move(days=days)
    world.write(OTHER, ROOF)
    assert (world.proposal(2).relatedCaseIds == (1,)) == named
    line = "Closed recently: case 1, same place and fault, rejected on 28 December."
    assert (line in world.newest("proposal")) == named


def test_br6_5_the_days_are_those_of_the_calendar_in_israel():
    """Closed on 1 January at 00:30 in Israel, which is still 31 December elsewhere."""
    world = World(clock=MovedClock(datetime(2026, 12, 31, 22, 30, tzinfo=UTC)))
    world.write(ME, ROOF)
    world.press("reject:1:1")
    world.clock.move(days=14, hours=23)
    world.write(OTHER, ROOF)
    assert "rejected on 1 January" in world.newest("proposal")


# --- A corrected case joins another one (15C) ----------------------------------------------------


@pytest.fixture
def two(world):
    """Case 1 is the roof leak, case 2 the light in the lobby with two reports."""
    world.write(OTHER, LIGHT)
    world.write(THIRD, LIGHT)
    return world


def join(world, case=2, number=1):
    world.choose_place("roof", "leak", case=case, number=number)
    return world.say("It is the same leak")


def test_fr6_6_a_corrected_case_that_matches_another_joins_it(two):
    assert join(two) is Result.MORE_WORK
    assert two.about_case(2) == ("joined", "roof", None, "leak") and two.case(2).joinedToCaseId == 1
    assert cases_of(two) == [1, 1, 1]
    assert [p.status for p in map(two.proposal, (1, 2))] == ["current", "replaced"]
    assert joined_from(two, 1) == ["case 2", "case 2"] and joined_from(two, 2)[-1] == "case 1"
    assert [m.text.splitlines()[1] for m in two.messages("caseJoined")] == ["Case 2 joined case 1."]
    assert len(two.messages("reportJoined")) == 1  # only the one of before; the moved ones need no note
    assert two.draft(2) is None and two.awaited() == []
    two.press("approve:1:1")
    two.press("price:1:1")
    two.say("4400")
    two.press("confirm:1:1")
    assert [m.recipientChat for m in two.messages("decision")] == [ME, OTHER, THIRD]


def test_br6_7_old_buttons_of_a_joined_case_name_the_other_case(two):
    join(two)
    before = {**two.snapshot(), "HandledMessage": [], "OutgoingMessage": []}
    for value in ("approve:2:1", "correct:2:1", "reject:2:1", "setplace:2:1:roof", "close:2"):
        assert two.do(value) is Result.REFUSED
        assert "Case 2 is joined to case 1." in two.newest("buttonRefused")
    assert {**two.snapshot(), "HandledMessage": [], "OutgoingMessage": []} == before


def test_br6_7_the_answer_follows_a_chain_of_joined_cases(two):
    two.write(ME, "The lift doors open slowly")
    two.choose_place("lobby", "brokenLight", case=3)
    two.say("Wrong place")
    assert two.case(3).joinedToCaseId == 2
    join(two)
    assert cases_of(two) == [1, 1, 1, 1]  # also the one that case 2 took over earlier
    two.press("approve:3:1")
    assert "Case 3 is joined to case 1." in two.newest("buttonRefused")


@pytest.mark.parametrize("stage", ["asked", "shown"])
def test_br6_6_the_money_of_the_joined_case_ends(two, stage):
    two.press("approve:2:1")
    two.press("price:2:1")
    if stage == "shown":
        two.say("880")
    join(two)
    assert two.case(2).state == "joined" and two.awaited() == []
    assert two.splits(2) == (["cancelled"] if stage == "shown" else [])
    assert two.press("confirm:2:1") is Result.REFUSED


def test_br6_3_after_the_decision_the_moved_reporters_get_no_message(two):
    two.choose_payer("covered")
    two.say("Agreed")
    two.press("approve:1:2")
    join(two)
    assert cases_of(two) == [1, 1, 1]
    two.restart()
    assert [m.recipientChat for m in two.messages("decision")] == [ME]


def test_br6_3_a_corrected_case_that_is_more_urgent_raises_the_other(world):
    world.write(OTHER, "A pipe burst in apartment 6 and it leaks into my flat")
    join(world)
    assert world.case(1).urgency == "urgent"


def test_br6_6_two_cases_corrected_to_match_each_other(two):
    """The first joins the second; the second finds no open match any more. One change at a time."""
    two.choose_place("lobby", "brokenLight", case=1)
    two.submit(HEAD, "First", key="r1")
    two.choose_place("roof", "leak", case=2)
    two.submit(HEAD, "Second", key="r2")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(two.service.router.carry_on, ("r1", "r2")))
    for _ in range(3):
        two.timer()
    states = sorted(c.state for c in two.all(Case))
    assert states == ["joined", "waitingForDecision"]
    still_open = next(c.caseId for c in two.all(Case) if c.state != "joined")
    assert cases_of(two) == [still_open] * 3 and two.timer() == (0, 0)


def test_r12_the_match_can_go_while_its_open_work_is_finished():
    """Case 1 is itself being changed to another place, so case 2 may not join it."""
    world = World()
    world.write(ME, ROOF)
    world.write(OTHER, LIGHT)
    world.choose_place("lobby", "brokenDoorOrGate", case=1)
    world.submit(HEAD, "First", key="r1")  # decided, not applied
    join(world)
    assert world.about_case(1) == ("waitingForDecision", "lobby", None, "brokenDoorOrGate")
    assert world.about_case(2) == ("waitingForDecision", "roof", None, "leak")
    assert cases_of(world) == [1, 2]


def test_workflow_16_a_match_that_appears_while_the_model_is_thinking_wins():
    world = World(suggester=PretendedSuggester())
    world.write(ME, ROOF)
    world.reader.answers["The garden is wet"] = replace(world.reader.answers[ROOF], place="garden")
    world.choose_place("garden", "leak")

    def meanwhile():
        world.suggester.meanwhile = lambda: None
        with ThreadPoolExecutor(1) as other:
            other.submit(world.write, OTHER, "The garden is wet").result(timeout=5)

    world.suggester.meanwhile = meanwhile
    world.say("It is the garden")
    assert (world.case(1).state, world.case(1).joinedToCaseId) == ("joined", 2)
    assert [p.proposalId for p in world.service.router._cases.file(1).proposals] == ["p-1-1"]


def test_br6_6_emergencies_move_too(two):
    """The records of step 13: a case that an emergency opened, with a report for its sender."""
    now = two.clock.now()
    emergency = Emergency(
        emergencyId="e1", messageKey="tg-e", text="Water everywhere", senderApartment=9, receivedAt=now, caseId=3
    )
    two.store.insert_once(emergency)
    two.store.insert_once(
        Case(caseId=3, originKey="e1", place="unknown", fault="unknown", urgency="urgent", openedAt=now)
    )
    two.store.insert_once(
        Report(
            reportId="report-tg-e", messageKey="tg-e", residentId="res-09", text="Water everywhere",
            receivedAt=now, caseId=3, urgency="urgent", readingResult="read",
        )
    )  # fmt: skip
    two.timer()
    assert two.history(3) == ["reported", "proposed"] and two.messages("reportJoined")[1:] == []
    assert 'Emergency message: "Water everywhere"' in two.newest("proposal")
    assert two.proposal(3).unclearReason == "placeOrFaultUnknown"
    two.choose_place("roof", "leak", case=3)  # both were unknown: no reason is needed
    assert two.case(3).state == "joined" and two.case(1).urgency == "urgent"
    assert two.all(Emergency)[0].caseId == 1 and cases_of(two) == [1, 2, 2, 1]
    assert joined_from(two, 1) == ["case 3", "case 3"]


def test_r14_a_moved_report_without_its_line_gets_it_on_the_case_it_belongs_to_now(two):
    join(two)
    lines = two.store.tables.tables["CaseEvent"]
    lost = [k for k, row in lines.items() if row["caseId"] == 1 and row["action"] == "joined"]
    for key in lost:
        del lines[key]
    two.restart()
    assert joined_from(two, 1) == ["case 2", "case 2"]
    assert two.history(2).count("reported") == 1
