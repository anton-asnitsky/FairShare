"""Mailer: sends a sign-in code with Gmail (BR11.13, BR11.14).

It never raises and never logs an address, a code or a token. The log says only what kind of failure it was.
"""

import base64
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooSlow
from email.message import EmailMessage
from email.policy import SMTP
from time import monotonic, sleep
from typing import Any, Protocol

import httpx

from fairshare.google_signin import (
    SCRIPT,
    TOKEN_URL,
    GoogleProblem,
    SavedSignin,
    ShortFailure,
    is_only_send,
    json_object,
    load_signin,
    read_token_answer,
)
from fairshare.logs import log_failure
from fairshare.settings import GoogleSettings

SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
TIME_LIMIT = 20.0  # seconds, for everything together
WORK_LIMIT = 19.0  # a little earlier, so that normally the work itself says what was slow
FIRST_TRY = 10.0  # leaves time for the second one
PAUSE = 1.0  # Google asks for at least a second before another try
AT_ONCE = 16  # more than ten residents, so that no email has to wait for another
STEP = "send code"

# Exactly one plain address: no list, no name, no line break.
ADDRESS = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+")
ENDED = f"the sign-in at Google has ended; run {SCRIPT} again"
WRONG_PERMISSION = f"the sign-in is not one for sending email only; run {SCRIPT} again"
BUSY = {"rateLimitExceeded", "userRateLimitExceeded", "RATE_LIMIT_EXCEEDED"}
SWITCHED_OFF = {"accessNotConfigured", "SERVICE_DISABLED"}
NOT_ALLOWED = {"insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}

TEXT = """This is your code to sign in to FairShare in Telegram:

{code}

Send it to the FairShare bot within 10 minutes of asking for it. It works once.
Never give this code to anyone. FairShare and the committee never ask for it.

If you did not ask for it, ignore this email.
"""


class Mailer(Protocol):
    def send_code(self, address: str, code: str) -> bool:
        """True if Gmail accepted the message. Never raises; takes at most 20 seconds."""


class NoMailer:
    def __init__(self, reason: str = "the emails are not set up") -> None:
        self._reason = reason

    def send_code(self, address: str, code: str) -> bool:
        log_failure(STEP, self._reason)
        return False


def open_mailer(google: GoogleSettings, transport: httpx.BaseTransport | None = None) -> Mailer:
    """A sign-in that is saved later is used from the next email on, without a restart."""
    if not google.complete:
        return NoMailer("the emails are not set up: a Gmail setting is missing")
    return GmailMailer(google, transport)


class GmailMailer:
    def __init__(
        self,
        google: GoogleSettings,
        transport: httpx.BaseTransport | None = None,
        seconds: Callable[[], float] = monotonic,
        wait: Callable[[float], None] = sleep,
    ) -> None:
        self._google = google
        self._http = httpx.Client(transport=transport)
        self._seconds = seconds
        self._wait = wait
        self._not_signed_in = NoMailer(f"nobody has signed in at Google yet; run {SCRIPT}")
        self._access: tuple[str, str, float] | None = None  # the sign-in it came from, the token, its end
        # A thread can be left behind, so a slow answer never takes longer than the limit.
        self._threads = ThreadPoolExecutor(max_workers=AT_ONCE, thread_name_prefix="mail")

    def send_code(self, address: str, code: str) -> bool:
        try:
            work = self._threads.submit(self._deliver, address, code, self._seconds())
            try:
                return work.result(timeout=TIME_LIMIT)
            except TooSlow:
                work.cancel()
                log_failure(STEP, "Google was too slow")
        except Exception as error:  # noqa: BLE001  a failed email never changes the chat (BR11.14)
            log_failure(STEP, error)
        return False

    def _deliver(self, address: str, code: str, start: float) -> bool:
        if not ADDRESS.fullmatch(address):
            log_failure(STEP, "this address cannot be used for an email")
            return False
        body = {"raw": base64.urlsafe_b64encode(make_email(address, code).as_bytes()).decode()}
        for limit in (FIRST_TRY, WORK_LIMIT):
            try:
                saved = load_signin(self._google.signin_file)
                if saved is None:
                    return self._not_signed_in.send_code(address, code)
                self._send(saved, body, start + limit)
                return True
            except ShortFailure as problem:
                log_failure(STEP, str(problem))
                if limit == FIRST_TRY:
                    self._wait(PAUSE)
            except GoogleProblem as problem:
                log_failure(STEP, str(problem))
                break
        return False

    def _send(self, saved: SavedSignin, body: dict[str, str], end: float) -> None:
        response = self._post(SEND_URL, end, json=body, headers=self._permission(saved, end))
        if response.status_code == 401:  # the token ended early, or the sign-in did
            self._access = None
            response = self._post(SEND_URL, end, json=body, headers=self._permission(saved, end))
        check_gmail_answer(response)

    def _permission(self, saved: SavedSignin, end: float) -> dict[str, str]:
        """The access token stays in memory. A new sign-in is noticed, because its refresh token differs."""
        access = self._access
        if access is None or access[0] != saved.refresh_token or access[2] <= self._seconds():
            access = self._access = self._renew(saved, end)
        return {"Authorization": f"Bearer {access[1]}"}

    def _renew(self, saved: SavedSignin, end: float) -> tuple[str, str, float]:
        form = {
            "grant_type": "refresh_token",
            "refresh_token": saved.refresh_token,
            "client_id": self._google.client_id,
            "client_secret": self._google.client_secret,
        }
        answer = read_token_answer(self._post(TOKEN_URL, end, data=form), ENDED)
        if not is_only_send(answer.get("scope", saved.scope)):
            raise GoogleProblem(WRONG_PERMISSION)
        lasts = answer.get("expires_in")
        lasts = lasts if isinstance(lasts, int) else 0  # unknown: used for this email only
        return saved.refresh_token, answer["access_token"], self._seconds() + lasts - 60

    def _post(self, url: str, end: float, **content: Any) -> httpx.Response:
        left = end - self._seconds()
        if left <= 0:
            raise ShortFailure("Google was too slow")
        try:
            return self._http.post(url, timeout=left, **content)
        except httpx.TimeoutException:
            raise ShortFailure("Google was too slow") from None
        except httpx.HTTPError:
            raise ShortFailure("Google cannot be reached") from None


def make_email(address: str, code: str) -> EmailMessage:
    """Without a sender: Gmail fills in the account that signed in."""
    message = EmailMessage(policy=SMTP)
    message["To"] = address
    message["Subject"] = "Your FairShare sign-in code"
    message.set_content(TEXT.format(code=code))
    return message


def check_gmail_answer(response: httpx.Response) -> None:
    status = response.status_code
    if status == 200:
        return
    if status == 401:
        raise GoogleProblem(ENDED)
    reasons = _reasons(response)
    if status == 429 or status >= 500 or (status == 403 and reasons & BUSY):
        raise ShortFailure(f"Gmail is busy or failed, with status {status}")
    if status == 403 and reasons & SWITCHED_OFF:
        raise GoogleProblem("setup fault: the Gmail API is not switched on in the Google project")
    if status == 403 and reasons & NOT_ALLOWED:
        raise GoogleProblem(WRONG_PERMISSION)
    raise GoogleProblem(f"Gmail refused the message with status {status}")


def _reasons(response: httpx.Response) -> set[str]:
    """Google names a reason in an older and in a newer place."""
    error = json_object(response).get("error")
    if not isinstance(error, dict):
        return set()
    lists = [error.get(name) for name in ("errors", "details")]
    entries = [entry for found in lists if isinstance(found, list) for entry in found if isinstance(entry, dict)]
    return {entry["reason"] for entry in entries if isinstance(entry.get("reason"), str)}
