"""The four runs (workflow 27, BR15.4 to BR15.8). Everything is saved at once, so a stop loses nothing.

results/spending.json       every call to OpenAI, over all starts and models
results/<OpenAI model>/     one experiment: start.json, searches.json, trial.json, one file for each run, results.md
"""

import json
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any

from experiment.material import (
    ExpectedAnswer,
    ExperimentProblem,
    Group,
    Material,
    TestReport,
    as_json,
    fingerprint,
)
from experiment.models import Model, ModelAnswer, OpenAiModel, Outage, Refused
from experiment.settings import Prices
from fairshare.ai_provider import MAX_OUTPUT_TOKENS
from fairshare.building_records import exact_quote
from fairshare.document_search import DocumentSearch
from fairshare.logs import log_event, log_failure
from fairshare.model import Clause, Payer, Rule, UnclearReason
from fairshare.suggester import task, to_finding

LIMIT = Decimal(2)  # dollars (BR15.8)
TRIES = 3
PAUSES = (5, 20)  # seconds between them
# Place and fault of three faults that are not among the 20 (workflow 27, step 3).
TRIAL = (("garden", "brokenDoorOrGate"), ("roof", "wallCrack"), ("parking", "leak"))
FIELDS = ("clause", "quote", "reason", "payer")


class Run(StrEnum):
    RULES_ONLY = "rulesOnly"
    LOCAL_MODEL = "localModel"
    OPENAI_MODEL = "openAiModel"
    RULES_THEN_OPENAI = "rulesThenOpenAi"


class RunStatus(StrEnum):
    RUNNING = "running"
    FINISHED = "finished"
    ENDED = "ended without a score"


