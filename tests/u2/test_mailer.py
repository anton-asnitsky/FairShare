"""Sign-in at Google and emails with codes: BR11.13, BR11.14. Nothing here calls Google."""

import base64
import hashlib
import http.client
import json
import logging
import socket
import stat
import time
from collections import namedtuple
from datetime import UTC, datetime
from email import message_from_bytes
from email.policy import default
from queue import Queue
from threading import Event, Thread
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx
import pytest

from fairshare import google_signin, mailer
from fairshare.google_signin import ONLY_SEND, TOKEN_URL, load_signin, main, run, save_signin
from fairshare.mailer import SEND_URL, GmailMailer, NoMailer, open_mailer
from fairshare.model import StoreName
from fairshare.record_store import RecordStore
from fairshare.record_store.backup import backup
from fairshare.record_store.memory import MemoryStore
from fairshare.settings import GoogleSettings

ADDRESS, CODE = "dana.levi@residents.example", "483920"
CLIENT, SECRET = "invented-client-id", "invented-client-secret"
REFRESH, ACCESS, GOOGLE_CODE = "invented-refresh-token", "invented-access-token", "invented-google-code"
PRIVATE = (ADDRESS, "dana.levi", CODE, SECRET, REFRESH, ACCESS, GOOGLE_CODE)
MORE = f"{ONLY_SEND} https://www.googleapis.com/auth/gmail.readonly"

SENT = httpx.Response(200, json={"id": "m1"})
ENDED = httpx.Response(400, json={"error": "invalid_grant", "error_description": REFRESH})


def access(token=ACCESS, **extra):
    return httpx.Response(200, json={"access_token": token, "expires_in": 3599, "scope": ONLY_SEND, **extra})


def gmail_error(status, reason, place="errors"):
    return httpx.Response(status, json={"error": {"code": status, "message": ADDRESS, place: [{"reason": reason}]}})


