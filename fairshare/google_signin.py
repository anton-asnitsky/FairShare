"""The sign-in at Google that lets FairShare send emails, and nothing else (BR11.14).

The committee head runs it once, with scripts/google-signin.ps1. They sign in on Google's own page;
FairShare never sees a password. Google sends the browser back to this program on the same PC.
Nothing secret is printed, also not when something fails.

    python -m fairshare.google_signin PORT
"""

import base64
import hashlib
import json
import os
import secrets
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from fairshare.settings import GoogleSettings, SettingMissing, load_google_settings

SIGNIN_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105  an address, not a token
ONLY_SEND = "https://www.googleapis.com/auth/gmail.send"
SCRIPT = "scripts/google-signin.ps1"
WAIT_FOR_PERSON = 300.0  # seconds
WAIT_FOR_GOOGLE = 15.0


class GoogleProblem(Exception):
    """Google said no. The text is always one of ours, never one of Google's (BR11.13)."""


class ShortFailure(GoogleProblem):
    """Another try may work."""


# --- What Google answers ---------------------------------------------------------------------------


def is_only_send(scope: Any) -> bool:
    return isinstance(scope, str) and scope.split() == [ONLY_SEND]


def json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        content = response.json()
    except ValueError:
        return {}
    return content if isinstance(content, dict) else {}


def read_token_answer(response: httpx.Response, when_refused: str) -> dict[str, Any]:
    """The answer with an access token. `when_refused` says what an unaccepted code or sign-in means."""
    status, answer = response.status_code, json_object(response)
    if status == 429 or status >= 500:
        raise ShortFailure(f"Google's sign-in service failed with status {status}")
    if status == 200:
        if not _is_text(answer.get("access_token")):
            raise ShortFailure("the answer of Google's sign-in service is not usable")
        return answer
    match answer.get("error"):
        case "invalid_grant" | "unauthorized_client":  # the second: a sign-in made with another client ID
            raise GoogleProblem(when_refused)
        case "invalid_client":
            raise GoogleProblem("setup fault: Google does not accept GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET")
        case "deleted_client":
            raise GoogleProblem("setup fault: the client of GMAIL_CLIENT_ID was deleted at Google")
    raise GoogleProblem(f"Google's sign-in service refused the call with status {status}")


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


# --- The saved sign-in -----------------------------------------------------------------------------


@dataclass(frozen=True)
class SavedSignin:
    refresh_token: str = field(repr=False)
    scope: str


def load_signin(path: Path) -> SavedSignin | None:
    """None if nobody has signed in yet."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        token, scope = content["refreshToken"], content["scope"]
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        raise GoogleProblem(f"the saved sign-in cannot be read; run {SCRIPT} again") from None
    if not _is_text(token) or not is_only_send(scope):
        raise GoogleProblem(f"the saved sign-in is not one for sending email only; run {SCRIPT} again")
    return SavedSignin(token, scope)


def save_signin(path: Path, refresh_token: str, now: datetime) -> None:
    """All or nothing: a running service never reads half a file, and a failure keeps the earlier sign-in."""
    content = {"refreshToken": refresh_token, "scope": ONLY_SEND, "signedInAt": now.isoformat(timespec="seconds")}
    # mkstemp makes a file that only its owner can read and write.
    handle, unfinished = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".unfinished")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(content, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(unfinished, path)
    except BaseException:
        Path(unfinished).unlink(missing_ok=True)
        raise


# --- One sign-in -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    worked: bool
    text: str


class SignIn:
    """One try. The first answer that belongs to it counts; every later one is turned away."""

    def __init__(self, google: GoogleSettings, redirect_uri: str, http: httpx.Client) -> None:
        self._google = google
        self._redirect_uri = redirect_uri
        self._http = http
        self._state = secrets.token_urlsafe(32)
        self._verifier = secrets.token_urlsafe(64)
        self._lock = Lock()
        self._used = False
        self._outcome: Outcome | None = None
        self._finished = Event()

    @property
    def address(self) -> str:
        """Where the person signs in."""
        digest = hashlib.sha256(self._verifier.encode()).digest()
        wanted = {
            "client_id": self._google.client_id,
            "redirect_uri": self._redirect_uri,
            "response_type": "code",
            "scope": ONLY_SEND,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
            "state": self._state,
            "access_type": "offline",  # a sign-in that lasts
            "prompt": "consent",  # without it, a second run would get no lasting sign-in
        }
        return f"{SIGNIN_URL}?{urlencode(wanted)}"

    def answer(self, query: str) -> tuple[int, str]:
        """Status and text of the page for a browser that came back."""
        values = parse_qs(query)
        # A wrong state does not end the sign-in: any page could otherwise stop it.
        if not secrets.compare_digest(_single(values, "state").encode(), self._state.encode()):
            return 400, "This page does not belong to the sign-in that is running. Nothing was changed."
        if not self._use():
            return 409, "This sign-in was already used. The PowerShell window shows how it ended."
        self._outcome = self._complete(values)
        if self._outcome.worked:
            return 200, "It worked. You can close this page."
        return 400, "It did not work. The PowerShell window shows why."

    def page_was_shown(self) -> None:
        """Only now may the program end; earlier, the browser would show an error instead of the page."""
        if self._outcome:
            self._finished.set()

    def wait(self, seconds: float) -> Outcome:
        if not self._finished.wait(seconds):
            if self._use():
                return Outcome(False, "Nobody signed in within the time limit. Run the script again.")
            self._finished.wait(4 * WAIT_FOR_GOOGLE)  # the answer came at the last moment
        return self._outcome or Outcome(False, "Google did not answer in time. Run the script again.")

    def _use(self) -> bool:
        with self._lock:
            first, self._used = not self._used, True
            return first

    def _complete(self, values: Mapping[str, list[str]]) -> Outcome:
        code = _single(values, "code")
        if "error" in values or not code:
            return Outcome(False, "Google did not give the permission. It was refused or cancelled on Google's page.")
        try:
            answer = self._exchange(code)
            save_signin(self._google.signin_file, answer["refresh_token"], datetime.now(UTC))
        except GoogleProblem as problem:
            return Outcome(False, f"Nothing was saved: {problem}.")
        except OSError:
            return Outcome(False, "The sign-in could not be saved in the private folder of FairShare.")
        except Exception as error:  # noqa: BLE001  the person must get an answer; the text could hold a secret
            return Outcome(False, f"Nothing was saved: unexpected fault {type(error).__name__}.")
        if "refresh_token_expires_in" in answer:
            return Outcome(True, "It worked, but Google set an end date for this sign-in. Is the project published?")
        return Outcome(True, "It worked. The sign-in is saved, and a running FairShare uses it from the next email on.")

    def _exchange(self, code: str) -> dict[str, Any]:
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": self._verifier,
            "client_id": self._google.client_id,
            "client_secret": self._google.client_secret,
            "redirect_uri": self._redirect_uri,
        }
        try:
            response = self._http.post(TOKEN_URL, data=form, timeout=WAIT_FOR_GOOGLE)
        except httpx.HTTPError:
            raise ShortFailure("Google's sign-in service cannot be reached") from None
        answer = read_token_answer(response, "Google did not accept this sign-in; run the script again")
        if not is_only_send(answer.get("scope")):
            raise GoogleProblem("Google granted other permissions than only sending email")
        if not _is_text(answer.get("refresh_token")):
            raise GoogleProblem("Google gave no lasting sign-in")
        return answer


def _single(values: Mapping[str, list[str]], name: str) -> str:
    found = values.get(name, [])
    return found[0] if len(found) == 1 else ""


# --- The page and the program ----------------------------------------------------------------------

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>FairShare</title></head>
<body><h1>FairShare: sign-in at Google</h1><p>{text}</p></body></html>
"""


