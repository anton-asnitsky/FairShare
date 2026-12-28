"""Loads the invented building, documents, rules and residents, and the private links.

Everything is checked first and written afterwards. Loading again changes nothing (BR1.5).

    python -m fairshare.load /private/links.json

links.json is a list such as [{"telegramAccount": "...", "residentId": "res-04"}]. It stays on this PC.
"""

import json
import os
import sys
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from fairshare.clock import SystemClock
from fairshare.model import (
    SAFE_KEY,
    Apartment,
    Clause,
    Document,
    InvalidRecord,
    Record,
    Resident,
    Rule,
    RuleStatus,
    TelegramLink,
)
from fairshare.record_store import RecordStore, StoreError, open_record_store
from fairshare.record_store.base import decode, key_of
from fairshare.settings import SettingMissing, load_store_settings

DATA = Path(__file__).parent / "data"
FLOOR_AREAS = {**dict.fromkeys(range(1, 5), 70), **dict.fromkeys(range(5, 9), 90), 9: 120, 10: 120}
GROUND_FLOOR = {1, 2}
DOCUMENTS = {("bylaws", 2)} | {
    (name, 1) for name in ("bylaws", "lift-contract", "roof-warranty", "minutes-1", "minutes-2")
}
CHANGED_CLAUSE = "7.4"  # the only difference between the two versions of the bylaws


class LoadProblem(Exception):
    """Loading stopped. The message names the record, never an account number."""


@dataclass(frozen=True)
class BuildingData:
    apartments: list[Apartment]
    documents: list[Document]
    clauses: list[Clause]
    rules: list[Rule]
    residents: list[Resident]

    @property
    def records(self) -> list[Record]:
        return [*self.apartments, *self.documents, *self.clauses, *self.rules, *self.residents]


# --- Reading and checking ------------------------------------------------------------------------


def read_building_data(folder: Path = DATA) -> BuildingData:
    building = _read_json(folder / "building.json")
    documents, clauses = [], []
    for source in _read_json(folder / "documents.json")["documents"]:
        texts = source.pop("clauses")
        document = _make(Document, source)
        documents.append(document)
        for number, text in texts.items():
            clauses.append(
                Clause(
                    clauseId=f"{document.documentId}:{document.version}:{number}",
                    documentId=document.documentId,
                    documentVersion=document.version,
                    clauseNumber=number,
                    text=text,
                )
            )
    data = BuildingData(
        apartments=[_make(Apartment, a) for a in building["apartments"]],
        documents=documents,
        clauses=clauses,
        rules=[_make(Rule, r) for r in _read_json(folder / "rules.json")["rules"]],
        residents=[_make(Resident, r) for r in building["residents"]],
    )
    check_building_data(data)
    return data


def check_building_data(data: BuildingData) -> None:
    for record in data.records:
        for value in key_of(record).values():
            _need(bool(SAFE_KEY.fullmatch(str(value))), f"{_name(record)} has a character that is not allowed")
    for name, count in Counter(_name(record) for record in data.records).items():
        _need(count == 1, f"{name} is there twice")
    _check_apartments(data.apartments)
    _check_documents(data)
    _check_rules(data)
    numbers = {a.apartmentNumber for a in data.apartments}
    for resident in data.residents:
        _need(resident.apartmentNumber in numbers, f"{_name(resident)} has no apartment")


def _check_apartments(apartments: list[Apartment]) -> None:
    """BR1.1"""
    _need([a.apartmentNumber for a in apartments] == list(range(1, 11)), "the apartments are not 1 to 10")
    for a in apartments:
        _need(a.floorArea == FLOOR_AREAS[a.apartmentNumber], f"{_name(a)} has a wrong floor area")
        _need(a.isGroundFloor == (a.apartmentNumber in GROUND_FLOOR), f"{_name(a)} is on the wrong floor")
    upstairs = sum(a.floorArea for a in apartments if not a.isGroundFloor)
    _need(sum(a.floorArea for a in apartments) == 880 and upstairs == 740, "the floor areas do not add up")


