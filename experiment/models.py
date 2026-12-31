"""The two models of the experiment. Both get the same task, and give back what they wrote (BR15.5).

OpenAI: POST /v1/responses with a strict JSON schema, tried with a tiny request on 30 December 2026.
An empty account answers with 429 and `insufficient_quota`; that is a refusal, not an outage.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from fairshare.ai_provider import OpenAi, json_object, openai_text
from fairshare.local_model import LocalModel, LocalModelUnavailable
from fairshare.suggester import INSTRUCTIONS, question

OPENAI_TIME = 90.0  # seconds
LOCAL_TIME = 240.0  # the first call also loads the model
ERROR_NAME = re.compile(r"[a-z_]{1,60}")


class Outage(Exception):
    """No answer came. Another try can help (BR15.7)."""


class Refused(Exception):
    """The key, the account or the request was refused. Another try cannot help, and nothing was used."""


@dataclass(frozen=True)
class ModelAnswer:
    content: str  # as the model wrote it; empty if it wrote nothing usable
    model: str  # the exact name
    input_tokens: int
    output_tokens: int


class Model(Protocol):
    def ask(self, message: Mapping[str, Any], form: Mapping[str, Any]) -> ModelAnswer: ...


class LocalAnswers:
    def __init__(self, local: LocalModel) -> None:
        self._local = local

    def ask(self, message: Mapping[str, Any], form: Mapping[str, Any]) -> ModelAnswer:
        try:
            text = json.dumps(message, ensure_ascii=False)
            answer = self._local.chat(INSTRUCTIONS, text, dict(form), LOCAL_TIME)
        except LocalModelUnavailable as problem:
            raise Outage(str(problem)) from None
        return ModelAnswer(answer.content, answer.model, answer.input_tokens, answer.output_tokens)


class OpenAiModel:
    """Sends what the bot sends for a payer suggestion. Only time, outages and tokens are treated differently."""

    def __init__(self, key: str, model: str, transport: httpx.BaseTransport | None = None) -> None:
        self._model = model
        self._openai = OpenAi(key, model)
        self._http = self._openai.open(transport)

    def body(self, message: Mapping[str, Any], form: Mapping[str, Any]) -> dict[str, Any]:
        """Everything that is sent, apart from the key."""
        return self._openai.body(question(message, form))

    def ask(self, message: Mapping[str, Any], form: Mapping[str, Any]) -> ModelAnswer:
        try:
            response = self._http.post(self._openai.url, json=self.body(message, form), timeout=OPENAI_TIME)
        except httpx.TransportError as error:
            raise Outage(f"OpenAI cannot be reached ({type(error).__name__})") from None
        answer = json_object(response)
        if response.status_code != 200:
            name = _error_name(answer)
            text = f"OpenAI answered with status {response.status_code}{f', {name}' if name else ''}"
            is_busy = response.status_code == 429 and name != "insufficient_quota"
            raise (Outage if is_busy or response.status_code >= 500 else Refused)(text)
        usage = answer.get("usage")
        if not isinstance(usage, dict) or not all(_is_count(usage.get(n)) for n in ("input_tokens", "output_tokens")):
            raise Outage("the answer of OpenAI does not say what it used")
        return ModelAnswer(
            openai_text(answer), str(answer.get("model", self._model)), usage["input_tokens"], usage["output_tokens"]
        )


def _error_name(answer: dict[str, Any]) -> str:
    """Only the short name of the error. Its text can repeat a part of the key (BR15.10)."""
    error = answer.get("error")
    name = error.get("type") if isinstance(error, dict) else None
    return name if isinstance(name, str) and ERROR_NAME.fullmatch(name) else ""


def _is_count(value: Any) -> bool:
    return type(value) is int and value >= 0
