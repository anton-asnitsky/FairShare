"""An own text, Send, Discard and the summary (workflows 30 and 31, step 8)."""

from dataclasses import replace
from datetime import timedelta

import pytest

from fairshare import texts
from fairshare.conversation_router import Result
from fairshare.model import CaseEvent, Emergency, OutgoingMessage, TelegramLink
from fairshare.outbox import Outcome
from tests.u4.world import FIRST_LINES, HEAD, ME, OTHER, OWN, WORDS, World, account

EVERYONE = {account(number) for number in range(1, 11)}
OVER = "This notice can no longer be changed or sent."
SEND_AGAIN = "Your text was not used as a notice. To report a fault, please send it again."
ALREADY_SENT = f"This notice was already sent. {SEND_AGAIN}"


@pytest.fixture
def world():
    world = World()
    world.write(ME, "The roof is leaking")
    return world


# --- Write my own (BR17.9) -----------------------------------------------------------------------


def test_br17_9_fr13_4_an_own_text_replaces_the_whole_notice(world):
    world.do("notice:1")
    assert world.do("ownnotice:1:1") is Result.DONE
    assert world.reply() == (
        "Case 1: please type the whole notice, up to 3,000 characters. Your next text within 30 minutes is the notice."
    )
    assert [(waiting.kind, waiting.caseId) for waiting in world.awaited()] == [("noticeText", 1)]
    assert world.say(f"  {OWN}\n") is Result.DONE
    assert world.notices() == [(1, 1, "replaced"), (1, 2, "unsent")]
    assert world.notice(1, 2).text == FIRST_LINES + OWN  # without the words of the AI
    assert world.newest("noticePreview") == (
        "To the committee head\nCase 1: draft, not sent. 10 residents would get it.\n\n" + FIRST_LINES + OWN
    )
    assert world.buttons("noticePreview") == ["sendnotice:1:2", "ownnotice:1:2", "dropnotice:1:2"]
    assert world.awaited() == [] and len(world.reports()) == 1


def test_br17_9_an_own_text_can_be_written_again_and_after_no_draft(world):
    world.writer.answer = None
    world.own_notice("First")
    world.do("ownnotice:1:2")
    world.say("Second")
    assert world.notices() == [(1, 1, "replaced"), (1, 2, "replaced"), (1, 3, "unsent")]
    assert world.do("ownnotice:1:2") is Result.REFUSED and world.reply() == OVER  # an old button