def _check_documents(data: BuildingData) -> None:
    """BR1.2"""
    _need({(d.documentId, d.version) for d in data.documents} == DOCUMENTS, "the documents are not the expected ones")
    for document_id in {d.documentId for d in data.documents}:
        versions = [d for d in data.documents if d.documentId == document_id]
        latest = [d.version for d in versions if d.isLatest]
        _need(latest == [max(d.version for d in versions)], f"{document_id} has no clear latest version")
    bylaws = [c for c in data.clauses if c.documentId == "bylaws"]
    texts = {v: {c.clauseNumber: c.text for c in bylaws if c.documentVersion == v} for v in (1, 2)}
    for number in texts[1].keys() | texts[2].keys():
        same = texts[1].get(number) == texts[2].get(number)
        _need(same or number == CHANGED_CLAUSE, f"clause {number} of the bylaws differs between the versions")


def _check_rules(data: BuildingData) -> None:
    """BR2.1; the lists and the missing fields are checked when a Rule is made."""
    clauses = {c.clauseId for c in data.clauses}
    for rule in data.rules:
        _need(rule.clauseId in clauses, f"{_name(rule)} cites a clause that does not exist")
        _need(bool(rule.reason), f"{_name(rule)} has no reason")
    active = Counter(rule.ruleId for rule in data.rules if rule.status == RuleStatus.ACTIVE)
    for rule_id, count in active.items():
        _need(count == 1, f"rule {rule_id} has two active versions")


def read_links(path: Path, residents: list[Resident], now: datetime) -> list[TelegramLink]:
    """BR3.3. Problems name the line, not the account."""
    known = {resident.residentId for resident in residents}
    links: dict[str, TelegramLink] = {}
    source = _read_json(path)
    _need(isinstance(source, list), "the private file is not a list")
    for line, entry in enumerate(source, start=1):
        fits = isinstance(entry, dict) and set(entry) == {"telegramAccount", "residentId"}
        _need(fits, f"link {line} of the private file does not have the two expected fields")
        account, resident_id = entry["telegramAccount"], entry["residentId"]
        is_account = isinstance(account, str) and account.isascii() and account.isdigit()
        _need(is_account, f"link {line} of the private file has no account number in quotes")
        _need(resident_id in known, f"link {line} of the private file names a resident that does not exist")
        _need(account not in links, f"link {line} of the private file repeats an account")
        links[account] = TelegramLink(telegramAccount=account, residentId=resident_id, linkedAt=now)
    return list(links.values())


# --- Writing -------------------------------------------------------------------------------------


def load(store: RecordStore, data: BuildingData, links: list[TelegramLink]) -> int:
    """Writes what is missing and returns how many records that was."""
    with store.one_change():
        missing = [record for record in data.records if not _is_there(store, record)]
        for number, link in enumerate(links, start=1):
            found = store.get(TelegramLink, telegramAccount=link.telegramAccount)
            same = found is None or replace(found, linkedAt=link.linkedAt) == link
            _need(same, f"the account of link {number} already belongs to another resident")
            if found is None:
                missing.append(link)
        for record in missing:
            store.insert_once(record)
    return len(missing)


def _is_there(store: RecordStore, record: Record) -> bool:
    found = store.get(type(record), **key_of(record))
    _need(found is None or found == record, f"{_name(record)} is already there with other content")
    return found is not None


# --- Helpers -------------------------------------------------------------------------------------


def _make[R: Record](entity: type[R], source: dict[str, Any]) -> R:
    name = " ".join(str(source.get(part, "?")) for part in entity.table.key)
    unknown = set(source) - set(entity.table.columns)
    _need(not unknown, f"{entity.__name__} {name} has an unknown field")
    try:
        values = {n: tuple(v) if isinstance(v, list) else decode(entity.table.columns[n], v) for n, v in source.items()}
        return entity(**values)
    except (InvalidRecord, TypeError, ValueError) as error:
        raise LoadProblem(f"{entity.__name__} {name} is not complete or has a wrong value: {error}") from error


def _name(record: Record) -> str:
    return f"{type(record).__name__} {' '.join(str(value) for value in key_of(record).values())}"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise LoadProblem(f"the file {path.name} is missing or is not JSON") from error


def _need(holds: bool, problem: str) -> None:
    if not holds:
        raise LoadProblem(problem)


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("Usage: python -m fairshare.load LINKS_FILE")
        return 2
    try:
        data = read_building_data()
        links = read_links(Path(arguments[0]), data.residents, SystemClock().now())
        with open_record_store(load_store_settings(os.environ)) as store:
            written = load(store, data, links)
    except (LoadProblem, StoreError, SettingMissing, OSError) as error:
        print(f"Loading stopped: {error}")
        return 1
    print(f"Loading is complete: {written} new records, {len(links)} linked accounts.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
