"""A new text: saved, read once, and a fault, a question, or a choice of its writer (step 9, BR12.1 to BR12.12)."""

import json
from dataclasses import replace

import pytest

from fairshare.ai_assistant import INSTRUCTIONS
from fairshare.conversation_router import Result
from fairshare.incoming_texts import route_of
from fairshare.model import HandledMessage, IncomingText, Report
from tests.u1.helpers import HEAD, STRANGER, account
from tests.u1.test_ai_assistant import ROOF, Model, reply
from tests.u2.world import PretendedSuggester
from tests.u3.world import BOTH, GATE, ME, OTHER, WARRANTY, World, asking, reading, unsure

REFUSAL = "I cannot answer this, ask the committee"


@pytest.fixture
def world():
    return World()


class Stopped(BaseException):
    pass


def key_of(world, key):
    return world.store.get(HandledMessage, messageKey=key)


# --- What the model says (BR12.3, BR12.4) --------------------------------------------------------


@pytest.mark.parametrize(
    ("fault", "question", "kind", "route"),
    [
        ("yes", "no", None, "fault"),
        ("no", "yes", "document", "question"),
        ("no", "no", None, "unclear"),
        ("yes", "yes", "document", None),
        ("unsure", "no", None, None),
        ("no", "unsure", "document", None),
        ("no", "yes", None, None),  # a question without a kind
    ],
)
def test_br12_3_the_reading_gives_the_route(fault, question, kind, route):
    assert route_of(replace(reading(), reports_fault=fault, asks_question=question, question_kind=kind)) == route


def test_br12_3_br12_4_one_call_reads_everything_and_only_listed_values_count():
    question = {**ROOF, "reportsFault": "no", "asksQuestion": "yes", "questionKind": "possibleShare"}
    text = "The roof: how much if it costs 4,400 shekels?"
    model = Model(reply({**question, "priceWords": "4,400 shekels", "liftRepair": "routine"}))
    found = model.read(text)
    assert (found.question_kind, found.price_words, found.lift_repair) == ("possibleShare", "4,400 shekels", "routine")
    assert len(model.asked) == 1
    wrong = {"questionKind": "secrets", "priceWords": "4000", "liftRepair": "maybe"}
    found = Model(reply({**question, **wrong, "fault": "liftRepairOutsideContract"})).read(text)
    assert (found.question_kind, found.price_words, found.lift_repair, found.fault) == (None, None, "none", "unknown")


def test_br12_4_a_fault_that_is_not_in_the_list_changes_nothing_for_a_report():
    model = Model(reply({**ROOF, "fault": "notInList"}), reply({**ROOF, "fault": "unknown"}))
    named, unnamed = model.read("The roof is ugly"), model.read("The roof is ugly")
    assert named == unnamed and (named.fault, named.question_kind) == ("unknown", None)


def test_br12_4_the_model_is_offered_a_value_for_a_fault_that_is_not_in_the_list():
    model = Model(reply(ROOF))
    model.read()
    body = json.loads(model.asked[0].content)
    offered = body["generationConfig"]["responseFormat"]["text"]["schema"]["properties"]["fault"]["enum"]
    assert offered[-2:] == ["unknown", "notInList"] and "liftRepairOutsideContract" not in offered
    assert "Use notInList" in body["systemInstruction"]["parts"][0]["text"]


def test_br12_4_only_a_possible_share_needs_a_fault_from_the_list():
    question = {**ROOF, "reportsFault": "no", "asksQuestion": "yes", "fault": "notInList"}
    text = "The roof, the lift"
    for kind in ("document", "ownReports", "other"):
        assert Model(reply({**question, "questionKind": kind})).read(text).question_kind == kind
    # For the lift the kind of repair decides, not the fault (BR13.10).
    lift = {**question, "questionKind": "possibleShare", "place": "lift", "placeWords": "the lift"}
    for repair, kind in (("outsideContract", "possibleShare"), ("routine", "possibleShare"), ("none", "other")):
        assert Model(reply({**lift, "liftRepair": repair})).read(text).question_kind == kind