def test_br17_9_after_30_minutes_a_text_is_no_notice(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    asked = world.clock.now()
    assert world.submit(HEAD, "The code", key="tg-90", at=asked + timedelta(minutes=30, seconds=1)) is Result.REFUSED
    assert world.notices() == [(1, 1, "unsent")]
    world.clock.move(minutes=32, seconds=1)
    count = len(world.messages())
    world.timer()
    assert world.awaited() == [] and len(world.messages()) == count  # it ends without a message
    assert world.notices() == [(1, 1, "unsent")]  # and the notice stays


@pytest.mark.parametrize("value", ["sendnotice:1:1", "dropnotice:1:1"])
def test_br17_9_send_or_discard_on_the_old_preview_and_then_a_text(value):
    world = World(head=ME)  # a committee head who lives here, so a text could also be a report
    world.write(OTHER, "The roof is leaking")
    world.do("notice:1", account=ME)
    world.do("ownnotice:1:1", account=ME)
    assert world.do(value, account=ME) is Result.DONE
    world.write(ME, "the lobby light is broken")
    if value.startswith("send"):
        assert world.reply() == ALREADY_SENT and world.awaited() == []
        assert len(world.reports()) == 1 and world.copies()[OTHER] == FIRST_LINES + WORDS
    else:
        assert len(world.reports()) == 2 and world.case(2).fault == "brokenLight"  # read as any other text


def test_br17_9_the_end_of_the_case_does_not_make_the_text_a_report(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    world.press("reject:1:1")
    world.timer()
    assert len(world.awaited()) == 1
    assert world.say(OWN) is Result.REFUSED
    assert world.reply() == f"This notice can no longer be sent. {SEND_AGAIN}"
    assert world.awaited() == [] and world.notices() == [(1, 1, "ended")]


def test_br17_9_fr8_10_only_one_text_is_awaited_at_a_time(world):
    world.choose_payer("covered")
    assert [waiting.kind for waiting in world.awaited()] == ["reason"]
    world.do("notice:1")
    world.do("ownnotice:1:1")
    assert [waiting.kind for waiting in world.awaited()] == ["noticeText"] and world.draft() is None
    world.choose_payer("covered")
    assert [waiting.kind for waiting in world.awaited()] == ["reason"]
    assert world.say("Agreed") is Result.DONE or world.case().currentProposalId == "p-1-2"
    assert world.notices() == [(1, 1, "unsent")]  # it stays


def test_br17_9_a_price_ends_the_waiting_for_a_notice_and_the_other_way_round(world):
    world.do("notice:1")
    world.press("approve:1:1")
    world.do("ownnotice:1:1")
    world.press("price:1:1")
    assert [waiting.kind for waiting in world.awaited()] == ["price"]
    world.do("ownnotice:1:1")
    assert [waiting.kind for waiting in world.awaited()] == ["noticeText"]
    world.say("4400")
    assert world.splits() == [] and world.notice(1, 2).text == FIRST_LINES + "4400"


def test_br17_9_a_text_that_comes_while_a_new_draft_is_written_wins(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    world.choose_place("lobby", "leak")  # ends the waiting only when a reason is asked
    world.say("Wrong place")
    world.do("ownnotice:1:1")
    world.writer.meanwhile = lambda: world.say(OWN)
    world.do("notice:1")  # the old draft is outdated, so a new one is written
    assert world.notices() == [(1, 1, "ended"), (2, 1, "replaced"), (2, 2, "unsent")]
    assert world.notice(2, 2).text == FIRST_LINES + OWN


# --- Length and warnings (BR17.14, BR17.15) ------------------------------------------------------


def test_br17_14_fr13_8_a_text_that_is_too_long_is_not_cut(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    assert world.say("x" * 3214) is Result.REFUSED
    assert world.reply() == (
        "This text has 3,214 characters. A notice can have at most 3,000. I am still waiting for the text."
    )
    assert world.say("\U0001f600" * 1500 + "x") is Result.REFUSED  # an emoji counts as two
    assert "3,001 characters" in world.reply() and world.notices() == [(1, 1, "unsent")]
    assert world.say("\U0001f600" * 1500) is Result.DONE
    preview = world.newest("noticePreview")
    assert preview.endswith("\U0001f600" * 1500) and texts.units(preview) < texts.LIMIT


def test_br17_15_fr13_7_the_warning_stands_above_the_notice_and_send_works(world):
    send = world.own_notice("Apartment 9 is being repaired")[0]
    head, _, notice = world.newest("noticePreview").partition("\n\n")
    assert head.endswith("This text names an apartment. Everyone will read it.")
    assert notice == FIRST_LINES + "Apartment 9 is being repaired"
    assert world.do(send) is Result.DONE and world.copies()[ME] == notice


# --- An emergency word (BR17.16) -----------------------------------------------------------------

GAS = "The gas will be off on Tuesday. Write to committee@mail.example or call 054-1234567."


def test_br17_16_ac41_a_notice_with_an_emergency_word_is_kept_whole(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    for _ in range(2):  # the flow repeats the call if the answer is lost
        world.emergency("tg-70", GAS, account=HEAD)
    assert world.notice(1, 2).text == FIRST_LINES + GAS
    assert (world.notice(1, 2).originKey, world.notice(1, 2).warnings) == ("tg-70", ("emergencyWord",))
    assert "This text has an emergency word. Send it only if everyone" in world.newest("noticePreview")
    emergency, *others = world.all(Emergency)
    assert others == [] and "1234567" not in emergency.text and "@" not in emergency.text
    assert "The gas will be off on Tuesday" in emergency.text
    assert world.awaited() == [] and len(world.messages("noticePreview")) == 2
    assert world.do("sendnotice:1:2") is Result.DONE and world.copies()[ME] == FIRST_LINES + GAS


def test_br17_16_a_text_that_is_too_long_is_only_an_emergency(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    world.emergency("tg-70", "gas " * 800, account=HEAD)
    assert len(world.all(Emergency)) == 1 and world.notices() == [(1, 1, "unsent")]
    assert "I am still waiting for the text." in world.reply() and len(world.awaited()) == 1


@pytest.mark.parametrize("who", ["a resident", "nothing awaited", "too late"])
def test_br17_16_any_other_emergency_is_no_notice(world, who):
    world.do("notice:1")
    if who != "nothing awaited":
        world.do("ownnotice:1:1")
    late = world.clock.now() + timedelta(minutes=30, seconds=1)
    world.emergency("tg-70", GAS, ME if who == "a resident" else HEAD, at=late if who == "too late" else None)
    assert len(world.all(Emergency)) == 1 and world.notices() == [(1, 1, "unsent")]


def test_br17_16_an_emergency_after_send_says_that_it_was_saved(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    world.do("sendnotice:1:1")  # on the older preview
    for _ in range(2):
        world.emergency("tg-70", GAS, account=HEAD)
    assert world.reply() == (
        "This notice was already sent. Your text was not used as a notice. The emergency was saved."
    )
    assert len(world.all(Emergency)) == 1 and world.awaited() == [] and world.copies()[ME] == FIRST_LINES + WORDS


# --- Send (BR17.10 to BR17.12) -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "words"),
    [
        ("sendnotice:1:1", "Case 1: the notice goes out to 10 residents now. A summary follows."),
        ("dropnotice:1:1", "Case 1: the notice is discarded. Nobody gets it."),
    ],
)
def test_br17_11_br17_17_send_and_discard_are_confirmed_once(world, value, words):
    world.do("notice:1")
    for _ in range(2):  # the same press again
        assert world.do(value, key="tg-60") is Result.DONE
    world.timer()
    assert [message.text.partition("\n")[2] for message in world.messages("noticeReply")] == [words]


def test_br17_11_after_a_stop_the_timer_adds_the_confirmation(world):
    world.do("notice:1")
    sent = world.notice().moved("sending", sentAt=world.clock.now(), recipients=("res-04",), endKey="tg-99")
    world.store.update(sent)
    world.timer()
    world.timer()
    assert world.reply() == "Case 1: the notice goes out to 1 resident now. A summary follows."
    assert len(world.messages("noticeReply")) == 1 and set(world.copies()) == {ME}


def test_ac24_br17_11_br17_12_everyone_gets_the_own_text_once_and_there_is_one_summary(world):
    send = world.own_notice()[0]
    world.keys = 100
    assert world.do(send, key="tg-100") is Result.DONE
    world.restart()
    assert world.do(send, key="tg-100") is Result.DONE  # the same press again
    assert world.do(send) is Result.REFUSED and world.reply() == OVER  # a second press
    assert world.copies() == {chat: FIRST_LINES + OWN for chat in EVERYONE} and len(world.messages("notice")) == 10
    assert len(world.deliver()) > 10
    summaries = [message.text for message in world.messages("noticeSummary")]
    assert summaries == [
        "To the committee head\nCase 1: the notice was delivered to 10 residents. 0 could not be reached."
    ]
    assert world.notices() == [(1, 1, "replaced"), (1, 2, "finished")]
    assert world.messages("deliveryProblem") == []


def test_br17_10_an_ai_draft_is_not_sent_after_the_decision(world):
    world.do("notice:1")
    world.press("approve:1:1")
    world.press("price:1:1")
    world.say("4400")
    assert world.do("sendnotice:1:1") is Result.DONE  # only a price was added, and the shares are not confirmed
    world.do("notice:1")
    world.press("confirm:1:1")
    assert world.do("sendnotice:2:1") is Result.REFUSED
    assert "The case has changed, draft again" in world.reply()
    assert world.messages("noticeReply")[-1].buttons == ((("Draft a notice", "notice:1"),),)
    assert world.notices() == [(1, 1, "sending"), (2, 1, "ended")] and len(world.messages("notice")) == 10


def test_br17_10_an_ai_draft_is_not_sent_after_a_correction_but_an_own_text_is(world):
    world.do("notice:1")
    world.choose_payer("covered")
    world.say("Agreed")
    assert world.do("sendnotice:1:1") is Result.REFUSED and world.copies() == {}
    send = world.own_notice()[0]
    world.press("approve:1:2")  # now it is decided
    assert world.do(send) is Result.DONE and set(world.copies()) == EVERYONE


def test_br17_12_nobody_is_signed_in_and_then_one_signs_in(world):
    world.do("notice:1")
    links = world.all(TelegramLink)
    world.unlink(*range(1, 11))
    assert world.do("sendnotice:1:1") is Result.REFUSED
    assert "no resident is signed in" in world.reply() and world.notice().status == "unsent"
    world.store.insert_once(links[0])
    assert world.do("sendnotice:1:1") is Result.DONE
    world.store.insert_once(links[1])  # signed in after Send
    world.timer()
    assert set(world.copies()) == {links[0].telegramAccount}


def test_br17_12_a_resident_with_two_accounts_gets_one_copy_on_the_newer_one(world):
    link = world.store.get(TelegramLink, telegramAccount=ME)
    world.store.insert_once(replace(link, telegramAccount="900000044", linkedAt=link.linkedAt + timedelta(hours=1)))
    world.do("notice:1")
    assert "10 residents would get it." in world.newest("noticePreview")
    world.do("sendnotice:1:1")
    assert len(world.messages("notice")) == 10
    assert (ME in world.copies()) != ("900000044" in world.copies())
    decided_on = world.service.identity.account_of("res-04")
    assert decided_on in world.copies()


@pytest.mark.parametrize("value", ["sendnotice:7:1", "sendnotice:1:7", "ownnotice:1:7", "dropnotice:2:1"])
def test_br17_11_a_button_of_a_notice_that_does_not_exist_changes_nothing(world, value):
    world.do("notice:1")
    assert world.do(value) is Result.REFUSED and world.reply() == OVER
    assert world.notices() == [(1, 1, "unsent")] and world.copies() == {}


def test_br17_11_no_draft_cannot_be_sent(world):
    world.writer.answer = None
    world.do("notice:1")
    assert world.do("sendnotice:1:1") is Result.REFUSED and world.copies() == {}


# --- The summary (BR17.13) -----------------------------------------------------------------------


def test_br17_13_fr13_6_one_summary_with_three_numbers_after_30_minutes(world):
    world.do("notice:1")
    world.do("sendnotice:1:1")
    trouble = {account(3): Outcome.UNREACHABLE, account(5): Outcome.RETRY}
    world.deliver(trouble)
    assert world.messages("noticeSummary") == []
    world.clock.move(minutes=29)
    world.timer()
    assert world.messages("noticeSummary") == []
    world.clock.move(minutes=1)
    world.timer()
    assert world.newest("noticeSummary").partition("\n")[2] == (
        "Case 1: the notice was delivered to 8 residents. 1 could not be reached. 1 is still being tried."
    )
    assert len(world.deliver()) >= 1  # the last copy is still tried, and arrives
    assert len(world.messages("noticeSummary")) == 1 and world.messages("deliveryProblem") == []
    assert {message.status for message in world.messages("notice")} == {"delivered", "failed"}


def test_br17_13_the_last_result_brings_the_summary_at_once(world):
    world.do("notice:1")
    world.do("sendnotice:1:1")
    world.deliver({account(3): Outcome.UNREACHABLE})
    assert "delivered to 9 residents. 1 could not be reached." in world.newest("noticeSummary")
    assert world.notice().status == "finished" and world.notice().summaryAt


def test_br17_12_a_recipient_who_lost_the_account_counts_as_failed(world):
    world.do("notice:1")
    notice = world.notice()
    world.store.update(  # Send has counted, and the stop came before the first copy
        notice.moved("sending", sentAt=world.clock.now(), recipients=("res-01", "res-02"), endKey="tg-99")
    )
    world.unlink(2)
    world.timer()
    world.store.insert_once(TelegramLink(telegramAccount="900000092", residentId="res-02", linkedAt=world.clock.now()))
    world.timer()  # too late for this notice
    assert set(world.copies()) == {account(1)}
    world.deliver()
    assert "delivered to 1 resident. 1 could not be reached." in world.newest("noticeSummary")


# --- Discard and the end of the case (BR17.17) ---------------------------------------------------


def test_ac25_br17_17_after_discard_nobody_gets_anything(world):
    world.do("notice:1")
    case = world.case()
    assert world.do("dropnotice:1:1", key="tg-60") is Result.DONE
    assert world.do("dropnotice:1:1", key="tg-60") is Result.DONE  # the same press again
    assert world.do("sendnotice:1:1") is Result.REFUSED and world.reply() == OVER
    world.timer()
    assert world.copies() == {} and world.case() == case and world.notices() == [(1, 1, "discarded")]
    assert world.history()[-1] == "noticeDiscarded" and world.history().count("noticeDiscarded") == 1


@pytest.mark.parametrize("end", ["reject", "close", "join"])
def test_br17_17_fr13_9_the_end_of_the_case_ends_an_unsent_own_text(end):
    world = World()
    world.write(ME, "The roof is leaking" if end != "close" else "The lift doors open slowly")
    send = world.own_notice()[0]
    if end == "reject":
        world.press("reject:1:1")
    elif end == "close":
        world.press("approve:1:1")
        world.press("close:1")
    else:
        world.write(OTHER, "the lobby light is broken")
        world.choose_place("lobby", "brokenLight")
        world.say("The same")
        assert world.case(1).state == "joined"
    assert world.notice(1, 2).status == "ended"
    assert world.do(send) is Result.REFUSED and world.reply() == OVER and world.copies() == {}


def test_br17_17_a_notice_that_is_being_sent_goes_on_after_close():
    world = World()
    world.write(ME, "The lift doors open slowly")
    world.press("approve:1:1")
    world.do("notice:1")
    world.do("sendnotice:1:1")
    world.press("close:1")
    world.timer()
    world.deliver()
    assert world.notice().status == "finished" and len(world.copies()) == 10


# --- The trace (BR17.19) -------------------------------------------------------------------------


def test_br17_19_nfr31_history_and_logs_never_hold_the_text(world, capture_logs):
    send = world.own_notice("Secret words about the roof")[0]
    world.do(send)
    world.deliver({account(3): Outcome.UNREACHABLE, account(5): Outcome.RETRY})
    line = next(event for event in world.all(CaseEvent) if event.action == "noticeSent")
    assert (line.actorRole, line.reason, line.eventId) == ("committeeHead", "To 10 residents", "1:noticeSent:notice-1")
    everything = capture_logs() + repr(world.all(CaseEvent))
    assert "Secret" not in everything and ME not in everything and HEAD not in everything


def test_br17_9_another_account_cannot_type_the_notice(world):
    world.do("notice:1")
    world.do("ownnotice:1:1")
    world.write(OTHER, "the lobby light is broken")
    assert world.notices() == [(1, 1, "unsent")] and world.case(2).fault == "brokenLight"
    assert len(world.awaited()) == 1


def test_br17_11_every_copy_has_a_key_of_its_own(world):
    world.do("notice:1")
    world.do("sendnotice:1:1")
    keys = {message.messageId for message in world.all(OutgoingMessage, kind="notice")}
    assert keys == {f"notice:1:1:res-{number:02d}" for number in range(1, 11)}
