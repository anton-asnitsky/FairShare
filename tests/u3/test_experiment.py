"""The experiment without any model (step 16, BR15.1 to BR15.11).

The answers here are the same for all 20 reports, and wrong on purpose: the right ones are decided by
a person, and no file of the project may hold them before that.
"""

import json
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

import experiment.__main__ as program
from experiment.material import DATA, ExperimentProblem, answer_sheet, fingerprint, load_answers, load_material
from experiment.models import LocalAnswers, ModelAnswer, OpenAiModel, Outage, Refused
from experiment.report import results_page
from experiment.runs import TRIAL, Budget, Experiment, Names, PaidModel, Run, RunStatus, judge
from experiment.settings import Prices
from fairshare.ai_provider import open_model
from fairshare.local_model import LocalModel
from fairshare.model import Rule
from fairshare.settings import AiSettings
from fairshare.suggester import INSTRUCTIONS, AiSuggester, task

NOW = datetime(2027, 1, 2, 9, 0, tzinfo=UTC)
CLAUSE = "lift-contract:1:4.2"  # what the invented answers name, whatever the report is
PROJECT = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def material():
    return load_material(NOW)


def write_answers(folder, **changes):
    row = {"payer": "covered", "clauseId": CLAUSE, "decidedOn": "2026-12-31", **changes}
    rows = [{"reportNumber": number, **row} for number in range(1, 21)]
    (folder / "answers.json").write_text(json.dumps({"answers": rows}))
    return rows


@pytest.fixture
def answers(tmp_path, material):
    write_answers(tmp_path)
    return load_answers(material, NOW.date(), tmp_path)


# --- The files (BR15.1, BR15.3) ------------------------------------------------------------------


def test_br15_1_fr16_1_the_groups_agree_with_the_rules(material):
    has_rule = [
        isinstance(material.building.look_up(report.place, report.fault, NOW), Rule) for report in material.reports
    ]
    assert has_rule == [True] * 12 + [False] * 8
    assert [report.group for report in material.reports][12:] == ["clause"] * 5 + ["none"] * 3


@pytest.mark.parametrize(
    ("number", "change", "problem"),
    [
        (13, {"group": "rule"}, "12, 5 and 3"),
        (20, {"place": "garden", "fault": "burstPipe"}, "twice"),
        (20, {"place": "cellar"}, "not in the lists"),
        (20, {"reportNumber": 21}, "numbered"),
        (20, {"extra": 1}, "cannot be read"),
    ],
)
def test_br15_1_wrong_reports_do_not_start(tmp_path, number, change, problem):
    content = json.loads((DATA / "reports.json").read_text(encoding="utf-8"))
    content["reports"][number - 1].update(change)
    (tmp_path / "reports.json").write_text(json.dumps(content))
    with pytest.raises(ExperimentProblem, match=problem):
        load_material(NOW, tmp_path)


def test_br15_1_a_group_that_disagrees_with_a_rule_does_not_start(tmp_path):
    content = json.loads((DATA / "reports.json").read_text(encoding="utf-8"))
    first, other = content["reports"][0], content["reports"][12]
    first["group"], other["group"] = other["group"], first["group"]
    (tmp_path / "reports.json").write_text(json.dumps(content))
    with pytest.raises(ExperimentProblem, match="report 1 does not agree"):
        load_material(NOW, tmp_path)


def test_br15_3_an_answers_file_without_answers_does_not_start(material, tmp_path):
    empty = [{"reportNumber": n, "payer": None, "clauseId": None, "decidedOn": None} for n in range(1, 21)]
    (tmp_path / "answers.json").write_text(json.dumps({"answers": empty}))
    with pytest.raises(ExperimentProblem, match="missing: 1, 2, 3"):
        load_answers(material, NOW.date(), tmp_path)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"payer": "nobody"}, "not in the list"),
        ({"clauseId": None}, "names no clause"),
        ({"clauseId": "bylaws:1:7.4"}, "names no clause"),  # an old version
        ({"payer": "unclear"}, "names a clause"),
        ({"decidedOn": None}, "no day"),
        ({"decidedOn": "2027-01-03"}, "still to come"),
    ],
)
def test_br15_3_an_answer_that_cannot_be_right_does_not_start(material, tmp_path, change, problem):
    write_answers(tmp_path, **change)
    with pytest.raises(ExperimentProblem, match=problem):
        load_answers(material, NOW.date(), tmp_path)


