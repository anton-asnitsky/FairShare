"""Signing in with a code by email (workflow 12), and loading the addresses (BR3.10)."""

import json
from dataclasses import replace
from datetime import timedelta
from functools import partial
from shutil import copytree
from threading import Event, Thread
from time import monotonic

import pytest

from fairshare.conversation_router import Result
from fairshare.identity import Fingerprints, in_a_thread, new_code, read_address, read_code
from fairshare.load import DATA, LoadProblem, load, read_addresses, read_building_data
from fairshare.model import (
    AwaitedInput,
    HandledMessage,
    OutgoingMessage,
    Report,
    Resident,
    SignInCode,
    TelegramLink,
)
from fairshare.settings import AddressSettings
from tests.u1.helpers import HEAD, START, STRANGER, account
from tests.u1.test_stops_and_repeats import at_once
from tests.u2.world import FINGERPRINT_KEY, World, address

ME = account(4)
SECOND = "988888888"  # another account that is not signed in
UNKNOWN = "nobody@mail.example"
SENT = "If this address is registered, a code was sent."
WRONG = "This code is wrong or no longer valid. Send your email address to get a new one."


@pytest.fixture
def world():
    world = World()
    world.register_addresses()
    return world


def resident_of(world, sender=STRANGER):
    return world.service.identity.resident_of(sender)


def ask(world, text=None, sender=STRANGER, key=None):
    """Sends an address and gives the code of the email, if there was one."""
    before = len(world.mailer.sent)
    world.write(sender, text or address(4), key)
    return world.mailer.sent[-1][1] if len(world.mailer.sent) > before else None


# --- The way in ----------------------------------------------------------------------------------


def test_ac11_a_resident_signs_in_and_reports(world):
    assert world.write(STRANGER, "The roof is leaking") is Result.REFUSED
    assert "Please send your email address" in world.newest("notRegistered")
    code = ask(world)
    assert world.mailer.sent == [(address(4), code)]
    assert SENT in world.newest("codeSent")
    assert world.write(STRANGER, code) is Result.DONE
    assert "You are signed in" in world.newest("signedIn")
    assert resident_of(world) == "res-04"
    assert world.service.router.sender(STRANGER) == (True, 4)
    world.write(STRANGER, "The roof is leaking")
    assert [report.residentId for report in world.all(Report)] == ["res-04"]
    assert world.reader.asked == [("The roof is leaking", 4)]


def test_br3_4_nothing_else_works_without_signing_in(world):
    for text in ("The roof is leaking", "12345", "1234567", "a@b", "me@mail.example please", "4400"):
        assert world.write(STRANGER, text) is Result.REFUSED
    assert {m.kind for m in world.messages()} == {"notRegistered"}
    assert world.reports() == [] and world.all(SignInCode) == [] and world.reader.asked == []


def test_br3_8_messages_go_to_the_account_that_was_linked_last(world):
    world.write(ME, "The lift doors open slowly")
    world.clock.move(minutes=1)
    world.write(STRANGER, ask(world))
    world.press("approve:1:1")
    assert [m.recipientChat for m in world.messages("decision")] == [STRANGER]
    assert resident_of(world, ME) == "res-04"  # the first account stays signed in


def test_br8_20_the_committee_head_can_sign_in_while_a_price_is_awaited(world):
    world.write(ME, "The roof is leaking")
    code = ask(world, address(9), HEAD)
    world.press("approve:1:1")
    world.press("price:1:1")
    assert world.write(HEAD, code) is Result.DONE
    assert resident_of(world, HEAD) == "res-09"
    assert world.splits() == [] and len(world.all(AwaitedInput)) == 1
    assert world.write(HEAD, "440000") is Result.DONE  # six digits, but a price is awaited
    assert len(world.splits()) == 1


# --- Known and unknown addresses look the same (BR3.5, NFR5) -------------------------------------


def seen(world, sender):
    return [(m.kind, m.text, m.buttons) for m in world.messages() if m.recipientChat == sender]


def test_nfr5_known_and_unknown_addresses_get_the_same_replies_every_time(world):
    guesses = ["000000"] * 4
    for sender, text in ((STRANGER, address(4)), (SECOND, UNKNOWN)):
        for _ in range(4):
            world.write(sender, text)
        for guess in guesses:
            world.write(sender, guess)
    assert seen(world, STRANGER) == seen(world, SECOND)
    assert [kind for kind, *_ in seen(world, SECOND)] == ["codeSent"] * 3 + ["tooManyCodes"] + ["wrongCode"] * 4
    results = [h.result for h in world.all(HandledMessage)]
    assert results[:8] == results[8:] and len(results) == 16
    codes = [(c.status, c.attempts) for c in world.all(SignInCode)]
    assert codes[:3] == codes[3:] and len(codes) == 6
    assert {to for to, _ in world.mailer.sent} == {address(4)}


