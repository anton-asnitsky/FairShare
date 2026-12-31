"""The calls E1 to E8 from the flows, and the start of the service (functional-spec.md).

python -m fairshare.api
"""

import hmac
import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Literal, Self

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from starlette.types import ASGIApp, Receive, Scope, Send

from fairshare.ai_alert import AiAlert
from fairshare.ai_assistant import AiAssistant
from fairshare.ai_provider import open_model
from fairshare.building_records import BuildingRecords
from fairshare.clock import SystemClock
from fairshare.conversation_router import Message, Result
from fairshare.document_search import DocumentSearch
from fairshare.local_model import LocalModel
from fairshare.logs import log_event, log_failure, start_logging
from fairshare.mailer import open_mailer
from fairshare.model import ButtonAction
from fairshare.outbox import Outcome
from fairshare.record_store import RecordStore, StoreError, StoreUnavailable, open_record_store
from fairshare.service import Service, build_service
from fairshare.settings import SettingMissing, StoreSettings, load_settings
from fairshare.suggester import AiSuggester

SECRET_HEADER = b"x-fairshare-secret"
PORT = 8000  # inside the container
START_PATIENCE = 60  # seconds; NocoDB may start later

# --- Fields, fixed for both sides ----------------------------------------------------------------


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubmitBody(Body):
    messageKey: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    kind: Literal["text", "button"]
    account: str = Field(pattern=r"^[0-9]{1,20}$")
    receivedAt: AwareDatetime
    text: str | None = Field(default=None, max_length=10_000)
    button: str | None = Field(default=None, max_length=64)
    alertText: str | None = Field(default=None, max_length=4096)  # as Telegram returned it; it can be empty

    @model_validator(mode="after")
    def one_content(self) -> Self:
        if (self.text is not None, self.button is not None) != (self.kind == "text", self.kind == "button"):
            raise ValueError("send the field that the kind names, and only that one")
        if self.alertText is not None and not (self.button or "").startswith(f"{ButtonAction.OPEN}:"):
            raise ValueError("an alert text comes only with the button of an alert")
        return self


class EmergencyBody(Body):
    messageKey: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    account: str = Field(pattern=r"^[0-9]{1,20}$")
    receivedAt: AwareDatetime
    text: str = Field(min_length=1, max_length=10_000)
    alertedAt: AwareDatetime | None = None  # missing when the alert failed too


class ContinueBody(Body):
    messageKey: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")


class SenderBody(Body):
    account: str = Field(pattern=r"^[0-9]{1,20}$")


class DeliveryBody(Body):
    id: str = Field(min_length=1, max_length=250)
    outcome: Outcome


BODIES = (SubmitBody, EmergencyBody, DeliveryBody)  # they have all field names, which are safe to show


# --- The secret ----------------------------------------------------------------------------------


class SecretCheck:
    """Refuses a call before anything of it is read (BR11.1)."""

    def __init__(self, app: ASGIApp, secret: str) -> None:
        self._app = app
        self._secret = secret.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._is_right(scope):
            log_failure("call", "wrong or missing secret")
            await JSONResponse({"error": "refused"}, status_code=401)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _is_right(self, scope: Scope) -> bool:
        given = [value for name, value in scope["headers"] if name.lower() == SECRET_HEADER]
        return bool(self._secret) and len(given) == 1 and hmac.compare_digest(given[0], self._secret)


# --- The calls -----------------------------------------------------------------------------------