# --- Saving and routes ---------------------------------------------------------------------------


def test_br12_2_the_text_is_saved_before_the_model_and_emptied_afterwards(world):
    assert world.submit(ME, GATE, key="tg-1") is Result.MORE_WORK
    saved = world.text("tg-1")
    assert (saved.text, saved.status, saved.residentId, saved.sortAttempts) == (GATE, "new", "res-04", 0)
    assert world.reader.asked == []
    assert world.service.router.carry_on("tg-1")
    done = world.text("tg-1")
    assert (done.text, done.priceWords, done.status, done.route) == (None, None, "done", "question")  # BR12.12
    assert key_of(world, "tg-1").result == "done"
    assert world.case() is None and world.reports() == []


def test_br12_3_a_fault_becomes_a_report_with_its_text(world):
    world.write(ME, "The roof is leaking", key="tg-1")
    assert (world.reports()[0].text, world.reports()[0].readingResult) == ("The roof is leaking", "read")
    assert (world.text("tg-1").text, world.text("tg-1").route) == (None, "fault")
    assert world.all(IncomingText)[0].status == "done" and world.questions() == []


def test_br12_8_neither_becomes_a_case_of_its_own_that_can_be_corrected(world):
    for sender in (ME, OTHER):
        world.write(sender, "Good morning")
    assert [report.caseId for report in world.reports()] == [1, 2]
    assert world.proposal(1).unclearReason == "notAFault"
    assert world.buttons("proposal") == ["correct:2:1", "reject:2:1", "notice:2"]


def test_br12_9_ac40_without_the_model_the_committee_head_chooses(world):
    world.write(ME, "The lift is broken")
    assert world.proposal().unclearReason == "modelUnavailable"
    assert '"The lift is broken"' in world.newest("proposal")
    assert world.choose_place("lift", "routineLiftFault") is Result.DONE
    assert world.proposal().payer == "covered"


def test_br12_1_the_committee_head_can_ask_and_an_unknown_account_is_not_saved():
    world = World(head=ME)
    assert "Bylaws, version 2, clause 7.4" in world.ask(GATE)
    assert world.write(STRANGER, GATE) is Result.REFUSED
    assert len(world.all(IncomingText)) == 1


def test_br12_1_a_price_that_is_awaited_goes_before_a_question():
    world = World(head=ME)
    world.write(ME, "The roof is leaking")
    world.press("approve:1:1", ME)
    world.press("price:1:1", ME)
    assert world.write(ME, "4400") is Result.DONE
    assert world.splits() == ["shown"] and world.questions() == []


# --- Three tries (BR12.11) -----------------------------------------------------------------------


def test_br12_11_after_three_stopped_rounds_a_text_is_an_unread_report(world):
    world.submit(ME, GATE, key="tg-1")
    asked = []

    def stop(*_):
        asked.append(world.text("tg-1").sortAttempts)
        raise Stopped

    world.reader.read = stop
    for _ in range(3):
        with pytest.raises(Stopped):
            world.service.router.carry_on("tg-1")
    assert asked == [1, 2, 3]  # counted before the model is asked
    world.clock.move(minutes=2)
    world.timer()
    assert world.proposal().unclearReason == "modelUnavailable" and len(asked) == 3


def test_br12_2_what_was_decided_meanwhile_wins_and_a_second_call_leaves_the_text_alone(world):
    def slow(*_):
        assert world.service.router.carry_on("tg-1") is False
        world.service.router._texts._decide(world.text("tg-1"), reading("lobby", "brokenLight"))
        return reading("roof", "leak")

    world.reader.read = slow
    world.write(ME, "Something", key="tg-1")
    assert world.about_case() == ("waitingForDecision", "lobby", None, "brokenLight")


# --- Question or Fault (workflow 20) -------------------------------------------------------------