def test_br15_3_the_sheet_shows_reports_and_clauses_and_no_proposal(material):
    sheet = answer_sheet(material)
    assert all(report.text in sheet for report in material.reports)
    assert all(clause.text in sheet for clause in material.clauses.values())
    table = sheet.split("## The 20 reports")[1].split("## The clauses")[0]
    assert not any(word in table for word in ("rule", "clause", "none", "R0", "shared", "covered", "privateOwner"))
    assert all(line.count("|") == 5 for line in table.splitlines() if line)
    assert "R01" not in sheet and "bylaws:1:" not in sheet
    assert (DATA / "answer-sheet.md").read_text(encoding="utf-8") == sheet


# --- What each model gets, and says (BR15.5, BR15.10) --------------------------------------------


def openai(answer, asked=None):
    def reply(request):
        if asked is not None:
            asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return OpenAiModel("invented-openai-key", "gpt-6-luna", httpx.MockTransport(reply))


def written(text, **more):
    output = [
        {"type": "reasoning", "summary": []},
        {"type": "message", "content": [{"type": "output_text", "text": text}]},
    ]
    usage = {"input_tokens": 700, "output_tokens": 90}
    return httpx.Response(200, json={"model": "gpt-6-luna-exact", "output": output, "usage": usage, **more})


def test_br15_5_br15_10_the_request_to_openai():
    asked = []
    form = {"type": "object", "properties": {"payer": {"type": "string"}}, "required": ["payer"]}
    answer = openai(written('{"payer": "none"}'), asked).ask({"place": "roof"}, form)
    assert answer == ModelAnswer('{"payer": "none"}', "gpt-6-luna-exact", 700, 90)
    body = json.loads(asked[0].content)
    assert str(asked[0].url) == "https://api.openai.com/v1/responses"
    assert set(body) == {"model", "input", "max_output_tokens", "store", "text"}
    assert body["store"] is False and body["input"][0]["content"] == INSTRUCTIONS
    schema = body["text"]["format"]
    assert (schema["type"], schema["strict"]) == ("json_schema", True)
    assert schema["schema"] == {**form, "additionalProperties": False}
    assert "invented-openai-key" not in asked[0].content.decode()


@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        (httpx.ReadTimeout("invented-openai-key"), Outage),
        (httpx.Response(500, text="invented-openai-key"), Outage),
        (httpx.Response(429, json={"error": {"type": "rate_limit_exceeded"}}), Outage),
        (httpx.Response(429, json={"error": {"type": "insufficient_quota"}}), Refused),
        (
            httpx.Response(401, json={"error": {"type": "invalid_request_error", "message": "invented-openai-key"}}),
            Refused,
        ),
        (httpx.Response(404, json={"error": {"type": "Invented-openai-key!"}}), Refused),
        (httpx.Response(200, json={"output": []}), Outage),
    ],
)
def test_br15_7_br15_10_an_outage_and_a_refusal_are_told_apart_without_the_key(answer, kind):
    with pytest.raises(kind) as error:
        openai(answer).ask({}, {})
    assert "invented-openai-key" not in str(error.value).lower()


def test_br15_6_a_refusal_or_a_cut_off_answer_is_text_that_cannot_be_read(material):
    refusal = [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]
    answer = openai(written("", output=refusal)).ask({}, {})
    assert judge(answer.content, "roof", []) == ("unclear", None, "notNeeded", "unreadable")