def test_nfr7_the_reply_does_not_wait_for_the_email(world):
    """Google takes a while; the answer comes at once, for both kinds of address, and nothing is locked."""
    world.in_background = in_a_thread
    go_on, sent = Event(), Event()
    world.mailer.meanwhile = lambda: go_on.wait(10) and sent.set()
    started = monotonic()
    assert world.write(STRANGER, address(4)) is Result.DONE
    assert world.write(SECOND, UNKNOWN) is Result.DONE
    other = Thread(target=lambda: world.write(ME, "The roof is leaking"))
    other.start()
    other.join(5)
    assert not other.is_alive() and world.case().state == "waitingForDecision"
    assert monotonic() - started < 5 and world.mailer.sent == []
    go_on.set()
    assert sent.wait(5)


def test_nfr5_the_same_work_is_done_for_both_kinds_of_address(world):
    """Counted instead of measured: saves and background tasks."""
    tasks = []
    world.in_background = tasks.append
    counts = []
    for sender, text in ((STRANGER, address(4)), (SECOND, UNKNOWN)):
        before = world.store.writes
        world.write(sender, text)
        counts.append((world.store.writes - before, len(tasks)))
    assert counts[0][0] == counts[1][0] and [tasks_ for _, tasks_ in counts] == [1, 2]


def test_br11_14_a_failed_email_does_not_change_the_reply(world, capture_logs):
    def fail():
        raise RuntimeError(f"no email to {address(4)}")

    world.mailer.meanwhile = fail
    assert world.write(STRANGER, address(4)) is Result.DONE
    assert SENT in world.newest("codeSent")
    assert "RuntimeError" in capture_logs() and address(4) not in capture_logs()


# --- What a code can do (BR3.6, BR3.7) -----------------------------------------------------------


@pytest.mark.parametrize(
    ("step", "works"),
    [(timedelta(minutes=10), True), (timedelta(minutes=10, seconds=1), False)],
)
def test_br3_7_a_code_is_valid_for_ten_minutes(world, step, works):
    code = ask(world)
    world.clock.move(seconds=step.total_seconds())
    assert world.write(STRANGER, code) is (Result.DONE if works else Result.REFUSED)
    assert (resident_of(world) == "res-04") is works


def test_br3_7_the_third_wrong_try_blocks_the_code(world):
    code = ask(world)
    for wrong in ("000001", "000002", "000003"):
        assert world.write(STRANGER, wrong) is Result.REFUSED
    assert world.write(STRANGER, code) is Result.REFUSED
    assert {m.text.partition("\n")[2] for m in world.messages("wrongCode")} == {WRONG}
    assert [(c.status, c.attempts) for c in world.all(SignInCode)] == [("blocked", 3)]
    assert resident_of(world) is None


def test_br3_7_two_wrong_tries_leave_one(world):
    code = ask(world)
    world.write(STRANGER, "000001")
    world.write(STRANGER, "000002")
    assert world.write(STRANGER, code) is Result.DONE


def test_br3_7_tries_at_once_are_all_counted():
    """Guessing in parallel does not give more than three tries."""
    for _ in range(10):
        world = World()
        world.register_addresses()
        code = ask(world)
        at_once(*[partial(world.write, STRANGER, f"00000{n}", f"tg-9{n}") for n in range(8)])
        assert [(c.status, c.attempts) for c in world.all(SignInCode)] == [("blocked", 3)]
        assert world.write(STRANGER, code) is Result.REFUSED


def test_br3_7_a_repeated_wrong_code_counts_once(world):
    ask(world)
    for _ in range(5):
        assert world.write(STRANGER, "000001", "tg-50") is Result.REFUSED
    assert [c.attempts for c in world.all(SignInCode)] == [1] and len(world.messages("wrongCode")) == 1


def test_br3_7_the_code_of_another_account_does_not_work(world):
    code = ask(world)
    assert world.write(SECOND, code) is Result.REFUSED  # without a code of its own
    ask(world, UNKNOWN, SECOND)
    assert world.write(SECOND, code) is Result.REFUSED  # and with one
    assert resident_of(world, SECOND) is None
    assert world.write(STRANGER, code) is Result.DONE  # its tries took nothing from the owner


def test_br3_7_a_new_code_cancels_the_earlier_one(world):
    first, second = ask(world), ask(world)
    assert [c.status for c in world.all(SignInCode)] == ["cancelled", "valid"]
    assert world.write(STRANGER, first) is Result.REFUSED
    assert world.write(STRANGER, second) is Result.DONE
    assert [c.status for c in world.all(SignInCode)] == ["cancelled", "used"]