def test_br12_5_an_unsure_text_is_asked_back_once(world):
    world.write(ME, BOTH, key="tg-1")
    message = world.messages("chooseKind")[0]
    assert message.recipientChat == ME
    assert message.text.endswith(f'Is this a question or a fault report?\n"{BOTH}"')
    assert message.buttons == ((("Question", "question:tg-1"), ("Fault", "fault:tg-1")),)
    assert (key_of(world, "tg-1").result, world.text("tg-1").status) == ("done", "asked")
    assert world.write(ME, BOTH, key="tg-1") is Result.DONE
    assert len(world.messages("chooseKind")) == 1 and world.case() is None


def test_ac21_fault_opens_one_case_and_the_first_press_counts(world):
    world.write(ME, "Lift?", key="tg-1")
    assert world.do("fault:tg-1", account=ME, key="tg-2") is Result.DONE
    assert world.about_case() == ("waitingForDecision", "lift", None, "unknown")
    assert world.press("question:tg-1", ME, key="tg-3") is Result.REFUSED
    assert world.do("fault:tg-1", account=ME, key="tg-2") is Result.DONE  # a repeat
    assert len(world.reports()) == 1 and world.questions() == []
    assert world.text("tg-1").pressKey == "tg-2" and world.reader.asked == [("Lift?", 4)]


def test_ac21_question_is_answered_with_the_saved_reading(world):
    world.picker.words = "The cost of repairing a leak in the roof"
    world.write(ME, "Roof?", key="tg-1")
    assert world.do("question:tg-1", account=ME) is Result.DONE
    assert "Bylaws, version 2, clause 3.1" in world.reply_to("tg-1")
    assert world.case() is None


def test_br12_6_a_question_without_a_kind_is_one_about_the_documents(world):
    world.write(ME, "Lift?", key="tg-1")
    world.do("question:tg-1", account=ME)
    assert world.questions() == [("document", "refused")] and world.reply_to("tg-1").endswith(REFUSAL)


def test_br12_6_after_fault_an_unknown_place_is_asked(world):
    world.write(ME, "A leak, maybe?", key="tg-1")
    world.do("fault:tg-1", account=ME)
    assert len(world.messages("askPlace")) == 1
    world.write(ME, "on the roof")
    assert world.proposal().ruleId == "R01"


def test_br12_6_ac35_another_account_cannot_press(world, capture_logs):
    world.write(ME, "Lift?", key="tg-1")
    for sender in (OTHER, HEAD, STRANGER):
        assert world.press("fault:tg-1", sender) is Result.REFUSED
    assert world.text("tg-1").status == "asked" and world.case() is None
    assert world.messages("buttonRefused") == []  # no message
    logged = capture_logs()
    assert "another account" in logged and not any(who in logged for who in (OTHER, HEAD, STRANGER, "Lift?"))


def test_br12_6_ac35_a_press_after_30_minutes_changes_nothing(world):
    world.write(ME, "Lift?", key="tg-1")
    world.clock.move(minutes=30)
    late = World(world.store, clock=world.clock)
    world.clock.move(seconds=1)
    assert late.press("fault:tg-1", ME, key="tg-20") is Result.REFUSED
    world.clock.move(seconds=-1)
    assert late.do("fault:tg-1", account=ME, key="tg-21") is Result.DONE


@pytest.mark.parametrize("value", ["fault:tg-", "fault:1:1", "question:tg-1:2", "question:abc", "fault:tg-1 "])
def test_br12_6_other_button_values_are_refused(world, value):
    world.write(ME, "Lift?", key="tg-1")
    assert world.press(value, ME) is Result.REFUSED
    assert world.press("fault:tg-77", ME) is Result.REFUSED  # no such text
    assert world.text("tg-1").status == "asked"