def create_app(service: Service, secret: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(SecretCheck, secret=secret)

    @app.exception_handler(RequestValidationError)
    def wrong_fields(_: Request, error: RequestValidationError) -> JSONResponse:
        names = sorted({str(part) for problem in error.errors() for part in problem["loc"][1:2]})
        known = [name for name in names if any(name in body.model_fields for body in BODIES)]
        log_failure("call", f"wrong fields: {', '.join(known) or 'the whole body'}")
        return JSONResponse({"error": "wrong fields", "fields": known}, status_code=422)

    @app.exception_handler(Exception)
    def failed(_: Request, error: Exception) -> JSONResponse:
        log_failure("call", error)
        return JSONResponse({"error": "failed"}, status_code=500)

    @app.exception_handler(StoreError)
    def store_failed(_: Request, error: StoreError) -> JSONResponse:
        log_failure("call", error)
        return JSONResponse({"error": "stored data cannot be reached"}, status_code=503)

    @app.post("/submit")
    def submit(body: SubmitBody) -> dict[str, str]:  # E1
        message = Message(
            body.messageKey,
            body.account,
            body.receivedAt,
            text=body.text,
            button=body.button,
            alert_text=body.alertText or "",
        )
        try:
            return {"result": service.router.submit(message)}
        except Exception as error:  # noqa: BLE001  whatever went wrong, the flow has to know (BR11.6)
            log_failure("submit", error)
            return {"result": Result.NOT_SAVED}

    @app.post("/continue")
    def carry_on(body: ContinueBody) -> dict[str, str]:  # E2
        try:
            return {"result": "done" if service.router.carry_on(body.messageKey) else "later"}
        except StoreError as error:  # the text is saved; the timer continues
            log_failure("continue", error)
            return {"result": "later"}

    @app.post("/sender")
    def sender(body: SenderBody) -> dict[str, bool | int | None]:  # E3
        signed_in, apartment = service.router.sender(body.account)
        return {"signedIn": signed_in, "apartment": apartment}

    @app.post("/timer")
    def timer() -> dict[str, int]:  # E4
        finished, left = service.open_work.timer()
        return {"finished": finished, "left": left}

    @app.post("/collect")
    def collect() -> dict[str, list[dict[str, object]]]:  # E5
        return {
            "messages": [
                {
                    "id": message.messageId,
                    "chat": message.recipientChat,
                    "text": message.text,
                    "buttons": [[{"label": label, "value": value} for label, value in row] for row in message.buttons],
                }
                for message in service.outbox.collect()
            ]
        }

    @app.post("/delivery")
    def delivery(body: DeliveryBody) -> dict[str, str]:  # E6
        service.outbox.report_delivery(body.id, body.outcome)
        service.outbox.report_failures(service.identity.committee_head_chat)
        service.open_work.after_delivery()
        return {"result": "done"}

    @app.post("/emergency")
    def emergency(body: EmergencyBody) -> dict[str, str]:  # E8
        message = Message(body.messageKey, body.account, body.receivedAt, text=body.text)
        try:
            service.router.save_emergency(message, body.alertedAt)
        except Exception as error:  # noqa: BLE001  the flow tries again, and then tells the committee head (BR5.6)
            log_failure("save emergency", error)
            return {"result": Result.NOT_SAVED}
        return {"result": Result.DONE}

    @app.get("/health")
    def health() -> dict[str, str]:  # E7
        return {
            "service": "ok",
            "tables": _state(service.store.tables.check),
            "privateStore": _state(service.store.private.check),
        }

    return app


def _state(check: Callable[[], None]) -> str:
    try:
        check()
    except StoreError as error:
        log_failure("health", error)
        return "failed"
    return "ok"


# --- Start ---------------------------------------------------------------------------------------


@contextmanager
def patiently_opened(settings: StoreSettings, patience: float = START_PATIENCE) -> Iterator[RecordStore]:
    """Opens both stores. Waits a while for NocoDB, but not for a second copy or wrong tables."""
    end = time.monotonic() + patience
    while True:
        opened = open_record_store(settings)
        try:
            store = opened.__enter__()
            break
        except StoreUnavailable:
            if time.monotonic() > end:
                raise
            time.sleep(2)
    try:
        yield store
    finally:
        opened.__exit__(None, None, None)


def main() -> int:
    start_logging()
    try:
        settings = load_settings(os.environ)
        if not settings.committee_head:
            log_failure("start", "COMMITTEE_HEAD_TELEGRAM_ID is empty: nobody can act on a case")
        with patiently_opened(settings.stores) as store:
            clock, ai = SystemClock(), settings.ai
            alert = AiAlert(store, clock, settings.committee_head or None, ai.provider)
            assistant = AiAssistant(open_model(ai, ai.model, alert))
            numbers = LocalModel(settings.search.ollama_url, settings.search.model)
            search = DocumentSearch(BuildingRecords(store), numbers)
            service = build_service(
                store,
                clock,
                settings.committee_head,
                assistant,
                first_case_number=settings.first_case_number,
                suggester=AiSuggester(open_model(ai, ai.larger_model, alert), search),
                fingerprint_key=settings.fingerprint_key,
                mailer=open_mailer(settings.google),
                search=search,
                picker=assistant,
                writer=assistant,
            )
            service.open_work.at_start()
            search.refresh_in_background()  # calls are accepted before the index is ready (BR14.3)
            log_event("start", "ready")
            app = create_app(service, settings.secret)
            # Every address inside the container; compose.yaml opens it on this PC only.
            uvicorn.run(app, host="0.0.0.0", port=PORT, log_config=None, access_log=False)  # noqa: S104
    except (SettingMissing, StoreError) as error:
        log_failure("start", f"stopped: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