def test_br3_7_a_code_works_once(world):
    code = ask(world)
    world.write(STRANGER, code)
    world.store.remove(world.store.get(TelegramLink, telegramAccount=STRANGER))
    assert world.write(STRANGER, code) is Result.REFUSED
    assert resident_of(world) is None


def test_br3_5_the_right_digits_for_an_unknown_address_sign_nobody_in(world):
    world.write(STRANGER, UNKNOWN)
    assert world.write(STRANGER, "100001") is Result.REFUSED
    assert resident_of(world) is None and world.mailer.sent == []


def test_br3_6_three_codes_in_an_hour(world):
    assert all(ask(world) for _ in range(3))
    world.clock.move(minutes=59)
    assert ask(world) is None
    assert "Too many tries" in world.newest("tooManyCodes")
    assert ask(world, sender=SECOND)  # counted for each account
    world.clock.move(minutes=1)
    assert ask(world)


def test_br3_6_addresses_at_once_give_three_codes(world):
    at_once(*[partial(world.write, STRANGER, address(4), f"tg-9{n}") for n in range(8)])
    assert len(world.all(SignInCode)) == len(world.mailer.sent) == 3
    assert [c.status for c in world.all(SignInCode)].count("valid") == 1


def test_br11_2_the_same_address_message_twice_gives_one_code(world):
    at_once(*[partial(world.write, STRANGER, address(4), "tg-50") for _ in range(5)])
    assert len(world.mailer.sent) == len(world.all(SignInCode)) == len(world.messages("codeSent")) == 1


# --- Signed in already (BR3.9) -------------------------------------------------------------------


@pytest.mark.parametrize("text", [address(7), UNKNOWN, "123456", " 123456 "])
def test_br3_9_an_address_or_code_of_a_signed_in_account_is_no_report(world, text):
    assert world.write(ME, text) is Result.DONE
    assert "You are signed in" in world.newest("signedIn")
    assert world.reports() == [] and world.reader.asked == [] and world.mailer.sent == []
    assert resident_of(world, ME) == "res-04"
    assert text.strip() not in repr(world.snapshot())


# --- What is stored and logged (BR11.13, NFR5) ---------------------------------------------------


def test_br11_13_no_code_and_no_address_is_stored_or_logged(world, capture_logs):
    codes = [ask(world), ask(world)]
    world.write(STRANGER, "555555")
    world.write(STRANGER, codes[1])
    world.write(STRANGER, address(4))
    world.timer()
    everything = capture_logs() + repr(
        [world.all(entity) for entity in (SignInCode, HandledMessage, OutgoingMessage, Resident, TelegramLink)]
    )
    for private in (*codes, "555555", address(4), FINGERPRINT_KEY):
        assert private not in everything


def test_br11_13_fingerprints_need_the_key_the_account_and_the_purpose():
    one, other = Fingerprints("one"), Fingerprints("other")
    assert one.of_code("123456", "1") == one.of_code("123456", "1")
    different = {
        one.of_code("123456", "1"),
        one.of_code("123456", "2"),
        other.of_code("123456", "1"),
        one.of_address("123456"),
    }
    assert len(different) == 4
    with pytest.raises(ValueError, match="no key"):
        Fingerprints("").of_code("123456", "1")


def test_br3_7_codes_have_six_digits_and_differ():
    codes = {new_code() for _ in range(200)}
    assert len(codes) > 150 and all(read_code(code) == code for code in codes)


@pytest.mark.parametrize(
    ("text", "read"),
    [
        (" Me+home@Mail.Example\n", "me+home@mail.example"),
        ("me@mail.example", "me@mail.example"),
        ("me@mail", None),
        ("me@@mail.example", None),
        ("me@mail.example, you@mail.example", None),
        ("me <me@mail.example>", None),
        ("me@mail.example\nyou@mail.example", None),
        ("", None),
    ],
)
def test_br3_5_what_counts_as_an_address(text, read):
    assert read_address(text) == read


@pytest.mark.parametrize("text", ["12345", "1234567", "12 34 56", "\u0661\u0662\u0663\u0664\u0665\u0666", "12345a"])
def test_br3_7_only_six_plain_digits_are_a_code(text):
    assert read_code(text) is None


def test_a_hostile_address_takes_no_time():
    started = monotonic()
    for text in ("a." * 5_000, "a@" + "a." * 5_000, "a@" + "a-" * 5_000, "@" * 10_000):
        assert read_address(text) is None
    assert monotonic() - started < 1


# --- What nobody sent again (BR11.15) ------------------------------------------------------------


