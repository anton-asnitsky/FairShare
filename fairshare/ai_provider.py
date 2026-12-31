"""The AI model in the cloud: a task goes in, a filled-in form comes out. It has no tools.

OpenAI or Gemini is a setting, and nothing here ever changes to the other one (BR13.19). A refusal
because of the credit, the key or the limit is passed on, so that the committee head hears of it
(BR13.20). The texts of errors are never logged: they can repeat a part of the key (BR15.10).
"""

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooSlow
from dataclasses import dataclass
from time import monotonic
from typing import Any, Protocol

import httpx

from fairshare.logs import log_failure
from fairshare.model import AiProblem
from fairshare.settings import AiProvider, AiSettings

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
OPENAI_URL = "https://api.openai.com/v1/responses"
MAX_OUTPUT_TOKENS = 4000  # OpenAI only; the most that one answer can cost (BR15.8)
AT_ONCE = 16  # more than ten residents, so that no call has to wait for another
NOT_USABLE = "the answer of the model is not usable"


@dataclass(frozen=True)
class Task:
    """What a model is asked. The instructions are ours; everything in the message is data."""

    step: str  # its name in the log
    instructions: str
    message: dict[str, Any]
    form: dict[str, Any]  # a JSON schema
    form_name: str
    first_try: float  # seconds
    both_tries: float
    effort: str | None = None  # how long OpenAI's model may think; Gemini does not get it


class ModelProblem(Exception):
    """The cause is there if the committee head can do something about it."""

    def __init__(self, text: str, cause: AiProblem | None = None) -> None:
        super().__init__(text)
        self.cause = cause


class TryAgain(ModelProblem):
    """Busy, slow or not usable. Its cause counts only if the last try ends with it."""


class GiveUp(ModelProblem):
    """Another try cannot help."""


class Provider(Protocol):
    url: str

    def open(self, transport: httpx.BaseTransport | None) -> httpx.Client: ...

    def body(self, task: Task) -> dict[str, Any]: ...

    def problem(self, response: httpx.Response) -> TryAgain | GiveUp:
        """What an answer with another status than 200 means."""

    def written(self, answer: Any) -> str:
        """The form as the model wrote it. Raises one of `UNREADABLE` if there is none."""


class Listener(Protocol):
    """Hears whether the model could be used (BR13.20)."""

    def refused(self, cause: AiProblem, model: str) -> None: ...

    def worked(self, model: str) -> None: ...


UNREADABLE = (ValueError, KeyError, IndexError, TypeError, AttributeError)


class Gemini:
    def __init__(self, key: str, model: str) -> None:
        self.url = GEMINI_URL.format(model=model)
        self._headers = {"x-goog-api-key": key}

    def open(self, transport: httpx.BaseTransport | None) -> httpx.Client:
        return httpx.Client(headers=self._headers, transport=transport)

    def body(self, task: Task) -> dict[str, Any]:
        return {
            "systemInstruction": {"parts": [{"text": task.instructions}]},
            "contents": [{"role": "user", "parts": [{"text": _as_text(task.message)}]}],
            "generationConfig": {"responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": task.form}}},
            "store": False,
        }

    def problem(self, response: httpx.Response) -> TryAgain | GiveUp:
        status = response.status_code
        if status == 429:
            return GiveUp("the limit of the model is used up", AiProblem.LIMIT)
        if status >= 500:
            return TryAgain(f"the model failed with status {status}")
        # Google answers a wrong key with 400, and other bad requests too.
        is_key = status in (401, 403) or (status == 400 and _names_a_wrong_key(json_object(response)))
        cause = AiProblem.KEY if is_key else None
        return GiveUp(f"the model refused the call with status {status}", cause)

    def written(self, answer: Any) -> str:
        parts = answer["candidates"][0]["content"]["parts"]
        return "".join(part["text"] for part in parts if not part.get("thought"))


class OpenAi:
    url = OPENAI_URL

    def __init__(self, key: str, model: str) -> None:
        self._model = model
        self._headers = {"Authorization": f"Bearer {key}"}

    def open(self, transport: httpx.BaseTransport | None) -> httpx.Client:
        return httpx.Client(headers=self._headers, transport=transport, trust_env=False)

    def body(self, task: Task) -> dict[str, Any]:
        """Everything that is sent, apart from the key."""
        form = {"type": "json_schema", "name": task.form_name, "strict": True, "schema": strict(task.form)}
        body: dict[str, Any] = {
            "model": self._model,
            "input": [
                {"role": "developer", "content": task.instructions},
                {"role": "user", "content": _as_text(task.message)},
            ],
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "store": False,
            "text": {"format": form},
        }
        return {**body, "reasoning": {"effort": task.effort}} if task.effort else body

    def problem(self, response: httpx.Response) -> TryAgain | GiveUp:
        status = response.status_code
        if status in (401, 403) and _error(json_object(response)).get("code") != "model_not_found":
            return GiveUp(f"the key was refused with status {status}", AiProblem.KEY)
        if status == 429 and _has_no_credit(json_object(response)):
            return GiveUp("the prepaid credit is used up", AiProblem.CREDIT)
        if status == 429:
            return TryAgain("the model is busy, or its limit is used up", AiProblem.LIMIT)
        if status >= 500:
            return TryAgain(f"the model failed with status {status}")
        return GiveUp(f"the model refused the call with status {status}")

    def written(self, answer: Any) -> str:
        if answer.get("status", "completed") != "completed":
            raise ValueError("cut off")
        return openai_text(answer)