def test_br12_7_without_a_press_it_is_unclear_after_32_minutes(world):
    world.write(ME, "Lift?", key="tg-1")
    world.clock.move(minutes=32)
    world.timer()
    assert world.case() is None
    world.clock.move(seconds=1)
    world.timer()
    assert world.proposal().unclearReason == "notAFault"
    assert '"Lift?"' in world.newest("proposal")
    assert world.press("question:tg-1", ME) is Result.REFUSED


def test_br12_7_right_after_a_start_nothing_is_ended(world):
    world.write(ME, "Lift?", key="tg-1")
    world.clock.move(hours=2)
    world.restart()
    world.clock.move(seconds=119)
    world.timer()
    assert world.case() is None
    world.clock.move(seconds=1)
    world.timer()
    assert world.case() is not None


def test_br12_12_the_message_with_the_two_buttons_is_emptied_when_it_was_delivered(world):
    world.write(ME, "Lift?", key="tg-1")
    world.do("fault:tg-1", account=ME)
    assert "Lift?" in world.newest("chooseKind")  # not sent yet
    world.deliver()
    world.timer()
    assert world.newest("chooseKind") == ""
    world.write(OTHER, "Lift?", key="tg-9")
    world.deliver()
    world.timer()
    assert "Lift?" in world.newest("chooseKind")  # still open
    world.do("fault:tg-9", account=OTHER)
    assert world.newest("chooseKind") == ""


# --- While "where is it?" is open (workflow 21, BR12.10) -----------------------------------------


@pytest.fixture
def waiting(world):
    world.write(ME, "There's a leak", key="tg-1")
    assert len(world.awaited()) == 1
    return world


def test_br12_10_a_question_is_answered_and_the_place_stays_awaited(waiting):
    before = waiting.awaited()
    assert "clause 7.4" in waiting.ask(GATE)
    assert waiting.awaited() == before and waiting.case() is None
    waiting.write(ME, "in the lobby")
    assert waiting.about_case()[1:] == ("lobby", None, "leak")


def test_br12_10_an_unsure_text_is_the_answer_about_the_place(waiting):
    waiting.write(ME, "Roof?")
    assert waiting.proposal().ruleId == "R01" and waiting.messages("chooseKind") == []


def test_br12_4_br12_10_words_that_only_name_a_place_get_buttons_unless_a_place_is_awaited(waiting):
    assert "only name a thing, a place or a topic" in INSTRUCTIONS
    waiting.reader.answers["on the roof"] = unsure("roof")
    for writer in (ME, OTHER):
        waiting.write(writer, "on the roof")
    assert waiting.about_case()[1:] == ("roof", None, "leak")
    assert [message.recipientChat for message in waiting.messages("chooseKind")] == [OTHER]


def test_br12_10_without_the_model_the_committee_head_chooses_the_place(waiting):
    waiting.write(ME, "The lift is broken")
    assert waiting.proposal().unclearReason == "modelUnavailable"
    assert waiting.case(2) is None and len(waiting.reports()) == 1


def test_br12_10_a_second_text_waits_for_the_first(waiting):
    waiting.reader.answers["and the lobby light is broken"] = reading("lobby", "brokenLight")

    def while_the_first_is_read(*_):
        waiting.reader.read = type(waiting.reader).read.__get__(waiting.reader)
        waiting.submit(ME, "and the lobby light is broken", key="tg-11")
        assert waiting.service.router.carry_on("tg-11") is False
        return reading("roof", is_fault=False)

    waiting.reader.read = while_the_first_is_read
    waiting.write(ME, "on the roof", key="tg-10")
    # The first one completes the report; then the second one is a text of its own, without the timer.
    assert waiting.about_case(1)[1:] == ("roof", None, "leak")
    assert waiting.about_case(2)[1:] == ("lobby", None, "brokenLight")


def three_quick_texts(world):
    """All are saved before the first one is worked on. The calls of the later ones find that they wait."""
    for key, text in (("tg-10", GATE), ("tg-11", WARRANTY), ("tg-12", "in the lobby")):
        world.submit(ME, text, key=key)
    assert [world.service.router.carry_on(key) for key in ("tg-12", "tg-11")] == [False, False]