class Google:
    """Gives the prepared answers one after the other, and keeps what it was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked = []

    def __call__(self, request):
        self.asked.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer() if callable(answer) else answer

    @property
    def urls(self):
        return [str(request.url) for request in self.asked]

    def form(self, number=0):
        return dict(parse_qsl(self.asked[number].content.decode()))

    def email(self, number=-1):
        raw = json.loads(self.asked[number].content)["raw"]
        return message_from_bytes(base64.urlsafe_b64decode(raw), policy=default)


class Time:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def wait(self, seconds):
        self.now += seconds


@pytest.fixture
def google(tmp_path):
    return GoogleSettings(CLIENT, SECRET, tmp_path / "google-signin.json")


@pytest.fixture
def signed_in(google):
    save_signin(google.signin_file, REFRESH, datetime.now(UTC))
    return google


@pytest.fixture
def seen(capture_logs, caplog, capsys):
    """Everything that is logged by anyone, at every level, or printed."""
    caplog.set_level(logging.DEBUG)
    printed = []

    def everything():
        printed.extend(capsys.readouterr())
        return capture_logs() + caplog.text + "".join(printed)

    return everything


def send(settings, *answers):
    """The result, what Google was asked, and the moved clock."""
    stand_in, clock = Google(*answers), Time()
    sender = GmailMailer(settings, httpx.MockTransport(stand_in), clock, clock.wait)
    return sender.send_code(ADDRESS, CODE), stand_in, clock


# --- Sending ---------------------------------------------------------------------------------------


def test_br11_14_a_code_is_sent_as_a_plain_english_email(signed_in, seen):
    worked, asked, _ = send(signed_in, access(), SENT)
    assert worked is True
    assert asked.urls == [TOKEN_URL, SEND_URL]
    assert asked.form() == {
        "grant_type": "refresh_token",
        "refresh_token": REFRESH,
        "client_id": CLIENT,
        "client_secret": SECRET,
    }
    assert asked.asked[1].headers["Authorization"] == f"Bearer {ACCESS}"
    email = asked.email()
    assert (email["To"], email["From"], email.get_content_type()) == (ADDRESS, None, "text/plain")
    text = email.get_content()
    assert CODE in text and "10 minutes" in text and "ignore this email" in text
    assert CODE not in email["Subject"]
    assert not any(value in seen() for value in PRIVATE)


def test_br11_14_the_access_token_is_used_again_until_it_ends(signed_in):
    stand_in, clock = Google(access(), SENT, SENT, access(), SENT), Time()
    sender = GmailMailer(signed_in, httpx.MockTransport(stand_in), clock)
    assert sender.send_code(ADDRESS, CODE) and sender.send_code(ADDRESS, CODE)
    clock.now = 3590.0
    assert sender.send_code(ADDRESS, CODE)
    assert stand_in.urls == [TOKEN_URL, SEND_URL, SEND_URL, TOKEN_URL, SEND_URL]


def test_br11_14_a_sign_in_saved_later_or_renewed_needs_no_restart(google, seen):
    stand_in = Google(access(), SENT, access("second-access"), SENT)
    sender = open_mailer(google, httpx.MockTransport(stand_in))
    assert sender.send_code(ADDRESS, CODE) is False
    assert "nobody has signed in at Google yet; run scripts/google-signin.ps1" in seen()
    save_signin(google.signin_file, REFRESH, datetime.now(UTC))
    assert sender.send_code(ADDRESS, CODE) is True
    save_signin(google.signin_file, "second-refresh", datetime.now(UTC))
    assert sender.send_code(ADDRESS, CODE) is True
    assert stand_in.form(2)["refresh_token"] == "second-refresh"


def test_br11_14_without_the_settings_no_email_is_sent(google, seen):
    sender = open_mailer(GoogleSettings("", SECRET, google.signin_file))
    assert isinstance(sender, NoMailer)
    assert sender.send_code(ADDRESS, CODE) is False
    assert "a Gmail setting is missing" in seen()
    assert not any(value in seen() for value in PRIVATE)


# --- Failures --------------------------------------------------------------------------------------

BAD_TOKEN = gmail_error(401, "authError")
RENEW = "run scripts/google-signin.ps1 again"
FINAL = {
    "the sign-in ended": ([ENDED], RENEW),
    "made with another client": ([httpx.Response(401, json={"error": "unauthorized_client"})], RENEW),
    "401 again after a refresh": ([access(), BAD_TOKEN, access(), BAD_TOKEN], RENEW),
    "wrong client": ([httpx.Response(401, json={"error": "invalid_client"})], "does not accept GMAIL_CLIENT_ID"),
    "deleted client": ([httpx.Response(401, json={"error": "deleted_client"})], "was deleted at Google"),
    "Gmail is off": ([access(), gmail_error(403, "accessNotConfigured")], "Gmail API is not switched on"),
    "Gmail is off, new form": ([access(), gmail_error(403, "SERVICE_DISABLED", "details")], "not switched on"),
    "may not send": ([access(), gmail_error(403, "insufficientPermissions")], "not one for sending email only"),
    "daily limit": ([access(), gmail_error(403, "dailyLimitExceeded")], "refused the message with status 403"),
    "bad message": ([access(), gmail_error(400, "invalidArgument")], "refused the message with status 400"),
    "unknown refusal": ([httpx.Response(400, text=REFRESH)], "refused the call with status 400"),
    "more permissions": ([access(scope=MORE)], "not one for sending email only"),
    "other permission": ([access(scope="openid")], "not one for sending email only"),
}


@pytest.mark.parametrize("case", FINAL)
def test_br11_14_a_lasting_failure_is_named_once_and_not_tried_again(signed_in, capture_logs, seen, case):
    answers, reason = FINAL[case]
    worked, asked, clock = send(signed_in, *answers)
    assert worked is False
    assert asked.answers == [] and clock.now == 0
    assert reason in capture_logs()
    assert len(capture_logs().splitlines()) == 1
    assert not any(value in seen() for value in PRIVATE)


SHORT = {
    "429": gmail_error(429, "rateLimitExceeded"),
    "500": httpx.Response(500, text=ADDRESS),
    "503": httpx.Response(503),
    "403 rate limit": gmail_error(403, "rateLimitExceeded"),
    "403 rate limit of the user": gmail_error(403, "userRateLimitExceeded"),
    "timeout": httpx.ReadTimeout(ADDRESS),
    "no connection": httpx.ConnectError(ADDRESS),
}


@pytest.mark.parametrize("case", SHORT)
def test_br11_14_a_short_failure_is_tried_once_more(signed_in, capture_logs, seen, case):
    worked, asked, clock = send(signed_in, access(), SHORT[case], SENT)
    assert worked is True
    assert asked.urls == [TOKEN_URL, SEND_URL, SEND_URL]
    assert clock.now >= 1
    worked, asked, _ = send(signed_in, access(), SHORT[case], SHORT[case], SENT)
    assert worked is False
    assert asked.answers == [SENT]
    assert len(capture_logs().splitlines()) == 3
    assert not any(value in seen() for value in PRIVATE)


@pytest.mark.parametrize("answer", [httpx.Response(502), httpx.Response(200, text="<html>"), httpx.ReadTimeout("")])
def test_br11_14_a_short_failure_of_the_sign_in_service_is_tried_once_more(signed_in, answer):
    worked, asked, _ = send(signed_in, answer, access(), SENT)
    assert worked is True
    assert asked.urls == [TOKEN_URL, TOKEN_URL, SEND_URL]


def test_br11_14_a_token_that_ended_early_is_renewed_once(signed_in, capture_logs):
    worked, asked, _ = send(signed_in, access("early-end"), BAD_TOKEN, access(), SENT)
    assert worked is True
    assert asked.asked[3].headers["Authorization"] == f"Bearer {ACCESS}"
    assert capture_logs() == ""


def test_br11_14_a_slow_google_never_takes_longer_than_the_limit(signed_in, monkeypatch, capture_logs):
    monkeypatch.setattr(mailer, "TIME_LIMIT", 0.2)
    released = Event()
    sender = GmailMailer(signed_in, httpx.MockTransport(Google(lambda: released.wait(5) and ENDED)))
    start = time.monotonic()
    assert sender.send_code(ADDRESS, CODE) is False
    assert time.monotonic() - start < 2
    assert "Google was too slow" in capture_logs()
    released.set()


def test_br11_14_no_call_starts_after_the_time_is_up(signed_in):
    clock = Time()

    def slow():
        clock.now += 19
        raise httpx.ReadTimeout("")

    stand_in = Google(access(), slow, SENT)
    sender = GmailMailer(signed_in, httpx.MockTransport(stand_in), clock, clock.wait)
    assert sender.send_code(ADDRESS, CODE) is False
    assert stand_in.answers == [SENT]


def test_br11_14_each_call_gets_only_the_time_that_is_left(signed_in):
    _, asked, _ = send(signed_in, access(), gmail_error(429, "x"), SENT)
    assert [request.extensions["timeout"]["read"] for request in asked.asked] == [10, 10, 18]


def test_br11_14_an_unexpected_fault_is_not_raised(signed_in, seen):
    worked, _, _ = send(signed_in, access(), RuntimeError(f"{ADDRESS} {CODE}"))
    assert worked is False
    assert "RuntimeError" in seen()
    assert not any(value in seen() for value in PRIVATE)


@pytest.mark.parametrize(
    "address",
    [
        f"{ADDRESS}\r\nBcc: other@residents.example",
        f"{ADDRESS}\nBcc: other@residents.example",
        f"{ADDRESS}\n",
        f"{ADDRESS}, other@residents.example",
        f"Other <{ADDRESS}>",
        "dana.levi",
        "",
    ],
)
def test_br11_14_an_address_cannot_add_a_header_or_a_receiver(signed_in, seen, address):
    stand_in = Google()
    assert GmailMailer(signed_in, httpx.MockTransport(stand_in)).send_code(address, CODE) is False
    assert stand_in.asked == []
    assert "cannot be used for an email" in seen()
    assert not any(value in seen() for value in PRIVATE)


def test_br11_14_a_long_address_arrives_unchanged():
    address = f"{'a' * 64}@{'b' * 60}.{'c' * 60}.example"
    email = message_from_bytes(mailer.make_email(address, CODE).as_bytes(), policy=default)
    assert [found.addr_spec for found in email["To"].addresses] == [address]


# --- The saved sign-in -----------------------------------------------------------------------------


def test_br11_14_only_the_service_can_read_the_saved_sign_in(signed_in):
    path = signed_in.signin_file
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [found.name for found in path.parent.iterdir()] == [path.name]
    saved = load_signin(path)
    assert saved.refresh_token == REFRESH
    assert REFRESH not in repr(saved)


def test_br11_14_a_failed_save_keeps_the_earlier_sign_in(signed_in, monkeypatch):
    def full(*_):
        raise OSError

    monkeypatch.setattr(google_signin.os, "replace", full)
    with pytest.raises(OSError):
        save_signin(signed_in.signin_file, "other", datetime.now(UTC))
    assert load_signin(signed_in.signin_file).refresh_token == REFRESH
    assert len(list(signed_in.signin_file.parent.iterdir())) == 1


@pytest.mark.parametrize(
    "content",
    ["", "[]", "{}", *(json.dumps({"refreshToken": t, "scope": s}) for t, s in (("", ONLY_SEND), ("x", MORE)))],
)
def test_br11_14_a_damaged_or_wider_saved_sign_in_sends_nothing(google, capture_logs, content):
    google.signin_file.write_text(content, encoding="utf-8")
    worked, asked, _ = send(google)
    assert worked is False
    assert asked.asked == []
    assert RENEW in capture_logs()


def test_br11_14_a_backup_does_not_hold_the_sign_in(signed_in):
    tables, private = MemoryStore(), MemoryStore(StoreName.PRIVATE)
    tables.prepare()
    private.prepare()
    file = signed_in.signin_file.parent / "backup.json"
    backup(RecordStore(tables, private), file)
    assert REFRESH not in file.read_text(encoding="utf-8")


# --- Signing in at Google --------------------------------------------------------------------------


Page = namedtuple("Page", "status headers text")


class Person:
    """Runs the sign-in and plays the browser that Google sends back."""

    def __init__(self, google, *answers, seconds=5.0):
        self.google = Google(*answers)
        self.lines, self.result = Queue(), Queue()
        settings = (google, 0, httpx.MockTransport(self.google), seconds, self.lines.put)
        Thread(target=lambda: self.result.put(run(*settings)), daemon=True).start()
        self.lines.get(timeout=5)
        self.address = self.lines.get(timeout=5)
        self.lines.get(timeout=5)
        self.asked = dict(parse_qsl(urlsplit(self.address).query))

    def come_back(self, **values):
        values = {"state": self.asked["state"], "scope": ONLY_SEND, **values}
        return self.call(f"/?{urlencode(values, doseq=True)}")

    def call(self, path):
        """Not with httpx, whose own log would show the code of this stand-in for a browser."""
        browser = http.client.HTTPConnection("127.0.0.1", urlsplit(self.asked["redirect_uri"]).port, timeout=5)
        try:
            browser.request("GET", path)
            answer = browser.getresponse()
            return Page(answer.status, str(answer.headers), answer.read().decode())
        finally:
            browser.close()

    def end(self):
        """Whether it worked, and the last line."""
        return self.result.get(timeout=5), self.lines.get(timeout=5)


def lasting(**extra):
    return access(refresh_token=REFRESH, **extra)


def test_br11_14_signing_in_asks_only_for_sending_and_saves_the_result(google, seen):
    person = Person(google, lasting())
    parts = urlsplit(person.address)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://accounts.google.com/o/oauth2/v2/auth"
    asked = dict(person.asked)
    redirect_uri, challenge = asked.pop("redirect_uri"), asked.pop("code_challenge")
    assert len(asked.pop("state")) >= 40
    assert asked == {
        "client_id": CLIENT,
        "response_type": "code",
        "scope": ONLY_SEND,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    assert redirect_uri.startswith("http://127.0.0.1:")

    page = person.come_back(code=GOOGLE_CODE)
    worked, line = person.end()
    assert worked is True and "The sign-in is saved" in line
    assert page.status == 200 and "It worked" in page.text
    form = person.google.form()
    verifier = form.pop("code_verifier")
    digest = hashlib.sha256(verifier.encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == challenge
    assert form == {
        "grant_type": "authorization_code",
        "code": GOOGLE_CODE,
        "client_id": CLIENT,
        "client_secret": SECRET,
        "redirect_uri": redirect_uri,
    }
    assert person.google.urls == [TOKEN_URL]
    assert load_signin(google.signin_file).refresh_token == REFRESH
    shown = seen() + page.text + page.headers + line + person.address
    assert not any(value in shown for value in (*PRIVATE, verifier))


def test_br11_14_the_sign_in_warns_when_google_sets_an_end_date(google):
    person = Person(google, lasting(refresh_token_expires_in=604799))
    person.come_back(code=GOOGLE_CODE)
    worked, line = person.end()
    assert worked is True and "end date" in line


REFUSED = {
    "more permissions": (lasting(scope=MORE), "other permissions"),
    "other permission": (lasting(scope="openid"), "other permissions"),
    "no permission named": (lasting(scope=None), "other permissions"),
    "no lasting sign-in": (access(), "no lasting sign-in"),
    "code not accepted": (ENDED, "did not accept this sign-in"),
    "wrong client": (httpx.Response(401, json={"error": "invalid_client"}), "GMAIL_CLIENT_SECRET"),
    "Google fails": (httpx.Response(503), "status 503"),
    "Google cannot be reached": (httpx.ConnectError(GOOGLE_CODE), "cannot be reached"),
    "unexpected fault": (RuntimeError(GOOGLE_CODE), "RuntimeError"),
}


@pytest.mark.parametrize("case", REFUSED)
def test_br11_14_a_sign_in_that_fails_saves_nothing_and_says_why(google, seen, case):
    answer, reason = REFUSED[case]
    person = Person(google, answer)
    page = person.come_back(code=GOOGLE_CODE)
    worked, line = person.end()
    assert worked is False and reason in line
    assert page.status == 400 and "did not work" in page.text
    assert not google.signin_file.exists()
    assert not any(value in seen() + page.text + line for value in PRIVATE)


def test_br11_14_a_refusal_on_googles_page_keeps_the_earlier_sign_in(signed_in):
    person = Person(signed_in)
    page = person.come_back(error="access_denied")
    worked, line = person.end()
    assert worked is False and "refused or cancelled" in line
    assert page.status == 400
    assert person.google.asked == []
    assert load_signin(signed_in.signin_file).refresh_token == REFRESH


def test_br11_14_a_wrong_state_changes_nothing_and_the_right_one_still_works(google):
    person = Person(google, lasting())
    for wrong in ("wrong", "", "é", ["wrong", person.asked["state"]]):
        page = person.come_back(state=wrong, code=GOOGLE_CODE)
        assert page.status == 400 and "does not belong" in page.text
    assert person.call("/favicon.ico").status == 404
    assert person.call("/").status == 404
    assert person.google.asked == [] and not google.signin_file.exists()
    assert person.come_back(code=GOOGLE_CODE).status == 200
    assert person.end()[0] is True


def test_br11_14_a_second_call_is_turned_away(google):
    begun, go_on = Event(), Event()

    def slow():
        begun.set()
        go_on.wait(5)
        return lasting()

    person = Person(google, slow)
    first = Queue()
    Thread(target=lambda: first.put(person.come_back(code=GOOGLE_CODE)), daemon=True).start()
    assert begun.wait(5)
    second = person.come_back(code="other-code")
    assert second.status == 409 and "already used" in second.text
    go_on.set()
    assert first.get(timeout=5).status == 200
    assert person.end()[0] is True
    assert len(person.google.asked) == 1


def test_br11_14_waiting_for_the_person_ends(google):
    person = Person(google, seconds=0.2)
    worked, line = person.end()
    assert worked is False and "time limit" in line
    assert not google.signin_file.exists()
    with pytest.raises(OSError):
        person.come_back(code=GOOGLE_CODE)


def test_br11_14_a_browser_that_says_nothing_does_not_block_the_answer(google):
    person = Person(google, lasting())
    with socket.create_connection(("127.0.0.1", urlsplit(person.asked["redirect_uri"]).port)):
        assert person.come_back(code=GOOGLE_CODE).status == 200
    assert person.end()[0] is True


def test_nfr4_the_program_names_a_missing_setting_and_shows_no_value(google, monkeypatch, capsys):
    monkeypatch.setenv("GMAIL_CLIENT_ID", CLIENT)
    monkeypatch.delenv("GMAIL_CLIENT_SECRET", raising=False)
    monkeypatch.setenv("FAIRSHARE_GOOGLE_SIGNIN_FILE", str(google.signin_file))
    assert main(["8000"]) == 1
    printed = capsys.readouterr().out
    assert "GMAIL_CLIENT_SECRET is missing" in printed and CLIENT not in printed


def test_br11_14_the_program_does_not_start_what_it_could_not_finish(google, monkeypatch, capsys):
    monkeypatch.setenv("GMAIL_CLIENT_ID", CLIENT)
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", SECRET)
    monkeypatch.setenv("FAIRSHARE_GOOGLE_SIGNIN_FILE", str(google.signin_file.parent / "missing" / "a.json"))
    assert main(["8000"]) == 1
    assert "cannot be written" in capsys.readouterr().out
    monkeypatch.setenv("FAIRSHARE_GOOGLE_SIGNIN_FILE", str(google.signin_file))
    with socket.create_server(("0.0.0.0", 0)) as taken:  # noqa: S104
        assert main([str(taken.getsockname()[1])]) == 1
    assert "port cannot be used" in capsys.readouterr().out
    assert main([]) == main(["x"]) == 2
