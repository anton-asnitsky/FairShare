"""AiAlert: tells the committee head why the AI model cannot be used (BR13.20).

An alert lasts until the same model has worked again. Meanwhile the same words are sent at most once
in 24 hours. All of this is read from the saved messages, so it stays right after a restart: an alert
that is over has lost its words. One that was not delivered yet keeps them, and still arrives.
"""

from collections.abc import Callable
from datetime import timedelta

from fairshare import texts
from fairshare.clock import Clock
from fairshare.logs import log_failure
from fairshare.model import AiProblem, MessageKind, OutgoingMessage
from fairshare.outbox import About, Outbox
from fairshare.record_store import RecordStore

AGAIN_AFTER = timedelta(hours=24)
KIND = MessageKind.AI_PROBLEM


class AiAlert:
    """Hears from the models. A problem of its own never stops the reading of a text."""

    def __init__(self, store: RecordStore, clock: Clock, head_chat: str | None, provider: str) -> None:
        self._store = store
        self._clock = clock
        self._head_chat = head_chat
        self._provider = provider
        self._outbox = Outbox(store, clock, head_chat)
        self._fine: set[str] = set()  # models without a lasting alert, so that a success costs nothing

    def refused(self, cause: AiProblem, model: str) -> None:
        self._safely(lambda: self._tell(cause, model))

    def worked(self, model: str) -> None:
        if model not in self._fine:
            self._safely(lambda: self._end(model))

    def _tell(self, cause: AiProblem, model: str) -> None:
        self._fine.discard(model)
        now, text = self._clock.now(), texts.ai_problem(cause, self._provider)
        if any(alert.text == text and now < alert.createdAt + AGAIN_AFTER for alert in self._lasting()):
            return
        self._outbox.to_committee_head(KIND, About(f"{model}:{cause}:{now.isoformat()}"), self._head_chat, text)

    def _end(self, model: str) -> None:
        for alert in self._lasting(model):
            self._outbox.empty(KIND, alert.messageId.removeprefix(f"{KIND}:"))
        if not self._lasting(model):
            self._fine.add(model)

    def _lasting(self, model: str | None = None) -> list[OutgoingMessage]:
        start = f"{KIND}:{model}:" if model else f"{KIND}:"
        alerts = self._store.find(OutgoingMessage, kind=KIND)
        return [alert for alert in alerts if alert.text and alert.messageId.startswith(start)]

    def _safely(self, work: Callable[[], None]) -> None:
        try:
            with self._store.one_change():
                work()
        except Exception as error:  # noqa: BLE001  the text of the resident goes on all the same
            log_failure("tell about the model", error)