def statuses(world):
    return [world.text(key).status for key in ("tg-10", "tg-11", "tg-12")]


def test_br12_10_all_texts_that_waited_go_on_without_the_timer(waiting):
    three_quick_texts(waiting)
    assert waiting.service.router.carry_on("tg-10") is True
    assert statuses(waiting) == ["done", "done", "done"]
    assert waiting.about_case()[1:] == ("lobby", None, "leak") and len(waiting.questions()) == 2


def test_br12_10_after_25_seconds_the_rest_is_left_to_the_timer(waiting):
    router, reader, passed = waiting.service.router, waiting.reader, [0.0]
    read = reader.read

    def slow(*question):
        passed[0] += 14
        return read(*question)

    reader.read, router._seconds = slow, lambda: passed[0]
    three_quick_texts(waiting)
    assert router.carry_on("tg-10") is True
    assert statuses(waiting) == ["done", "done", "new"]
    waiting.clock.move(minutes=2)
    waiting.timer()
    assert statuses(waiting) == ["done", "done", "done"]


def test_br12_10_a_text_that_does_not_finish_ends_the_round(waiting):
    reader, asked = waiting.reader, []
    read = reader.read

    def broken(text, apartment):
        asked.append(text)
        return 1 / 0 if text == WARRANTY else read(text, apartment)

    reader.read = broken
    three_quick_texts(waiting)
    assert waiting.service.router.carry_on("tg-10") is True
    assert asked == [GATE, WARRANTY] and statuses(waiting) == ["done", "new", "new"]


def test_br12_10_the_place_stays_open_until_a_text_about_it_is_done(waiting):
    waiting.submit(ME, "on the roof", key="tg-10")
    waiting.clock.move(minutes=40)
    waiting.reader.read = lambda *_: pytest.fail("it is still being read by its own call")
    waiting.service.router._texts._busy.add("tg-10")
    waiting.timer()
    assert waiting.case() is None and len(waiting.awaited()) == 1
    del waiting.reader.read
    waiting.service.router._texts._busy.clear()
    waiting.timer()
    assert waiting.about_case()[1:] == ("roof", None, "leak") and waiting.awaited() == []


@pytest.mark.parametrize(
    ("answer", "cases"),
    [
        (reading("lobby", "brokenLight"), [("unknown", "leak"), ("lobby", "brokenLight")]),  # never lost
        (unsure(), [("unknown", "leak"), ("unknown", "unknown")]),
        (unsure("roof", question_kind="document"), [("unknown", "leak")]),
    ],
)
def test_br12_10_an_answer_whose_report_no_longer_waits_is_a_new_text(waiting, answer, cases):
    """The route "answer about the place" is saved, then the report ends before it is carried out."""
    router, texts = waiting.service.router, waiting.service.router._texts
    waiting.submit(ME, "in the lobby", key="tg-10")
    texts._decide(waiting.text("tg-10"), answer)
    assert waiting.text("tg-10").route == "placeAnswer"
    router.close_question(waiting.store.get(Report, reportId="report-tg-1"))
    assert router.carry_on("tg-10")
    assert [(case.place, case.fault) for case in map(waiting.case, range(1, len(cases) + 1))] == cases
    assert waiting.case(len(cases) + 1) is None and waiting.text("tg-10").status == "done"
    assert len(waiting.questions()) == (len(cases) == 1)


# --- What the timer finishes (workflow 9) --------------------------------------------------------


def test_workflow_9_the_timer_sorts_one_text_each_time_and_leaves_new_ones(world):
    world.clock.move(seconds=1)  # what is older than the start belongs to nobody any more
    for number, sender in enumerate((ME, OTHER, account(2))):
        world.submit(sender, GATE, key=f"tg-{number}")
    world.timer()
    assert world.reader.asked == []  # younger than a minute: their own call works on them
    world.clock.move(minutes=2)
    for count in (1, 2, 3, 3):
        world.timer()
        assert sum(text.status != "new" for text in world.all(IncomingText)) == count