def test_br15_5_the_local_model_gets_the_same_instructions_and_form():
    asked = []

    def reply(request):
        asked.append(json.loads(request.content))
        answer = {"message": {"content": "{}"}, "model": "local", "prompt_eval_count": 5, "eval_count": 2}
        return httpx.Response(200, json=answer)

    local = LocalAnswers(LocalModel("http://pc:1", "local", httpx.MockTransport(reply)))
    form = {"type": "object"}
    assert local.ask({"place": "roof"}, form) == ModelAnswer("{}", "local", 5, 2)
    assert [m["content"] for m in asked[0]["messages"]] == [INSTRUCTIONS, '{"place": "roof"}']
    assert asked[0]["format"] == form
    broken = LocalAnswers(LocalModel("http://pc:1", "local", httpx.MockTransport(lambda _: httpx.Response(500))))
    with pytest.raises(Outage):
        broken.ask({}, form)


# --- Judging (BR15.6) ----------------------------------------------------------------------------


def says(material, clause=CLAUSE, **changes):
    quote = material.clauses[clause].text if clause in material.clauses else ""
    return json.dumps({"clause": clause, "quote": quote, "reason": "", "payer": "covered", **changes})


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, ("covered", CLAUSE, "passed", None)),
        ({"quote": "words that are not in the clause"}, ("unclear", None, "failed", "failedCheck")),
        ({"clause": "bylaws:2:3.1"}, ("unclear", None, "failed", "failedCheck")),  # not offered
        ({"payer": "privateOwner"}, ("unclear", None, "passed", "failedCheck")),  # not for a common place
        ({"clause": "none", "payer": "none"}, ("unclear", None, "notNeeded", "chosen")),
        ({"payer": 5}, ("unclear", None, "notNeeded", "unreadable")),
    ],
)
def test_br15_6_fr16_6_an_answer_counts_only_with_its_checks(material, changes, expected):
    content = json.dumps({**json.loads(says(material)), **changes})
    assert judge(content, "lift", [material.clauses[CLAUSE]]) == expected


@pytest.mark.parametrize("content", ["", "not JSON", "[]", "{}", '{"clause": "none"}'])
def test_br15_6_what_cannot_be_read_is_unclear(content):
    assert judge(content, "lift", []) == ("unclear", None, "notNeeded", "unreadable")


# --- The runs ------------------------------------------------------------------------------------


class Search:
    """Always finds the same two clauses."""

    def __init__(self, material):
        self.found = [c for c in material.building.latest_clauses() if c.clause.clauseId.startswith("lift-contract")]
        self.asked = []
        self.is_ready = True

    def refresh(self):
        return self.is_ready

    def for_payer(self, place, fault, at):
        self.asked.append((place, fault))
        return self.found


class Scripted:
    """A model that gives the prepared answers, or does something else at one call."""

    def __init__(self, content):
        self.content = content
        self.asked = []
        self.at_call = {}

    def ask(self, message, form):
        self.asked.append((message, form))
        problem = self.at_call.get(len(self.asked))
        if isinstance(problem, BaseException):
            raise problem
        return ModelAnswer(problem or self.content, "exact-name", 700, 90)


class Desk:
    def __init__(self, material, answers, folder, content=None):
        self.material, self.answers, self.folder = material, answers, folder
        self.search = Search(material)
        self.local = Scripted(content or says(material))
        self.openai = Scripted(content or says(material))
        self.pauses, self.costs = [], []

    def begin(self, now=NOW, openai="gpt-6-luna", local="gemma4:e4b", answers=None):
        self.experiment = Experiment(
            self.material,
            answers or self.answers,
            self.search,
            self.local,
            self.openai,
            Names("embeddinggemma", local, openai),
            self.folder,
            now,
            check_cost=lambda *size: self.costs.append(size),
            pause=self.pauses.append,
        )
        return self.experiment

    def page(self):
        return results_page(self.experiment, self.material, self.answers, Decimal("0.5"))


@pytest.fixture
def desk(material, answers, tmp_path):
    return Desk(material, answers, tmp_path / "results")


