"""Logs that help without giving anything away (BR11.8).

One JSON line: time, step, case number and reason. Only this module writes logs, and it takes no
free text from a message: a problem is named by its type, or by the fixed text of our own errors.
"""

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path

from fairshare.record_store import StoreError

_logger = logging.getLogger("fairshare")


def start_logging() -> None:
    """Our lines on standard output; nothing from libraries, whose lines could hold addresses or values."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.handlers = [handler]
    _logger.setLevel(logging.INFO)
    _logger.propagate = False
    for name in ("httpx", "httpcore", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).setLevel(logging.CRITICAL)


def log_failure(step: str, reason: str | BaseException, case_id: int | None = None) -> None:
    text = _reason(reason) if isinstance(reason, BaseException) else reason
    _write(logging.WARNING, step, text, case_id)


def log_event(step: str, reason: str = "") -> None:
    _write(logging.INFO, step, reason, None)


def _write(level: int, step: str, reason: str, case_id: int | None) -> None:
    line = {"time": datetime.now(UTC).isoformat(timespec="seconds"), "step": step, "case": case_id, "reason": reason}
    _logger.log(level, "%s", json.dumps(line, ensure_ascii=False))


def _reason(error: BaseException) -> str:
    if isinstance(error, StoreError):
        return f"{type(error).__name__}: {error}"
    # The text of any other error could hold a value, so only its type and place are named.
    frames = traceback.extract_tb(error.__traceback__)
    place = f" at {Path(frames[-1].filename).name}:{frames[-1].lineno}" if frames else ""
    return f"{type(error).__name__}{place}"