class SigninServer(ThreadingHTTPServer):
    """Threads, because browsers also open connections on which they never ask for anything."""

    daemon_threads = True
    signin: SignIn

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Usually a browser that hung up. The standard text is left out: it could show the code."""
        print("A call from the browser broke off.", flush=True)


class _Page(BaseHTTPRequestHandler):
    server: SigninServer
    timeout = 10

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path != "/" or not url.query:  # for example the small icon that browsers ask for
            self._show(404, "There is nothing here.")
            return
        status, text = self.server.signin.answer(url.query)
        try:
            self._show(status, text)
        finally:
            self.server.signin.page_was_shown()

    def _show(self, status: int, text: str) -> None:
        page = PAGE.format(text=text).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, format: str, *args: Any) -> None:
        """Nothing: the standard line shows the address with the code."""


def run(
    google: GoogleSettings,
    port: int,
    transport: httpx.BaseTransport | None = None,
    seconds: float = WAIT_FOR_PERSON,
    say: Callable[[str], None] = lambda line: print(line, flush=True),
) -> bool:
    # All interfaces of the container; the script opens the port only to this PC, and only for this run.
    server = SigninServer(("0.0.0.0", port), _Page)  # noqa: S104
    with server, httpx.Client(transport=transport) as http:
        server.signin = SignIn(google, f"http://127.0.0.1:{server.server_port}", http)
        with _serving(server):
            say("Open this address in the browser of this PC and sign in with the account that sends the emails:")
            say(server.signin.address)
            say(f"Waiting for at most {seconds / 60:.0f} minutes.")
            outcome = server.signin.wait(seconds)
    say(outcome.text)
    return outcome.worked


@contextmanager
def _serving(server: SigninServer) -> Iterator[None]:
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    try:
        yield
    finally:
        server.shutdown()


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not (arguments[0].isascii() and arguments[0].isdigit()):
        print("Usage: python -m fairshare.google_signin PORT")
        return 2
    try:
        google = load_google_settings(os.environ)
        # Checked before the person signs in for nothing.
        if not os.access(google.signin_file.parent, os.W_OK):
            print("The sign-in was not started: the private folder of FairShare cannot be written.")
            return 1
        return 0 if run(google, int(arguments[0])) else 1
    except SettingMissing as problem:
        print(f"The sign-in was not started: {problem} It belongs in the .env file of this copy.")
    except (OSError, OverflowError):
        print("The sign-in was not started: its port cannot be used. Run the script again.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