def test_br15_4_br15_5_four_runs_with_one_search(desk):
    finished = desk.begin().carry_out()
    assert finished == list(Run)
    assert len(desk.search.asked) == 23
    assert (len(desk.local.asked), len(desk.openai.asked)) == (20, 3 + 20 + 8)
    assert desk.costs == [(700, 90, 28)]
    assert desk.local.asked == desk.openai.asked[3:23]  # the same input
    results = desk.experiment.results(Run.RULES_THEN_OPENAI)
    assert [result.model for result in results] == [None] * 12 + ["exact-name"] * 8
    rules = desk.experiment.results(Run.RULES_ONLY)
    assert [result.unclearBecause for result in rules] == [None] * 12 + ["noRule"] * 8
    assert {result.quoteCheck for result in rules} == {"notNeeded"}


def test_fr16_5_no_model_gets_the_report_its_group_a_rule_or_the_answer(desk):
    desk.begin().carry_out()
    for message, _ in desk.local.asked + desk.openai.asked:
        assert set(message) == {"place", "fault", "clauses"}
    sent = json.dumps(desk.openai.asked)
    assert not any(report.text in sent for report in desk.material.reports)
    assert "decidedOn" not in sent and '"group"' not in sent and "R01" not in sent


def test_br15_5_the_trial_uses_none_of_the_20(desk):
    of_the_20 = {(report.place, report.fault) for report in desk.material.reports}
    assert len(set(TRIAL)) == 3 and not of_the_20 & set(TRIAL)


def test_br15_7_a_finished_experiment_asks_nothing_again(desk):
    desk.begin().carry_out()
    before = {path.name: path.read_bytes() for path in desk.experiment.folder.iterdir()}
    asked = len(desk.search.asked), len(desk.local.asked), len(desk.openai.asked)
    later = datetime(2027, 1, 5, tzinfo=UTC)
    assert desk.begin(later).carry_out() == list(Run)
    assert (len(desk.search.asked), len(desk.local.asked), len(desk.openai.asked)) == asked
    assert {path.name: path.read_bytes() for path in desk.experiment.folder.iterdir()} == before
    assert desk.experiment.started_at == NOW


def test_br15_7_an_outage_is_tried_three_times_and_the_other_runs_go_on(desk):
    desk.local.at_call = {5: Outage("slow"), 8: Outage("slow"), 9: Outage("slow"), 10: Outage("slow")}
    finished = desk.begin().carry_out()
    assert finished == [Run.RULES_ONLY, Run.OPENAI_MODEL, Run.RULES_THEN_OPENAI]
    assert desk.pauses == [5, 5, 20]
    assert desk.experiment.status(Run.LOCAL_MODEL) is RunStatus.ENDED
    assert "| 2. Local model | no score |" in desk.page()
    assert desk.begin().carry_out() == list(Run)  # from its beginning
    assert len(desk.local.asked) == 10 + 20
    assert desk.experiment.attempts_before(Run.LOCAL_MODEL) == 1


def test_br15_7_a_stopped_run_starts_again_and_keeps_what_it_had(desk):
    class Stopped(BaseException):
        pass

    desk.openai.at_call = {3 + 7: Stopped()}
    with pytest.raises(Stopped):
        desk.begin().carry_out()
    assert desk.experiment.status(Run.OPENAI_MODEL) is RunStatus.RUNNING
    assert len(desk.experiment.results(Run.OPENAI_MODEL)) == 6
    assert desk.begin().carry_out() == list(Run)
    kept = json.loads((desk.experiment.folder / "openAiModel-without-score-1.json").read_text())
    assert (kept["status"], len(kept["answers"])) == ("running", 6)
    assert len(desk.local.asked) == 20 and len(desk.search.asked) == 23


def test_br15_7_a_refusal_ends_the_experiment_and_names_the_reason(desk):
    desk.openai.at_call = {3 + 4: Refused("OpenAI answered with status 429, insufficient_quota")}
    with pytest.raises(ExperimentProblem, match="insufficient_quota"):
        desk.begin().carry_out()
    assert desk.experiment.status(Run.OPENAI_MODEL) is RunStatus.ENDED
    assert desk.experiment.status(Run.RULES_THEN_OPENAI) is None
    assert desk.pauses == []


