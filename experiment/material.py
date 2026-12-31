"""What the experiment starts from: the building, the 20 reports and Anton's answers (BR15.1 to BR15.3).

The building is loaded from the files of the project into memory. There is no way from here to the real
tables, the private store, Telegram or n8n (BR15.11).
"""

import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import Any

from fairshare import texts
from fairshare.building_records import BuildingRecords
from fairshare.document_search import NEAREST
from fairshare.load import read_building_data
from fairshare.model import Clause, Fault, Payer, Place, Rule, StoreName
from fairshare.record_store import RecordStore
from fairshare.record_store.memory import MemoryStore
from fairshare.suggester import INSTRUCTIONS, task

DATA = Path(__file__).parent / "data"


class ExperimentProblem(Exception):
    """The experiment does not start, or stops. The message holds no key and no answer of a model."""


class Group(StrEnum):
    RULE = "rule"  # an active rule decides
    CLAUSE = "clause"  # only a clause decides
    NONE = "none"  # nothing helps, so "unclear" is right


GROUPS = {Group.RULE: 12, Group.CLAUSE: 5, Group.NONE: 3}


@dataclass(frozen=True)
class TestReport:
    __test__ = False  # not a test of pytest

    reportNumber: int
    text: str  # for people; the models get the place and the fault
    place: str
    fault: str
    group: str


@dataclass(frozen=True)
class ExpectedAnswer:
    reportNumber: int
    payer: str
    clauseId: str | None
    decidedOn: date


@dataclass(frozen=True)
class Material:
    building: BuildingRecords
    reports: tuple[TestReport, ...]
    clauses: Mapping[str, Clause]  # of the latest versions
    rules: tuple[Rule, ...]


def load_material(now: datetime, folder: Path = DATA) -> Material:
    data = read_building_data()
    store = RecordStore(MemoryStore(), MemoryStore(StoreName.PRIVATE))
    store.tables.prepare()
    for record in (*data.apartments, *data.documents, *data.clauses, *data.rules):
        store.insert_once(record)
    building = BuildingRecords(store)
    reports = tuple(_read(TestReport, folder / "reports.json", "reports"))
    _check_reports(reports, building, now)
    clauses = {citation.clause.clauseId: citation.clause for citation in building.latest_clauses()}
    return Material(building, reports, clauses, tuple(data.rules))


def _read[T](kind: type[T], path: Path, name: str) -> list[T]:
    try:
        return [kind(**row) for row in json.loads(path.read_text(encoding="utf-8"))[name]]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ExperimentProblem(f"The file {path.name} cannot be read ({type(error).__name__}).") from None


def _check_reports(reports: tuple[TestReport, ...], building: BuildingRecords, now: datetime) -> None:
    """BR15.1: 12, 5 and 3 reports, and the groups agree with the rules that are in force."""
    if [report.reportNumber for report in reports] != list(range(1, 21)):
        raise ExperimentProblem("The reports are not numbered 1 to 20.")
    if Counter(report.group for report in reports) != GROUPS:
        raise ExperimentProblem("There are not 12, 5 and 3 reports in the three groups.")
    if len({(report.place, report.fault) for report in reports}) != len(reports):
        raise ExperimentProblem("A place and fault appear twice.")
    for report in reports:
        if report.place not in list(Place) or report.fault not in list(Fault):
            raise ExperimentProblem(f"Report {report.reportNumber} has a place or fault that is not in the lists.")
        has_rule = isinstance(building.look_up(report.place, report.fault, now), Rule)
        if has_rule != (report.group == Group.RULE):
            raise ExperimentProblem(f"The group of report {report.reportNumber} does not agree with the rules.")


# --- The answers (BR15.3) ------------------------------------------------------------------------


def load_answers(material: Material, today: date, folder: Path = DATA) -> dict[int, ExpectedAnswer]:
    """All 20, or a message that names the reports whose answer is missing or cannot be right."""
    rows = {row.reportNumber: row for row in _read(ExpectedAnswer, folder / "answers.json", "answers")}
    missing = [number for number in range(1, 21) if number not in rows or not rows[number].payer]
    if missing:
        raise ExperimentProblem(f"These answers are missing: {', '.join(map(str, missing))}.")
    if len(rows) != 20:
        raise ExperimentProblem("There are answers for other reports than 1 to 20.")
    return {number: _checked(rows[number], material, today) for number in sorted(rows)}


def _checked(row: ExpectedAnswer, material: Material, today: date) -> ExpectedAnswer:
    name = f"The answer for report {row.reportNumber}"
    if row.payer not in list(Payer):
        raise ExperimentProblem(f"{name} has a payer that is not in the list.")
    if row.payer == Payer.UNCLEAR and row.clauseId:
        raise ExperimentProblem(f'{name} is "unclear" and names a clause.')
    if row.payer != Payer.UNCLEAR and row.clauseId not in material.clauses:
        raise ExperimentProblem(f"{name} names no clause of the latest documents.")
    try:
        decided_on = date.fromisoformat(str(row.decidedOn))
    except ValueError:
        raise ExperimentProblem(f"{name} has no day such as 2026-12-31.") from None
    if decided_on > today:
        raise ExperimentProblem(f"{name} has a day that is still to come.")
    return ExpectedAnswer(row.reportNumber, row.payer, row.clauseId or None, decided_on)


def fingerprint(material: Material, answers: Mapping[int, ExpectedAnswer], search_model: str) -> str:
    """Changes with anything that could change a score."""
    message, form = task(Place.ROOF, Fault.LEAK, [])
    parts = {
        "reports": [asdict(report) for report in material.reports],
        "clauses": {clause_id: clause.text for clause_id, clause in material.clauses.items()},
        "rules": [asdict(rule) for rule in material.rules],
        "answers": [asdict(answer) for answer in answers.values()],
        "instructions": [INSTRUCTIONS, message, form],
        "search": [search_model, NEAREST, [texts.who_pays(report.place, report.fault) for report in material.reports]],
    }
    return sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


# --- The sheet for Anton -------------------------------------------------------------------------

SHEET_START = """# Answer sheet: who pays?

For each report, decide the payer and the clause that says so. Do this before any AI model sees the reports.
Write the answers into `experiment/data/answers.json`:

- `payer`: `shared`, `privateOwner`, `covered` or `unclear`
- `clauseId`: the id of the clause, such as the ones below. Leave it `null` for `unclear`
- `decidedOn`: the day of your decision, such as `"2026-12-31"`

After the first start of the experiment the answers must not change any more.
"""


def answer_sheet(material: Material) -> str:
    """The reports and all clauses. It shows no group, no rule and no proposal for an answer."""
    lines = [SHEET_START, "## The 20 reports", "", "| No. | Report | Place | Fault |", "|---|---|---|---|"]
    for report in material.reports:
        place, fault = texts.words(report.place), texts.words(report.fault)
        lines.append(f"| {report.reportNumber} | {report.text} | {place} | {fault} |")
    lines += ["", "## The clauses of the latest documents"]
    title = None
    for citation in material.building.latest_clauses():
        if citation.title != title:
            title = citation.title
            until = f", valid until {citation.valid_until.isoformat()}" if citation.valid_until else ""
            lines += ["", f"### {title}, version {citation.clause.documentVersion}{until}", ""]
            lines += ["| Clause id | Text |", "|---|---|"]
        lines.append(f"| `{citation.clause.clauseId}` | {citation.clause.text} |")
    return "\n".join(lines) + "\n"


def as_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n"
