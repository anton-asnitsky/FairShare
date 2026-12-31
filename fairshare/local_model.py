"""LocalModel: Ollama on this PC. It turns texts into numbers for the search, and answers in the experiment.

Nothing leaves the PC, no key is needed, and nothing depends on it: without Ollama only the search
stops (BR14.6). A call takes no longer than the caller allows.
"""

import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TooSlow
from dataclasses import dataclass
from math import isfinite
from typing import Any

import httpx

AT_ONCE = 8
STAY_LOADED = -1  # Ollama keeps the model in memory, because loading it takes longer than a search may take

Vector = tuple[float, ...]


class LocalModelUnavailable(Exception):
    """No usable answer in the time. The message holds no text and no address."""


@dataclass(frozen=True)
class LocalAnswer:
    content: str  # as the model wrote it; the caller checks it
    model: str
    input_tokens: int
    output_tokens: int


class LocalModel:
    def __init__(self, url: str, model: str, transport: httpx.BaseTransport | None = None) -> None:
        self._url = url
        self._model = model
        # No proxy from the environment: these calls stay on this PC.
        self._http = httpx.Client(transport=transport, trust_env=False)
        self._threads = ThreadPoolExecutor(max_workers=AT_ONCE, thread_name_prefix="local model")

    def embed(self, texts: Sequence[str], seconds: float) -> list[Vector]:
        """One list of numbers for each text, in the same order."""
        body = {"model": self._model, "input": list(texts), "keep_alive": STAY_LOADED}
        found = self._call("/api/embed", body, seconds).get("embeddings")
        if not isinstance(found, list) or len(found) != len(texts) or not all(map(_is_vector, found)):
            raise LocalModelUnavailable("the numbers of the local model are not usable")
        if len({len(vector) for vector in found}) > 1:
            raise LocalModelUnavailable("the numbers of the local model do not fit together")
        return [tuple(map(float, vector)) for vector in found]

    def chat(self, instructions: str, message: str, schema: dict[str, Any], seconds: float) -> LocalAnswer:
        """An answer in the given form. Only the experiment asks for one."""
        body = {
            "model": self._model,
            "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": message}],
            "format": schema,
            "stream": False,
            "options": {"temperature": 0},
        }
        answer = self._call("/api/chat", body, seconds)
        written = answer.get("message")
        if not isinstance(written, dict) or not isinstance(written.get("content"), str):
            raise LocalModelUnavailable("the answer of the local model has no content")
        return LocalAnswer(
            content=written["content"],
            model=str(answer.get("model", self._model)),
            input_tokens=_count(answer.get("prompt_eval_count")),
            output_tokens=_count(answer.get("eval_count")),
        )

    def _call(self, path: str, body: dict[str, Any], seconds: float) -> dict[str, Any]:
        call = self._threads.submit(self._http.post, self._url + path, json=body, timeout=seconds)
        try:
            response = call.result(timeout=seconds)
        except TooSlow, httpx.TimeoutException:
            call.cancel()  # a call that still waits for a thread must not be sent for nothing
            raise LocalModelUnavailable("the local model was too slow") from None
        except httpx.TransportError:
            raise LocalModelUnavailable("the local model cannot be reached") from None
        if response.status_code != 200:
            raise LocalModelUnavailable(f"the local model failed with status {response.status_code}")
        try:
            answer = response.json()
        except json.JSONDecodeError, UnicodeDecodeError:
            answer = None
        if not isinstance(answer, dict):
            raise LocalModelUnavailable("the answer of the local model is not usable")
        return answer


def _is_vector(value: Any) -> bool:
    if not isinstance(value, list) or not all(type(number) in (int, float) and isfinite(number) for number in value):
        return False
    return any(value)  # without a direction nothing can be near to it


def _count(value: Any) -> int:
    return value if type(value) is int and value >= 0 else 0