@pytest.mark.parametrize(
    ("meaning", "saved", "result"),
    [
        ("signInEmail", False, "notSaved"),
        ("signInEmail", True, "done"),
        ("signInCode", False, "notSaved"),
        ("alreadySignedIn", False, "notSaved"),
    ],
)
def test_br11_15_left_over_messages_of_the_sign_in(world, meaning, saved, result):
    earlier = ask(world)
    world.store.insert_once(HandledMessage(messageKey="tg-50", meaning=meaning, receivedAt=START))
    if saved:
        code = world.all(SignInCode)[0]
        world.store.insert_once(replace(code, codeId="code-tg-50"))
    world.clock.move(minutes=2)
    world.timer()
    assert world.store.get(HandledMessage, messageKey="tg-50").result == result
    assert len(world.messages("codeSent")) == (2 if saved else 1)
    assert [c.status for c in world.all(SignInCode)] == (["cancelled", "valid"] if saved else ["valid"])
    assert len(world.mailer.sent) == 1 and earlier


# --- Loading the addresses (BR3.10) --------------------------------------------------------------


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "addresses.json"

    def write(content):
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return read_addresses(AddressSettings(FINGERPRINT_KEY, path), read_building_data().residents)

    return write


def entry(apartment, text=None):
    return {"residentId": f"res-{apartment:02d}", "address": text or address(apartment)}


def test_br3_10_only_fingerprints_are_loaded(file):
    world = World()
    addresses = file([entry(4, " Resident4@MAIL.example "), entry(7)])
    assert load(world.store, read_building_data(), [], addresses) == 2
    assert load(world.store, read_building_data(), [], addresses) == 0
    assert load(world.store, read_building_data(), []) == 0  # without the file they stay
    assert address(4) not in repr(world.all(Resident))
    assert sum(resident.emailFingerprint is not None for resident in world.all(Resident)) == 2
    assert world.write(STRANGER, ask(world)) is Result.DONE
    assert resident_of(world) == "res-04"


def test_br3_10_a_corrected_address_replaces_the_old_one_and_links_stay(world, file):
    assert load(world.store, read_building_data(), [], file([entry(4, "new@mail.example")])) == 1
    assert ask(world, address(4)) is None
    assert ask(world, "new@mail.example")
    assert resident_of(world, ME) == "res-04"


def test_br3_10_two_residents_can_exchange_their_addresses(world, file):
    assert load(world.store, read_building_data(), [], file([entry(4, address(7)), entry(7, address(4))])) == 2


@pytest.mark.parametrize(
    ("content", "named"),
    [
        ([entry(11)], "line 1 .* does not exist"),
        ([entry(4), entry(4, UNKNOWN)], "res-04 is there twice"),
        ([entry(4, "resident4")], "address of res-04"),
        ([entry(4, "m\u00fcller@mail.example")], "address of res-04"),
        ([{**entry(4), "address": 5}], "address of res-04"),
        ([{**entry(4), "residentId": ["res-04"]}], "line 1"),
        ([entry(4), {"residentId": "res-05"}], "line 2"),
        ([{**entry(4), "name": "x"}], "line 1"),
        ({"a": 1}, "not a list"),
        ("not JSON", "addresses"),
    ],
)
def test_br3_10_a_wrong_file_is_refused_without_showing_an_address(file, content, named):
    with pytest.raises(LoadProblem, match=named) as error:
        file(content)
    assert "@" not in str(error.value) and "resident4" not in str(error.value)


@pytest.mark.parametrize("content", [[entry(5, address(4))], [entry(5, UNKNOWN), entry(6, UNKNOWN)]])
def test_br3_10_an_address_belongs_to_one_resident(world, file, content):
    """Also compared with the addresses that were loaded before."""
    before = world.snapshot()
    with pytest.raises(LoadProblem, match="res-0[56] has the same address as res-0[45]") as error:
        load(world.store, read_building_data(), [], file(content))
    assert "@" not in str(error.value)
    assert world.snapshot() == before


def test_br3_10_two_residents_cannot_have_one_apartment(tmp_path):
    path = copytree(DATA, tmp_path / "data") / "building.json"
    building = json.loads(path.read_text(encoding="utf-8"))
    building["residents"][1]["apartmentNumber"] = building["residents"][0]["apartmentNumber"]
    path.write_text(json.dumps(building), encoding="utf-8")
    with pytest.raises(LoadProblem, match="apartment of another resident"):
        read_building_data(tmp_path / "data")


def test_nfr7_many_accounts_cannot_flood_one_mailbox(world):
    for number in range(12):
        assert ask(world, sender=str(977000000 + number)) is not None or number >= 10
        assert SENT in world.newest("codeSent")  # the reply does not change (BR3.5)
    assert len(world.mailer.sent) == 10
    assert ask(world, address(5), sender="977000099") is not None  # another address is not affected
    world.clock.move(hours=1, seconds=1)
    assert ask(world, sender="977000098") is not None
