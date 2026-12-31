"""LocalModel and DocumentSearch (step 8). Nothing here calls Ollama."""

import json
import time
from dataclasses import replace
from datetime import UTC, datetime
from threading import Event, Thread

import httpx
import pytest

from fairshare.building_records import BuildingRecords
from fairshare.document_search import DocumentSearch
from fairshare.local_model import LocalModel, LocalModelUnavailable
from fairshare.model import Clause, Document, Fault, Place, Resident
from fairshare.record_store import StoreUnavailable
from fairshare.suggester import AiSuggester
from tests.u1.helpers import START, loaded_store
from tests.u1.test_ai_assistant import gemini
from tests.u3.numbers import PretendedNumbers, numbers_of

SUMMER_2025 = datetime(2025, 6, 1, tzinfo=UTC)


class Search:
    """A search on the invented building, with work in the background kept until it is wanted."""

    def __init__(self, ready=True):
        self.store = loaded_store()
        self.numbers = PretendedNumbers()
        self.waiting = []
        self.search = DocumentSearch(BuildingRecords(self.store), self.numbers, self.waiting.append)
        if ready:
            assert self.search.refresh()

    def ids(self, question):
        return [citation.clause.clauseId for citation in self.search.nearest(question)]

    def payer_ids(self, place, fault, at=START):
        return [citation.clause.clauseId for citation in self.search.for_payer(place, fault, at)]


@pytest.fixture
def desk():
    return Search()


# --- The local model -----------------------------------------------------------------------------


def ollama(answer):
    """`answer` is a response, an exception, or a function of the request."""
    asked = []

    def reply(request):
        asked.append(request)
        given = answer(request) if callable(answer) else answer
        if isinstance(given, Exception):
            raise given
        return given

    return LocalModel("http://pc:11434", "embeddinggemma", httpx.MockTransport(reply)), asked


def test_br14_1_the_texts_go_to_the_model_on_this_pc_which_stays_loaded():
    model, asked = ollama(httpx.Response(200, json={"embeddings": [[1, 0.5], [0, 2]]}))
    assert model.embed(["one", "two"], 3) == [(1.0, 0.5), (0.0, 2.0)]
    assert str(asked[0].url) == "http://pc:11434/api/embed"
    assert json.loads(asked[0].content) == {"model": "embeddinggemma", "input": ["one", "two"], "keep_alive": -1}


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(404, json={"error": "no such model"}),
        httpx.Response(200, text="not JSON"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"embeddings": [[1.0]]}),  # one for two texts
        httpx.Response(200, json={"embeddings": [[1.0], []]}),
        httpx.Response(200, json={"embeddings": [[1.0], [0.0]]}),  # no direction
        httpx.Response(200, json={"embeddings": [[1.0], ["2"]]}),
        httpx.Response(200, json={"embeddings": [[1.0], [1.0, 2.0]]}),
        httpx.Response(200, text='{"embeddings": [[1.0], [NaN]]}'),
        httpx.ConnectError("http://pc:11434 secret text"),
        httpx.ReadTimeout("secret text"),
    ],
)
def test_br14_6_anything_else_counts_as_unavailable_and_names_no_text(answer):
    model, _ = ollama(answer)
    with pytest.raises(LocalModelUnavailable) as error:
        model.embed(["secret text", "two"], 3)
    assert "secret" not in str(error.value) and "11434" not in str(error.value)


def test_br13_17_a_model_that_never_answers_is_left():
    released = Event()
    model, _ = ollama(lambda _: released.wait(5) or httpx.Response(200, json={"embeddings": [[1.0]]}))
    start = time.monotonic()
    with pytest.raises(LocalModelUnavailable, match="slow"):
        model.embed(["text"], 0.1)
    assert time.monotonic() - start < 1
    released.set()


# --- Building the index --------------------------------------------------------------------------


def test_br14_1_br14_3_the_index_holds_the_latest_clauses_and_is_made_once(desk):
    (texts, seconds), *more = desk.numbers.asked
    assert (len(texts), seconds, more) == (24, 10.0, [])
    assert texts[0].startswith("title: Bylaws | text: The roof is common property.")
    assert sum("parking gate" in text for text in texts) == 1  # not that of version 1
    names = [resident.name for resident in desk.store.find(Resident)]
    assert not any(name in text for name in names for text in texts)
    assert desk.search.refresh() and desk.numbers.builds == 1  # nothing has changed


def test_br14_3_a_new_changed_or_removed_clause_makes_it_again(desk):
    clause = desk.store.get(Clause, clauseId="house:1:4")
    desk.store.update(replace(clause, text="The committee pays for removing cats."))
    assert desk.search.refresh() and desk.numbers.builds == 2
    assert desk.ids("cats")[0] == "house:1:4"
    desk.store.remove(replace(clause, text="The committee pays for removing cats."))
    assert desk.search.refresh() and desk.numbers.builds == 3
    assert "house:1:4" not in desk.search._index


def test_br14_3_while_a_new_index_is_made_the_old_one_answers(desk):
    clause = desk.store.get(Clause, clauseId="house:1:4")
    desk.store.update(replace(clause, text="Another text."))
    started, go_on, seen = Event(), Event(), []

    def slowly():
        desk.numbers.meanwhile = lambda: None
        started.set()
        go_on.wait(5)

    desk.numbers.meanwhile = slowly
    building = Thread(target=lambda: seen.append(desk.search.refresh()))
    building.start()
    assert started.wait(5)
    assert desk.search.refresh() is False  # only one at a time
    assert "bylaws:2:7.4" in desk.ids("Who pays for the parking gate?")
    go_on.set()
    building.join(5)
    assert seen == [True]