def test_workflow_27_a_trial_that_fails_starts_no_run(desk):
    desk.openai.content = "no form"
    with pytest.raises(ExperimentProblem, match="fixed form"):
        desk.begin().carry_out()
    assert desk.experiment.status(Run.RULES_ONLY) is None


def test_workflow_27_without_the_search_nothing_starts(desk):
    desk.search.is_ready = False
    with pytest.raises(ExperimentProblem, match="search is not ready"):
        desk.begin().carry_out()
    desk.search.is_ready = True
    desk.search.for_payer = lambda *_: None
    with pytest.raises(ExperimentProblem, match="search stopped"):
        desk.begin().carry_out()
    assert desk.openai.asked == []


def test_br15_3_nothing_may_change_after_the_first_start(desk, material, tmp_path):
    desk.begin()
    write_answers(tmp_path, payer="unclear", clauseId=None)
    others = load_answers(material, NOW.date(), tmp_path)
    with pytest.raises(ExperimentProblem, match="have changed"):
        desk.begin(answers=others)
    with pytest.raises(ExperimentProblem, match="other models"):
        desk.begin(local="another")
    assert fingerprint(material, desk.answers, "x") != fingerprint(material, desk.answers, "y")


def test_br15_3_other_instructions_for_the_model_count_as_a_change(material, answers, monkeypatch):
    before = fingerprint(material, answers, "x")
    monkeypatch.setattr("experiment.material.INSTRUCTIONS", INSTRUCTIONS + " Think twice.")
    assert fingerprint(material, answers, "x") != before


def test_br15_3_another_openai_model_gets_the_same_answers(desk, material, tmp_path):
    desk.begin()
    write_answers(tmp_path, payer="unclear", clauseId=None)
    others = load_answers(material, NOW.date(), tmp_path)
    with pytest.raises(ExperimentProblem, match="have changed"):
        desk.begin(openai="other/model", answers=others)
    assert not (desk.folder / "other_model").exists()


def test_br15_7_another_openai_model_is_an_experiment_of_its_own(desk):
    first = desk.begin().folder
    desk.experiment.carry_out()
    second = desk.begin(openai="other/model")
    assert second.folder != first and second.folder.parent == first.parent
    assert second.status(Run.RULES_ONLY) is None


# --- The table (BR15.9) --------------------------------------------------------------------------


def test_br15_9_fr16_8_the_page_shows_80_answers_and_the_real_score(desk):
    desk.begin().carry_out()
    page = desk.page()
    rows = [line for line in page.split("## All answers")[1].splitlines() if line.startswith("| ")][1:]
    assert len(rows) == 80
    assert "| 3. OpenAI model | 20 | 12 | 5 | 3 | 0 | 0 | 0 |" in page
    assert "| 1. Rules only | 0 | 0 | 0 | 0 | 0 | 0 | 0 |" in page
    assert "It was not reached, with 8." in page
    assert "The bot uses this OpenAI model every day" in page and "say nothing about any other model" in page
    assert "Gemini" not in page and "$0.5000" in page


def test_br15_9_the_page_counts_the_answers_that_are_too_slow_for_the_bot(desk, monkeypatch):
    desk.begin().carry_out()
    assert "In run 4, 0 answers of the model took longer" in desk.page()
    monkeypatch.setattr("experiment.report.FIRST_TRY", -1.0)
    asked = sum(result.model is not None for result in desk.experiment.results(Run.RULES_THEN_OPENAI))
    assert asked > 0 and f"In run 4, {asked} answers of the model took longer" in desk.page()