class QuoteCheck(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_NEEDED = "notNeeded"


class Because(StrEnum):
    NO_RULE = "noRule"
    CHOSEN = "chosen"
    FAILED_CHECK = "failedCheck"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class RunResult:
    """One answer in one run."""

    run: str
    reportNumber: int
    model: str | None
    payer: str
    clauseId: str | None
    quoteCheck: str
    unclearBecause: str | None
    expectedClauseFound: bool | None
    correct: bool
    seconds: float
    inputTokens: int | None = None
    outputTokens: int | None = None


# --- Money (BR15.8) ------------------------------------------------------------------------------


class Budget:
    """The cost of a call is saved before it is sent, as the most that it can cost. So a stop, or an
    answer that was lost, never makes the sum too small."""

    def __init__(self, path: Path, prices: Prices) -> None:
        self._path = path
        self._prices = prices
        self._calls: list[str] = _load(path)["dollars"] if path.exists() else []

    @property
    def spent(self) -> Decimal:
        return sum(map(Decimal, self._calls), Decimal(0))

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (input_tokens * self._prices.input + output_tokens * self._prices.output) / 1_000_000

    def ask(self, model: OpenAiModel, message: Mapping[str, Any], form: Mapping[str, Any]) -> ModelAnswer:
        # No text has more tokens than bytes.
        most = self.cost(len(json.dumps(model.body(message, form)).encode()), MAX_OUTPUT_TOKENS)
        if self.spent + most > LIMIT:
            raise ExperimentProblem(f"The next call could pass the limit of ${LIMIT}. Spent so far: ${self.spent:.4f}.")
        self._calls.append(str(most))
        self._save()
        try:
            answer = model.ask(message, form)
        except Refused:
            self._replace_last(Decimal(0))
            raise
        self._replace_last(self.cost(answer.input_tokens, answer.output_tokens))
        return answer

    def check_enough(self, most_input: int, most_output: int, calls: int) -> None:
        """After the trial: would so many more calls of this size stay within the limit?"""
        wanted = self.cost(most_input, most_output) * calls
        if self.spent + wanted > LIMIT:
            raise ExperimentProblem(f"The runs would cost about ${wanted:.2f} more. That passes the limit of ${LIMIT}.")

    def _replace_last(self, cost: Decimal) -> None:
        self._calls[-1] = str(cost)
        self._save()

    def _save(self) -> None:
        save(self._path, {"dollars": self._calls})


class PaidModel:
    """The OpenAI model, with every call within the limit."""

    def __init__(self, model: OpenAiModel, budget: Budget) -> None:
        self._model = model
        self._budget = budget

    def ask(self, message: Mapping[str, Any], form: Mapping[str, Any]) -> ModelAnswer:
        return self._budget.ask(self._model, message, form)


# --- Files ---------------------------------------------------------------------------------------


def save(path: Path, content: object) -> None:
    """Whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(content if isinstance(content, str) else as_json(content), encoding="utf-8")
    os.replace(new, path)


def _load(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ExperimentProblem(f"The saved file {path.name} cannot be read ({type(error).__name__}).") from None


# --- The experiment ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Names:
    search: str
    local: str
    openai: str


class Experiment:
    def __init__(
        self,
        material: Material,
        answers: Mapping[int, ExpectedAnswer],
        search: DocumentSearch,
        local: Model,
        openai: Model,
        names: Names,
        results: Path,
        now: datetime,
        check_cost: Callable[[int, int, int], None],
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        self._material = material
        self._answers = answers
        self._search = search
        self._models = {Run.LOCAL_MODEL: local, Run.OPENAI_MODEL: openai, Run.RULES_THEN_OPENAI: openai}
        self._names = names
        self.folder = results / re.sub(r"[^A-Za-z0-9.-]", "_", names.openai)
        self._check_cost = check_cost
        self._pause = pause
        self.started_at = self._begin(now)

    def _begin(self, now: datetime) -> datetime:
        """BR15.3: what is saved at the first start must be the same at every later one."""
        path = self.folder / "start.json"
        same = {
            "models": asdict(self._names),
            "fingerprint": fingerprint(self._material, self._answers, self._names.search),
        }
        # Also those of other OpenAI models: whoever has seen their results must not change the answers.
        others = [_load(start) for start in sorted(self.folder.parent.glob("*/start.json"))]
        if any(other.get("fingerprint") != same["fingerprint"] for other in others):
            raise ExperimentProblem(
                "The reports, clauses, answers, rules, instructions or search settings have changed since the "
                "first start."
            )
        if not path.exists():
            save(path, {"startedAt": now.isoformat(), **same})
            return now
        saved = _load(path)
        if saved.get("models") != same["models"]:
            raise ExperimentProblem("The experiment was begun with other models.")
        return datetime.fromisoformat(saved["startedAt"])

    def carry_out(self) -> list[Run]:
        """All that is not finished yet. Gives the runs that have a score."""
        found = self._searches()
        self._trial(found)
        for run in Run:
            if self.status(run) is RunStatus.FINISHED:
                log_event("experiment", f"{run} was finished before")
            else:
                self._carry_out(run, found)
        return [run for run in Run if self.status(run) is RunStatus.FINISHED]

    # Searches (workflow 27, step 2)

    def _searches(self) -> dict[str, list[str]]:
        """One search for each report and each trial, used by every run, also after a restart (BR15.5)."""
        path = self.folder / "searches.json"
        if path.exists():
            return _load(path)
        if not self._ready():
            raise ExperimentProblem("The search is not ready. Is Ollama running, and has it the search model?")
        found = {}
        for place, fault in [*((report.place, report.fault) for report in self._material.reports), *TRIAL]:
            clauses = self._search.for_payer(place, fault, self.started_at)
            if clauses is None:
                raise ExperimentProblem("The search stopped. Nothing was saved; start again.")
            found[_about(place, fault)] = [citation.clause.clauseId for citation in clauses]
        save(path, found)
        return found

    def _ready(self) -> bool:
        """The first try can fail because the model is still being loaded."""
        for number in range(TRIES):
            if self._search.refresh():
                return True
            if number < len(PAUSES):
                self._pause(PAUSES[number])
        return False

    # The trial (workflow 27, step 3)

    def _trial(self, found: Mapping[str, list[str]]) -> None:
        path = self.folder / "trial.json"
        if not path.exists():
            save(path, {"answers": self._try_out(found)})
        used = _load(path)["answers"]
        most_input, most_output = (max(row[name] for row in used) for name in ("input_tokens", "output_tokens"))
        paid = [run for run in (Run.OPENAI_MODEL, Run.RULES_THEN_OPENAI) if self.status(run) is not RunStatus.FINISHED]
        without_rule = sum(report.group != Group.RULE for report in self._material.reports)
        calls = sum(20 if run is Run.OPENAI_MODEL else without_rule for run in paid)
        self._check_cost(most_input, most_output, calls)

    def _try_out(self, found: Mapping[str, list[str]]) -> list[dict[str, Any]]:
        made = []
        for place, fault in TRIAL:
            clauses = self._clauses(found, place, fault)
            try:
                answer, seconds = self._ask(Run.OPENAI_MODEL, place, fault, clauses)
            except (Outage, Refused) as problem:
                raise ExperimentProblem(f"The trial failed: {problem}.") from None
            if _readable(answer.content) is None:
                raise ExperimentProblem("The trial failed: the model did not answer in the fixed form.")
            made.append({"about": _about(place, fault), **asdict(answer), "seconds": seconds})
        return made

    # Runs (BR15.4)

    def status(self, run: Run) -> RunStatus | None:
        path = self._path(run)
        return RunStatus(_load(path)["status"]) if path.exists() else None

    def results(self, run: Run) -> list[RunResult]:
        return [RunResult(**row) for row in _load(self._path(run))["answers"]]

    def attempts_before(self, run: Run) -> int:
        """How often this run was begun and got no score."""
        return len(list(self.folder.glob(f"{run}-without-score-*.json")))

    def _path(self, run: Run) -> Path:
        return self.folder / f"{run}.json"

    def _carry_out(self, run: Run, found: Mapping[str, list[str]]) -> None:
        """A run without a score starts again from its beginning; what it had is kept beside it (BR15.7)."""
        if self._path(run).exists():
            os.replace(self._path(run), self.folder / f"{run}-without-score-{self.attempts_before(run) + 1}.json")
        made: list[RunResult] = []

        def keep(status: RunStatus) -> None:
            save(self._path(run), {"run": run, "status": status, "answers": [asdict(result) for result in made]})

        keep(RunStatus.RUNNING)
        try:
            for report in self._material.reports:
                made.append(self._answer(run, report, found))
                keep(RunStatus.RUNNING)
        except Outage as problem:
            log_failure("experiment", f"{run} ends without a score: {problem}")
            keep(RunStatus.ENDED)
            return
        except (Refused, ExperimentProblem) as problem:
            keep(RunStatus.ENDED)
            raise ExperimentProblem(f"{run} ends without a score: {problem}") from None
        keep(RunStatus.FINISHED)
        log_event("experiment", f"{run} is finished")

    def _answer(self, run: Run, report: TestReport, found: Mapping[str, list[str]]) -> RunResult:
        start = time.monotonic()
        rule = None
        if run in (Run.RULES_ONLY, Run.RULES_THEN_OPENAI):
            rule = self._material.building.look_up(report.place, report.fault, self.started_at)
        if isinstance(rule, Rule) or run is Run.RULES_ONLY:
            is_found = isinstance(rule, Rule)
            return self._scored(
                RunResult(
                    run=run,
                    reportNumber=report.reportNumber,
                    model=None,
                    payer=rule.payer if is_found else Payer.UNCLEAR,
                    clauseId=rule.clauseId if is_found else None,
                    quoteCheck=QuoteCheck.NOT_NEEDED,
                    unclearBecause=None if is_found else Because.NO_RULE,
                    expectedClauseFound=None,
                    correct=False,
                    seconds=round(time.monotonic() - start, 3),
                )
            )
        clauses = self._clauses(found, report.place, report.fault)
        answer, seconds = self._ask(run, report.place, report.fault, clauses)
        payer, clause_id, check, because = judge(answer.content, report.place, clauses)
        expected = self._answers[report.reportNumber].clauseId
        return self._scored(
            RunResult(
                run=run,
                reportNumber=report.reportNumber,
                model=answer.model,
                payer=payer,
                clauseId=clause_id,
                quoteCheck=check,
                unclearBecause=because,
                expectedClauseFound=None if expected is None else expected in [c.clauseId for c in clauses],
                correct=False,
                seconds=seconds,
                inputTokens=answer.input_tokens,
                outputTokens=answer.output_tokens,
            )
        )

    def _scored(self, result: RunResult) -> RunResult:
        """BR15.6: payer and clause must both be right; for "unclear" there is no clause."""
        expected = self._answers[result.reportNumber]
        is_right = (result.payer, result.clauseId) == (expected.payer, expected.clauseId)
        return RunResult(**{**asdict(result), "correct": is_right})

    def _clauses(self, found: Mapping[str, list[str]], place: str, fault: str) -> list[Clause]:
        return [self._material.clauses[clause_id] for clause_id in found[_about(place, fault)]]

    def _ask(self, run: Run, place: str, fault: str, clauses: list[Clause]) -> tuple[ModelAnswer, float]:
        """BR15.5: place, fault and clauses, and nothing else. An outage is tried again (BR15.7)."""
        message, form = task(place, fault, clauses)
        for number in range(1, TRIES + 1):
            start = time.monotonic()
            try:
                return self._models[run].ask(message, form), round(time.monotonic() - start, 3)
            except Outage as problem:
                log_failure("experiment", f"try {number} of {TRIES}: {problem}")
                if number == TRIES:
                    raise
                self._pause(PAUSES[number - 1])
        raise AssertionError("not reached")


def judge(content: str, place: str, clauses: list[Clause]) -> tuple[str, str | None, str, str | None]:
    """Payer, clause, quote check, and why it is unclear. The checks are those of the bot (BR15.6)."""
    answer = _readable(content)
    if answer is None:
        return Payer.UNCLEAR, None, QuoteCheck.NOT_NEEDED, Because.UNREADABLE
    finding = to_finding(answer, place, clauses)
    if finding.unclearReason == UnclearReason.NO_DOCUMENT:
        return Payer.UNCLEAR, None, QuoteCheck.NOT_NEEDED, Because.CHOSEN
    if finding.clauseId is not None:
        return finding.payer, finding.clauseId, QuoteCheck.PASSED, None
    named = next((clause for clause in clauses if clause.clauseId == answer["clause"]), None)
    is_quoted = named is not None and exact_quote(named, answer["quote"]) is not None
    return Payer.UNCLEAR, None, QuoteCheck.PASSED if is_quoted else QuoteCheck.FAILED, Because.FAILED_CHECK


def _readable(content: str) -> dict[str, str] | None:
    try:
        answer = json.loads(content)
    except ValueError:
        return None
    is_whole = isinstance(answer, dict) and all(isinstance(answer.get(name), str) for name in FIELDS)
    return answer if is_whole else None


def _about(place: str, fault: str) -> str:
    return f"{place}, {fault}"