def test_br14_3_br14_6_a_failed_build_keeps_the_old_index_and_is_logged(desk, capture_logs, monkeypatch):
    before = desk.search._index
    clause = desk.store.get(Clause, clauseId="house:1:4")
    desk.store.update(replace(clause, text="A secret text."))
    desk.numbers.is_running = False
    assert desk.search.refresh() is False
    monkeypatch.setattr(desk.store, "find", lambda *_, **__: 1 / 0)
    assert desk.search.refresh() is False
    assert desk.search._index is before
    assert "cannot be reached" in capture_logs() and "ZeroDivisionError" in capture_logs()
    assert "secret" not in capture_logs()


# --- Searching -----------------------------------------------------------------------------------


def test_br14_4_a_search_gives_the_8_nearest_and_never_an_old_version(desk):
    found = desk.ids("Who pays for the parking gate?")
    assert found[0] == "bylaws:2:7.4" and len(found) == 8
    assert not any(clause_id.startswith("bylaws:1:") for clause_id in found)
    assert found == desk.ids("Who pays for the parking gate?")
    assert desk.numbers.asked[-1] == (["task: search result | query: Who pays for the parking gate?"], 3.0)


def test_br14_4_fewer_clauses_give_fewer_hits(desk):
    for clause in desk.store.find(Clause):
        if not clause.clauseId.startswith("lift-contract"):
            desk.store.remove(clause)
    assert desk.search.refresh()
    assert desk.ids("the lift") == ["lift-contract:1:4.1", "lift-contract:1:4.2"]


def test_br14_2_a_clause_that_changed_since_is_left_out_and_the_index_made_again(desk):
    clause = desk.store.get(Clause, clauseId="bylaws:2:7.4")
    desk.store.update(replace(clause, text="The parking gate is paid by nobody."))
    found = desk.ids("Who pays for the parking gate?")
    assert "bylaws:2:7.4" not in found and len(found) == 8
    assert desk.waiting == [desk.search.refresh]
    desk.waiting.pop()()
    assert desk.ids("Who pays for the parking gate?")[0] == "bylaws:2:7.4"
    assert desk.waiting == []


def test_br14_2_a_document_that_is_no_longer_the_latest_is_left_out(desk):
    old = desk.store.get(Document, documentId="house", version=1)
    desk.store.update(replace(old, isLatest=False))
    assert not any(clause_id.startswith("house:") for clause_id in desk.ids("lights in the garden"))
    assert desk.waiting


def test_br14_5_br1_3_ended_and_only_proposed_clauses_never_suggest_who_pays(desk):
    assert "roof-warranty:1:2.1" in desk.ids("Who repairs leaks in the roof?")
    assert "minutes-2:1:3" in desk.ids("Who pays for burst garden pipes?")
    assert "roof-warranty:1:2.1" not in desk.payer_ids("roof", "leak")
    assert "roof-warranty:1:2.1" in desk.payer_ids("roof", "leak", at=SUMMER_2025)  # it was in force then
    found = desk.payer_ids("garden", "burstPipe")
    assert "minutes-2:1:3" not in found and len(found) == 8


def test_br14_4_the_question_about_a_payer_is_made_from_the_lists_only(desk):
    for place in Place:
        for fault in Fault:
            desk.payer_ids(place, fault)
    asked = [texts[0].removeprefix("task: search result | query: ") for texts, _ in desk.numbers.asked[1:]]
    assert "Who pays for a broken light in the garden?" in asked
    assert "Who pays for pests inside an apartment?" in asked
    assert "Who pays for a routine fault of the lift?" in asked
    assert "Who pays for a repair?" in asked
    assert all(question.startswith("Who pays for ") and question.endswith("?") for question in asked)


def test_br14_6_without_an_index_or_without_the_model_there_is_no_search(capture_logs):
    desk = Search(ready=False)
    assert desk.search.nearest("secret question") is None
    assert desk.search.refresh()
    desk.numbers.is_running = False
    assert desk.search.nearest("secret question") is None
    assert desk.search.for_payer("roof", "leak", START) is None
    assert "no index yet" in capture_logs() and "secret" not in capture_logs()


def test_br14_6_numbers_of_another_length_are_not_compared(desk):
    desk.numbers.embed = lambda texts, seconds: [(1.0, 2.0) for _ in texts]
    assert desk.search.nearest("the roof") is None


# --- Suggestions of a payer (workflow 18, step 5) ------------------------------------------------


def suggest(desk, place="parking", fault="brokenDoorOrGate"):
    def never(_):
        raise AssertionError("the larger model must not be asked")

    suggester = AiSuggester(gemini(never), desk.search)
    return suggester.suggest(place, fault, START).unclearReason


def test_br14_6_without_the_search_a_fault_without_a_rule_is_unclear(desk):
    desk.numbers.is_running = False
    assert suggest(desk) == "suggestionUnavailable"
    assert suggest(Search(ready=False)) == "suggestionUnavailable"


def test_br14_6_tables_that_do_not_answer_make_it_unclear_too(desk, monkeypatch):
    def fail(*_, **__):
        raise StoreUnavailable("The tables do not answer.")

    monkeypatch.setattr(desk.store, "find", fail)
    assert suggest(desk) == "suggestionUnavailable"


def test_the_pretended_numbers_are_the_same_in_every_run():
    assert numbers_of("Roof, roofs") == numbers_of("roof ROOF")