PESTS = "Pests in the lobby"


@pytest.fixture
def left():
    """After a stop: a fault, a question of somebody else, and a case that waits for its payer."""
    world = World(suggester=PretendedSuggester())
    world.clock.move(seconds=1)
    router = world.service.router
    world.submit(account(2), PESTS, key="tg-3")
    router._texts.sort("tg-3")
    assert router.advance_text("tg-3", ask=False) is False
    world.submit(ME, "The roof is leaking", key="tg-1")
    world.submit(OTHER, GATE, key="tg-2")
    world.clock.move(minutes=2)
    assert world.case(1).currentProposalId is None
    return world


def broken_for(key, work):
    """The same work, but it fails for this text."""

    def do(*values, **options):
        if any(getattr(value, "messageKey", value) == key for value in values):
            raise RuntimeError("broken")
        return work(*values, **options)

    return do


def test_workflow_9_a_fault_that_cannot_be_saved_keeps_nobody_waiting(left):
    reports = left.service.router._cases.reports
    save, reports.save = reports.save, broken_for("tg-1", reports.save)
    for _ in range(4):
        left.timer()
    assert "clause 7.4" in left.reply_to("tg-2") and left.text("tg-2").status == "done"
    assert left.case(1).currentProposalId == "p-1-1" and left.suggester.asked == [("lobby", "pests")]
    assert (left.text("tg-1").status, left.text("tg-1").route) == ("decided", "fault")
    assert [text for text, _ in left.reader.asked].count("The roof is leaking") == 1
    reports.save = save
    left.timer()
    assert left.text("tg-1").status == "done" and left.about_case(2)[1:] == ("roof", None, "leak")


def test_workflow_9_after_a_failure_the_next_one_has_its_turn_in_the_same_call(left):
    left.reader.answers.pop("The roof is leaking")  # reading it raises
    left.timer()
    assert left.text("tg-1").status == "new" and left.reply_to("tg-2")
    assert left.suggester.asked == []  # one that succeeds is enough for one call
    left.timer()
    assert left.suggester.asked == [("lobby", "pests")]


def test_workflow_9_a_slow_failure_ends_the_call_and_goes_last_the_next_time(left):
    work, read, passed = left.service.open_work, left.reader.read, [0.0]

    def slow(text, apartment):
        passed[0] += 16
        return read(text, apartment)

    left.reader.read, work._seconds = slow, lambda: passed[0]
    left.reader.answers.pop("The roof is leaking")
    left.timer()
    assert left.text("tg-1").sortAttempts == 1 and left.text("tg-2").status == "new"
    left.timer()
    assert left.text("tg-1").sortAttempts == 1 and left.reply_to("tg-2")


def test_workflow_9_a_broken_case_keeps_no_other_case_waiting(left):
    router = left.service.router
    left.submit(account(3), "A crack in the roof", key="tg-4")
    router._texts.sort("tg-4")
    assert router.advance_text("tg-4", ask=False) is False
    left.clock.move(minutes=2)
    payers = left.service.router._cases.progress._payers
    payers.ask = broken_question("lobby", payers.ask)
    for _ in range(4):
        left.timer()
    assert left.case(1).currentProposalId is None and left.case(2).currentProposalId == "p-2-1"


def broken_question(place, ask):
    return lambda question: 1 / 0 if question.place == place else ask(question)


def test_workflow_9_damaged_data_about_one_text_does_not_fail_the_timer(left, capture_logs):
    left.write(account(5), "There's a leak", key="tg-50")
    left.submit(account(5), "on the roof", key="tg-51")
    stored = left.store.store_of(Report).tables["Report"]
    next(row for row in stored.values() if row["messageKey"] == "tg-50")["readingResult"] = "nonsense"
    left.clock.move(minutes=2)
    for _ in range(3):
        left.timer()
    assert "DamagedData" in capture_logs()
    assert left.reply_to("tg-2") and left.text("tg-1").status == "done"
    assert left.case(1).currentProposalId == "p-1-1"


