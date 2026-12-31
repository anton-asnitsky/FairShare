"""The experiment: how well do rules and AI models find who pays? (docs/running-fairshare.md)

python -m experiment sheet    prints the reports and clauses for deciding the right answers
python -m experiment check    checks the files; asks no model and needs no key
python -m experiment start    the searches, a trial, and every run that is not finished; costs money
"""

import os
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

from experiment.material import ExperimentProblem, answer_sheet, load_answers, load_material
from experiment.models import LocalAnswers, OpenAiModel
from experiment.report import results_page
from experiment.runs import Budget, Experiment, Names, PaidModel, Run, save
from experiment.settings import load_experiment_settings
from fairshare.building_records import ISRAEL
from fairshare.clock import SystemClock
from fairshare.document_search import DocumentSearch
from fairshare.local_model import LocalModel
from fairshare.logs import start_logging
from fairshare.settings import SettingMissing

RESULTS = Path(__file__).parent / "results"


def start(env: Mapping[str, str], now: datetime, results: Path = RESULTS) -> int:
    settings = load_experiment_settings(env)
    material = load_material(now)
    answers = load_answers(material, now.astimezone(ISRAEL).date())
    budget = Budget(results / "spending.json", settings.prices)
    search = DocumentSearch(material.building, LocalModel(settings.search.ollama_url, settings.search.model))
    experiment = Experiment(
        material,
        answers,
        search,
        LocalAnswers(LocalModel(settings.search.ollama_url, settings.local_model)),
        PaidModel(OpenAiModel(settings.openai_key, settings.openai_model), budget),
        Names(settings.search.model, settings.local_model, settings.openai_model),
        results,
        now,
        check_cost=budget.check_enough,
    )
    try:
        finished = experiment.carry_out()
    finally:
        page = results_page(experiment, material, answers, budget.spent)
        save(experiment.folder / "results.md", page)
    print(f"{len(finished)} of {len(Run)} runs have a score. The table is in {experiment.folder.name}/results.md.")
    return 0 if len(finished) == len(Run) else 1


def main(arguments: Sequence[str]) -> int:
    now = SystemClock().now()
    try:
        match arguments:
            case ["sheet"]:
                print(answer_sheet(load_material(now)), end="")
            case ["check"]:
                load_answers(load_material(now), now.astimezone(ISRAEL).date())
                print("The 20 reports and the 20 answers can be used.")
            case ["start"]:
                start_logging()
                return start(os.environ, now)
            case _:
                print("Use one of: sheet, check, start.")
                return 2
    except (ExperimentProblem, SettingMissing) as problem:
        print(f"The experiment stopped. {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
