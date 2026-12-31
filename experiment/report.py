"""The table and the scores (BR15.9). They show what was measured, also when it is below the target."""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from experiment.material import GROUPS, ExpectedAnswer, Material
from experiment.runs import Because, Experiment, Run, RunResult, RunStatus
from fairshare.suggester import FIRST_TRY, TIME_LIMIT

TARGET = 16  # of 20, in run 4 (FR16.9)
HOW_THE_ANSWERS_WERE_MADE = "how-the-answers-were-made.md"
NAMES = {
    Run.RULES_ONLY: "1. Rules only",
    Run.LOCAL_MODEL: "2. Local model",
    Run.OPENAI_MODEL: "3. OpenAI model",
    Run.RULES_THEN_OPENAI: "4. Rules, then OpenAI model",
}
COLUMNS = (
    *("Run", "Report", "Group", "Model", "Expected", "Given", "Quote check", "Unclear because"),
    *("Right clause found", "Correct", "Seconds", "Tokens in", "Tokens out"),
)


def results_page(
    experiment: Experiment, material: Material, answers: Mapping[int, ExpectedAnswer], spent: Decimal
) -> str:
    results = {run: experiment.results(run) for run in Run if experiment.status(run) is RunStatus.FINISHED}
    lines = [
        "# Results of the experiment",
        "",
        f"First start: {experiment.started_at:%Y-%m-%d}. The right answers were saved before that. "
        f"[How they were made, and what could have influenced them](../../data/{HOW_THE_ANSWERS_WERE_MADE}): "
        f"`experiment/data/{HOW_THE_ANSWERS_WERE_MADE}`.",
        f"Cost of all OpenAI calls: ${spent:.4f}.",
        "",
        "The bot uses this OpenAI model every day in the full version, and run 4 decides who pays the way the bot "
        "does. The scores say nothing about any other model.",
        "",
        "## Scores",
        "",
        "| Run | Correct of 20 | " + " | ".join(f"{group} ({count})" for group, count in GROUPS.items()) + " | "
        "Failed checks | Unreadable | Begun again |",
        "|" + "---|" * 8,
    ]
    lines += [_score(run, results.get(run), material, experiment.attempts_before(run)) for run in Run]
    last = results.get(Run.RULES_THEN_OPENAI)
    lines += ["", _target(last), *_too_slow(last), "", "## All answers", ""]
    lines += [f"| {' | '.join(COLUMNS)} |", "|" + "---|" * len(COLUMNS)]
    groups = {report.reportNumber: report.group for report in material.reports}
    for run, found in results.items():
        lines += [_row(run, result, groups, answers[result.reportNumber]) for result in found]
    return "\n".join(lines) + "\n"


def score(results: Sequence[RunResult]) -> int:
    return sum(result.correct for result in results)


def _score(run: Run, results: Sequence[RunResult] | None, material: Material, before: int) -> str:
    if results is None:
        return f"| {NAMES[run]} | no score |" + " |" * 5 + f" {before} |"
    cells = [str(score(results))]
    for group in GROUPS:
        numbers = {report.reportNumber for report in material.reports if report.group == group}
        cells.append(str(score([result for result in results if result.reportNumber in numbers])))
    for because in (Because.FAILED_CHECK, Because.UNREADABLE):
        cells.append(str(sum(result.unclearBecause == because for result in results)))
    return f"| {NAMES[run]} | {' | '.join(cells)} | {before} |"


def _target(results: Sequence[RunResult] | None) -> str:
    start = f"Target: at least {TARGET} of 20 correct in run 4."
    if results is None:
        return f"{start} Run 4 has no score."
    return f"{start} It was {'reached' if score(results) >= TARGET else 'not reached'}, with {score(results)}."


def _too_slow(results: Sequence[RunResult] | None) -> list[str]:
    """The experiment waits longer than the bot, so a right answer here can be none in the bot."""
    if results is None:
        return []
    slow = sum(result.model is not None and result.seconds > FIRST_TRY for result in results)
    return [
        "",
        f"The bot waits {FIRST_TRY:.0f} seconds for its first try and {TIME_LIMIT:.0f} for both. In run 4, {slow} "
        "answers of the model took longer than the first try. The bot could have had no suggestion there.",
    ]


def _row(run: Run, result: RunResult, groups: Mapping[int, str], expected: ExpectedAnswer) -> str:
    cells = (
        NAMES[run],
        result.reportNumber,
        groups[result.reportNumber],
        result.model or "rule",
        _shown(expected.payer, expected.clauseId),
        _shown(result.payer, result.clauseId),
        result.quoteCheck,
        result.unclearBecause or "",
        {True: "yes", False: "no", None: ""}[result.expectedClauseFound],
        "yes" if result.correct else "no",
        f"{result.seconds:.1f}",
        "" if result.inputTokens is None else result.inputTokens,
        "" if result.outputTokens is None else result.outputTokens,
    )
    return f"| {' | '.join(map(str, cells))} |"


def _shown(payer: str, clause_id: str | None) -> str:
    return f"{payer}, {clause_id}" if clause_id else payer