def test_br12_10_an_answer_that_fails_three_times_does_not_hold_the_next_one(waiting):
    reports = waiting.service.router._cases.reports
    judge, reports.judge = reports.judge, broken_for("tg-10", reports.judge)
    waiting.submit(ME, "on the roof", key="tg-10")
    waiting.submit(ME, "in the lobby", key="tg-11")
    waiting.clock.move(minutes=2)
    waiting.timer()
    assert waiting.text("tg-11").status == "new"  # the first one still has its turn
    for _ in range(4):
        waiting.timer()
    assert waiting.text("tg-11").status == "done" and waiting.about_case(1)[1:] == ("lobby", None, "leak")
    reports.judge = judge
    waiting.timer()
    assert waiting.text("tg-10").status == "done"
    assert waiting.case(2).currentProposalId == "p-2-1"  # not lost: the committee head gets it


def test_br12_10_a_text_that_always_fails_does_not_hold_the_place_open(waiting):
    reports = waiting.service.router._cases.reports
    reports.judge = broken_for("tg-10", reports.judge)
    waiting.submit(ME, "on the roof", key="tg-10")
    waiting.clock.move(minutes=33)
    for _ in range(5):
        waiting.timer()
    assert waiting.awaited() == [] and waiting.about_case(1)[1:] == ("unknown", None, "leak")


def test_workflow_9_a_key_without_its_text_ends_as_not_saved(world, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(world.service.router._texts, "save", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            world.submit(ME, GATE, key="tg-1")
    world.clock.move(minutes=2)
    world.timer()
    assert key_of(world, "tg-1").result == "notSaved"
    assert world.submit(ME, GATE, key="tg-1") is Result.NOT_SAVED


@pytest.mark.parametrize("pending", ["report", "answer", "answer that became a report"])
def test_workflow_9_reports_of_the_first_release_that_nobody_read_get_a_case(world, pending):
    unread = {"residentId": "res-04", "receivedAt": world.clock.now(), "readingResult": "pending"}
    first = Report(reportId="report-old-1", messageKey="old-1", text="An old text", **unread)
    if pending != "report":
        first = replace(first, readingResult="placeMissing", place="unknown", fault="leak", urgency="normal")
        first = replace(first, placeAnswer="Old answer", answerMessageKey="old-2", answerReceivedAt=first.receivedAt)
    world.store.insert_once(first)
    world.store.insert_once(
        HandledMessage(messageKey="old-1", meaning="report", reportId="report-old-1", receivedAt=first.receivedAt)
    )
    if pending == "answer that became a report":
        world.store.insert_once(Report(reportId="report-old-2", messageKey="old-2", text="Old answer", **unread))
    world.clock.move(minutes=2)
    world.timer()
    world.timer()
    assert world.reader.asked == []
    assert all(report.caseId for report in world.reports())
    assert key_of(world, "old-1").result == "done"


def test_ac22_an_address_or_code_is_no_question(world):
    """Emergency words are found by the flows before the service gets a text (tests in flows/tests/u3)."""
    assert world.write(ME, "123456") is Result.DONE
    assert world.all(IncomingText) == [] and world.reader.asked == []


def test_br12_4_a_question_about_an_apartment_without_its_number_keeps_the_place(world):
    in_one = asking("possibleShare", "unknown", "burstPipe", "900", in_some_apartment=True)
    world.reader.answers["How much if a pipe bursts in an apartment and costs 900?"] = in_one
    world.submit(ME, "How much if a pipe bursts in an apartment and costs 900?", key="tg-1")
    world.service.router._texts.sort("tg-1")
    text = world.text("tg-1")
    assert (text.place, text.placeApartment, text.fault) == ("insideApartment", None, "burstPipe")