def test_br15_9_br15_3_the_page_says_how_the_right_answers_were_made(desk):
    desk.begin().carry_out()
    link = re.search(r"\]\(([^)]+)\): `experiment/data/how-the-answers-were-made\.md`", desk.page())
    page = PROJECT / "experiment" / "results" / "gpt-6-luna" / link[1]
    assert page.resolve() == (DATA / "how-the-answers-were-made.md").resolve()
    assert page.resolve().is_file()


@pytest.mark.parametrize(("payer", "clause", "text"), [("unclear", None, "reached, with 8"), ("covered", CLAUSE, "8")])
def test_br15_6_unclear_is_right_without_a_clause(material, tmp_path, payer, clause, text):
    write_answers(tmp_path, payer=payer, clauseId=clause)
    answers = load_answers(material, NOW.date(), tmp_path)
    nothing = says(material, "none", payer="none")
    desk = Desk(material, answers, tmp_path / "results", nothing)
    desk.begin().carry_out()
    assert sum(r.correct for r in desk.experiment.results(Run.OPENAI_MODEL)) == (20 if payer == "unclear" else 0)
    found = {r.expectedClauseFound for r in desk.experiment.results(Run.OPENAI_MODEL)}
    assert found == ({None} if payer == "unclear" else {True})


# --- Money (BR15.8) ------------------------------------------------------------------------------


PRICES = Prices(Decimal("1"), Decimal("10"))


def test_br15_8_every_call_is_counted_over_all_starts(tmp_path):
    path = tmp_path / "spending.json"
    for _ in range(2):
        PaidModel(openai(written("{}")), Budget(path, PRICES)).ask({}, {})
    assert Budget(path, PRICES).spent == 2 * (Decimal(700) + 90 * 10) / 1_000_000


def test_br15_8_a_lost_answer_counts_as_the_most_and_a_refusal_as_nothing(tmp_path):
    budget = Budget(tmp_path / "spending.json", PRICES)
    with pytest.raises(Refused):
        budget.ask(openai(httpx.Response(401)), {}, {})
    assert budget.spent == 0
    with pytest.raises(Outage):
        budget.ask(openai(httpx.ReadTimeout("slow")), {}, {})
    assert budget.spent > Decimal("0.04")  # 4000 tokens at $10 for a million


def test_br15_8_the_call_that_could_pass_two_dollars_is_not_sent(tmp_path):
    path, asked = tmp_path / "spending.json", []
    path.write_text(json.dumps({"dollars": ["1.97"]}))
    budget = Budget(path, PRICES)
    with pytest.raises(ExperimentProblem, match=r"limit of \$2"):
        budget.ask(openai(written("{}"), asked), {}, {})
    assert asked == [] and budget.spent == Decimal("1.97")
    budget.check_enough(1000, 100, 14)
    with pytest.raises(ExperimentProblem, match="passes the limit"):
        budget.check_enough(1000, 100, 16)


def test_br15_8_spending_that_cannot_be_read_stops_the_experiment(tmp_path):
    (tmp_path / "spending.json").write_text("{")
    with pytest.raises(ExperimentProblem, match="spending.json"):
        Budget(tmp_path / "spending.json", PRICES)


# --- The program (BR15.10, BR15.11) --------------------------------------------------------------


def test_the_program_prints_the_sheet_and_knows_its_words(capsys):
    assert program.main(["sheet"]) == 0
    assert capsys.readouterr().out.startswith("# Answer sheet")
    assert program.main([]) == program.main(["run"]) == 2


