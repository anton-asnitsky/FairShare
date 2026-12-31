"""DocumentSearch: finds the clauses that are nearest to a question (BR14.1 to BR14.6).

The index is in memory only and holds nothing but clauses. After a start, and when a clause has
changed, all of it is made again and put in place of the old one in one step. A hit is shown only if
its clause still belongs to the latest version of its document with the same words, so an old index
can miss something, but never show something old.
"""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from threading import Lock
from typing import Protocol

from fairshare import texts
from fairshare.building_records import BuildingRecords, Citation
from fairshare.identity import in_a_thread
from fairshare.local_model import LocalModelUnavailable, Vector
from fairshare.logs import log_event, log_failure

NEAREST = 8
SEARCH_TIME = 3.0  # seconds (BR13.17)
BUILD_TIME = 10.0  # for the whole index; the first call may also load the model
STEP = "search documents"


class TextNumbers(Protocol):
    """The part of LocalModel that the search needs."""

    def embed(self, texts: list[str], seconds: float) -> list[Vector]: ...


@dataclass(frozen=True)
class IndexEntry:
    clauseId: str
    vector: Vector  # of length 1, so that nearness is one sum of products
    textFingerprint: str


class DocumentSearch:
    def __init__(
        self,
        building: BuildingRecords,
        numbers: TextNumbers,
        in_background: Callable[[Callable[[], object]], None] = in_a_thread,
    ) -> None:
        self._building = building
        self._numbers = numbers
        self._in_background = in_background
        self._index: Mapping[str, IndexEntry] | None = None  # None: not built yet
        self._building_it = Lock()

    # --- Building (BR14.3) -----------------------------------------------------------------------

    def refresh_in_background(self) -> None:
        """Other calls are answered meanwhile."""
        self._in_background(self.refresh)

    def refresh(self) -> bool:
        """Makes the index again if the clauses have changed. True if it is up to date afterwards. Never raises."""
        if not self._building_it.acquire(blocking=False):
            return False  # it is being made right now
        try:
            return self._refresh()
        except LocalModelUnavailable as problem:
            log_failure("build index", str(problem))
        except Exception as error:  # noqa: BLE001  the service goes on without the search (BR14.6)
            log_failure("build index", error)
        finally:
            self._building_it.release()
        return False

    def _refresh(self) -> bool:
        latest = {citation.clause.clauseId: citation for citation in self._building.latest_clauses()}
        wanted = {clause_id: _fingerprint(citation) for clause_id, citation in latest.items()}
        if self._index is not None and {k: e.textFingerprint for k, e in self._index.items()} == wanted:
            return True
        prepared = [f"title: {citation.title} | text: {citation.clause.text}" for citation in latest.values()]
        vectors = self._numbers.embed(prepared, BUILD_TIME) if prepared else []
        self._index = {
            clause_id: IndexEntry(clause_id, _of_length_1(vector), wanted[clause_id])
            for clause_id, vector in zip(latest, vectors, strict=True)
        }
        log_event("build index", f"{len(self._index)} clauses")
        return True

    # --- Searching (BR14.4) ----------------------------------------------------------------------

    def nearest(self, question: str) -> list[Citation] | None:
        """For a question. Also ended and only proposed clauses, which the answer names as such (BR13.6).
        None if there is no search now."""
        return self._search(question, lambda _: True)

    def for_payer(self, place: str, fault: str, received_at: datetime) -> list[Citation] | None:
        """For who pays. The words of the resident are never used, and a clause that had ended on the
        day of the report, or was only proposed, is left out before the nearest are taken (BR14.5)."""

        def decides(citation: Citation) -> bool:
            return not citation.is_only_proposed and not citation.has_ended(received_at)

        return self._search(texts.who_pays(place, fault), decides)

    def _search(self, question: str, fits: Callable[[Citation], bool]) -> list[Citation] | None:
        index = self._index
        if index is None:
            log_failure(STEP, "there is no index yet")
            return None
        latest = {citation.clause.clauseId: citation for citation in self._building.latest_clauses()}
        usable, is_old = [], latest.keys() != index.keys()
        for entry in index.values():  # BR14.2
            citation = latest.get(entry.clauseId)
            if citation is None or _fingerprint(citation) != entry.textFingerprint:
                is_old = True
            elif fits(citation):
                usable.append((entry, citation))
        if is_old:
            self.refresh_in_background()
        if not usable:
            return []
        try:
            wanted = _of_length_1(self._numbers.embed([f"task: search result | query: {question}"], SEARCH_TIME)[0])
        except LocalModelUnavailable as problem:
            log_failure(STEP, str(problem))
            return None
        if len(wanted) != len(usable[0][0].vector):
            log_failure(STEP, "the index was made with another model")
            return None
        # The number of the clause decides between equally near ones, so the order is always the same.
        usable.sort(key=lambda hit: (-math.sumprod(wanted, hit[0].vector), hit[0].clauseId))
        return [citation for _, citation in usable[:NEAREST]]


def _fingerprint(citation: Citation) -> str:
    return sha256(f"{citation.title}\n{citation.clause.text}".encode()).hexdigest()


def _of_length_1(vector: Vector) -> Vector:
    length = math.hypot(*vector)
    return tuple(number / length for number in vector)