class AiModel:
    """One model of one provider: two tries within the time limit of a task."""

    def __init__(
        self,
        provider: Provider,
        name: str,
        listener: Listener | None = None,
        transport: httpx.BaseTransport | None = None,
        seconds: Callable[[], float] = monotonic,
    ) -> None:
        self._provider = provider
        self._name = name
        self._listener = listener
        self._http = provider.open(transport)
        self._seconds = seconds
        # A thread can be left behind, so a slow answer never takes longer than the limit.
        self._threads = ThreadPoolExecutor(max_workers=AT_ONCE, thread_name_prefix="model")

    def ask[T](self, task: Task, accept: Callable[[dict[str, Any]], T]) -> T | None:
        """What `accept` makes of the answer, or None if the model is unavailable."""
        body = self._provider.body(task)
        end = self._seconds() + task.both_tries
        cause = None
        for limit in (task.first_try, task.both_tries):
            left = min(limit, end - self._seconds())
            if left <= 0:
                break
            try:
                accepted = accept(self._send(body, left))
            except ModelProblem as problem:
                log_failure(task.step, str(problem))
                cause = problem.cause
                if isinstance(problem, GiveUp):
                    break
            else:
                if self._listener:
                    self._listener.worked(self._name)
                return accepted
        if cause and self._listener:
            self._listener.refused(cause, self._name)
        return None

    def _send(self, body: dict[str, Any], seconds: float) -> dict[str, Any]:
        call = self._threads.submit(self._http.post, self._provider.url, json=body, timeout=seconds)
        try:
            response = call.result(timeout=seconds)
        except TooSlow, httpx.TimeoutException:
            call.cancel()  # a call that still waits for a thread must not be sent for nothing
            raise TryAgain("the model was too slow") from None
        except httpx.TransportError:
            raise TryAgain("the model cannot be reached") from None
        if response.status_code != 200:
            raise self._provider.problem(response)
        try:
            answer = json.loads(self._provider.written(response.json()))
        except UNREADABLE:
            raise TryAgain(NOT_USABLE) from None
        if not isinstance(answer, dict):
            raise TryAgain(NOT_USABLE)
        return answer


def open_model(
    ai: AiSettings,
    name: str,
    listener: Listener | None = None,
    transport: httpx.BaseTransport | None = None,
    seconds: Callable[[], float] = monotonic,
) -> AiModel:
    """A model of the provider in the settings (BR13.19)."""
    kind = {AiProvider.OPENAI: OpenAi, AiProvider.GEMINI: Gemini}[AiProvider(ai.provider)]
    return AiModel(kind(ai.key, name), name, listener, transport, seconds)


# --- The form of OpenAI, also used by the experiment -----------------------------------------------


def strict(form: Any) -> Any:
    """The strict mode wants every property to be required, and no others allowed, on every object."""
    if isinstance(form, list):
        return [strict(part) for part in form]
    if not isinstance(form, dict):
        return form
    made = {name: strict(part) for name, part in form.items()}
    if form.get("type") == "object":
        made |= {"required": list(form.get("properties", {})), "additionalProperties": False}
    return made


def json_object(response: httpx.Response) -> dict[str, Any]:
    """The whole answer, or nothing if it is no JSON object."""
    try:
        answer = response.json()
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


def openai_text(answer: dict[str, Any]) -> str:
    """The text of the message. A refusal, or an answer that was cut off, gives text that cannot be read."""
    output = answer.get("output")
    messages = [item for item in output if isinstance(item, dict)] if isinstance(output, list) else []
    parts = [part for item in messages if item.get("type") == "message" for part in item.get("content") or []]
    found = [part.get("text") for part in parts if isinstance(part, dict) and part.get("type") == "output_text"]
    return "".join(text for text in found if isinstance(text, str))


def _error(answer: dict[str, Any]) -> dict[str, Any]:
    error = answer.get("error")
    return error if isinstance(error, dict) else {}


def _has_no_credit(answer: dict[str, Any]) -> bool:
    return "insufficient_quota" in (_error(answer).get("type"), _error(answer).get("code"))


def _names_a_wrong_key(answer: dict[str, Any]) -> bool:
    details = _error(answer).get("details")
    parts = details if isinstance(details, list) else []
    return any(isinstance(part, dict) and part.get("reason") == "API_KEY_INVALID" for part in parts)


def _as_text(message: dict[str, Any]) -> str:
    return json.dumps(message, ensure_ascii=False)