def test_br15_10_without_the_key_it_does_not_start(capsys, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert program.main(["start"]) == 1
    assert "OPENAI_API_KEY is missing" in capsys.readouterr().out


def test_br15_10_a_whole_start_leaves_no_key_in_any_file_or_output(tmp_path, material, monkeypatch, capsys):
    write_answers(tmp_path)
    monkeypatch.setattr(program, "load_answers", lambda m, today: load_answers(m, today, tmp_path))
    monkeypatch.setattr(program, "DocumentSearch", lambda *_: Search(material))
    monkeypatch.setattr(program, "LocalAnswers", lambda _: Scripted(says(material)))
    key = "invented-openai-key"
    monkeypatch.setattr(program, "OpenAiModel", lambda *_: openai(written(says(material))))
    prices = {"FAIRSHARE_OPENAI_INPUT_PRICE": "0.25", "FAIRSHARE_OPENAI_OUTPUT_PRICE": "2"}
    assert program.start({"OPENAI_API_KEY": key, **prices}, NOW, tmp_path / "results") == 0
    files = [path for path in (tmp_path / "results").rglob("*") if path.is_file()]
    names = {path.name for path in files}
    assert {"spending.json", "start.json", "searches.json", "trial.json", "results.md"} <= names
    assert not any(key in path.read_text(encoding="utf-8") for path in files)
    assert key not in "".join(capsys.readouterr())


def parts_with(name, file):
    """The parts of a compose file, such as a service, in which a line that is no comment has this name."""
    found, part = [], ""
    for line in (PROJECT / file).read_text(encoding="utf-8").splitlines():
        if re.match(r" {0,2}[\w-]+:", line):
            part = line.strip().split(":")[0]
        if name in line and not line.strip().startswith("#"):
            found.append(part)
    return found


def test_br15_10_only_the_service_and_the_experiment_get_the_key():
    assert parts_with("OPENAI_API_KEY", "compose.yaml") == ["service"]
    assert parts_with("GEMINI_API_KEY", "compose.yaml") == ["service"]
    assert parts_with("OPENAI_API_KEY", "compose.experiment.yaml") == ["experiment"]
    assert parts_with("GEMINI_API_KEY", "compose.experiment.yaml") == []
    used = [path.name for path in (PROJECT / "fairshare").rglob("*.py") if "OPENAI_API_KEY" in path.read_text("utf-8")]
    assert used == ["settings.py"]


def test_br13_19_compose_chooses_openai_and_its_model_by_default():
    compose = (PROJECT / "compose.yaml").read_text(encoding="utf-8")
    assert "FAIRSHARE_AI_PROVIDER: ${FAIRSHARE_AI_PROVIDER:-openai}" in compose
    assert "FAIRSHARE_OPENAI_MODEL: ${FAIRSHARE_OPENAI_MODEL:-gpt-6-luna}" in compose


def test_br15_5_the_bot_and_the_experiment_send_the_same_bytes_for_a_payer(material):
    asked = []

    def keep(request):
        asked.append(request)
        return written(says(material))

    ai = AiSettings("openai", "invented-openai-key", "gpt-6-luna", "gpt-6-luna")
    search = Search(material)
    bot = AiSuggester(open_model(ai, ai.model, transport=httpx.MockTransport(keep)), search)
    bot.suggest("lift", "routineLiftFault", NOW)
    clauses = [citation.clause for citation in search.for_payer("lift", "routineLiftFault", NOW)]
    OpenAiModel(ai.key, ai.model, httpx.MockTransport(keep)).ask(*task("lift", "routineLiftFault", clauses))
    assert len(asked) == 2 and asked[0].content == asked[1].content
    assert asked[0].headers["authorization"] == asked[1].headers["authorization"]


def test_br15_11_the_experiment_has_no_way_to_the_buildings_data():
    compose = (PROJECT / "compose.experiment.yaml").read_text(encoding="utf-8")
    settings = [line for line in compose.splitlines() if not line.strip().startswith("#")]
    assert any("OPENAI_API_KEY" in setting for setting in settings)
    for name in ("NOCODB", "TELEGRAM", "SECRET", "DATA_DIR", "GEMINI", "GMAIL"):
        assert not any(name in setting for setting in settings)
    code = "".join(path.read_text(encoding="utf-8") for path in (PROJECT / "experiment").glob("*.py"))
    for name in ("open_record_store", "SqliteStore", "load_settings", "telegramAccount"):
        assert name not in code


def test_br15_3_the_day_of_an_answer_is_kept(answers):
    assert {answer.decidedOn for answer in answers.values()} == {date(2026, 12, 31)}
