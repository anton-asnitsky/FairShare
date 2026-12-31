"""Loads the invented building, documents, rules and residents, and the private links and addresses.

Everything is checked first and written afterwards. Loading again changes nothing (BR1.5).

    python -m fairshare.load /private/links.json

links.json is a list such as [{"telegramAccount": "...", "residentId": "res-04"}]. The residents'
addresses are in the file that FAIRSHARE_ADDRESSES_FILE names, a list such as
[{"residentId": "res-04", "address": "..."}]; only their fingerprints are saved (BR3.10). Both
files stay on this PC.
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
from fairshare.identity import Fingerprints, read_address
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
from fairshare.settings import AddressSettings, SettingMissing, load_address_settings, load_store_settings

DATA = Path(__file__).parent / "data"
FLOOR_AREAS = {**dict.fromkeys(range(1, 5), 70), **dict.fromkeys(range(5, 9), 90), 9: 120, 10: 120}
GROUND_FLOOR = {1, 2}
DOCUMENTS = {("bylaws", 2)} | {
    (name, 1) for name in ("bylaws", "lift-contract", "roof-warranty", "minutes-1", "minutes-2", "house")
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
    content = _read_json(folder / "documents.json")
    for source in content["documents"]:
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
    _check_only_proposed(clauses, content["onlyProposed"])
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
    taken = set()
    for resident in data.residents:
        _need(resident.apartmentNumber in numbers, f"{_name(resident)} has no apartment")
        _need(resident.apartmentNumber not in taken, f"{_name(resident)} has the apartment of another resident")
        taken.add(resident.apartmentNumber)


def _check_apartments(apartments: list[Apartment]) -> None:
    """BR1.1"""
    _need([a.apartmentNumber for a in apartments] == list(range(1, 11)), "the apartments are not 1 to 10")
    for a in apartments:
        _need(a.floorArea == FLOOR_AREAS[a.apartmentNumber], f"{_name(a)} has a wrong floor area")
        _need(a.isGroundFloor == (a.apartmentNumber in GROUND_FLOOR), f"{_name(a)} is on the wrong floor")
    upstairs = sum(a.floorArea for a in apartments if not a.isGroundFloor)
    _need(sum(a.floorArea for a in apartments) == 880 and upstairs == 740, "the floor areas do not add up")


def _check_documents(data: BuildingData) -> None:
    """BR1.2, and the "House rules", which have no rule (BR15.2)"""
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


def _check_only_proposed(clauses: list[Clause], named: list[str]) -> None:
    """Each clause that speaks of a proposal is in the list that keeps it from suggesting a payer (BR14.5)."""
    proposed = {clause.clauseId for clause in clauses if "proposed" in clause.text.lower()}
    for clause_id in sorted(proposed.symmetric_difference(named)):
        _need(False, f"Clause {clause_id} and the list of clauses that were only proposed do not fit")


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


def read_addresses(settings: AddressSettings, residents: list[Resident]) -> dict[str, str]:
    """BR3.10: the fingerprint for each resident in the file. Problems name the resident, not the address."""
    known, fingerprints = {resident.residentId for resident in residents}, Fingerprints(settings.fingerprint_key)
    found: dict[str, str] = {}
    source = _read_json(settings.file)
    _need(isinstance(source, list), "the file of addresses is not a list")
    for line, entry in enumerate(source, start=1):
        fits = isinstance(entry, dict) and set(entry) == {"residentId", "address"}
        _need(fits, f"line {line} of the file of addresses does not have the two expected fields")
        resident_id, text = entry["residentId"], entry["address"]
        is_known = isinstance(resident_id, str) and resident_id in known
        _need(is_known, f"line {line} of the file of addresses names a resident that does not exist")
        _need(resident_id not in found, f"{resident_id} is there twice in the file of addresses")
        # Gmail gets only plain addresses, so another one could never receive a code.
        address = read_address(text) if isinstance(text, str) and text.isascii() else None
        _need(address is not None, f"the address of {resident_id} is not one that can be used to sign in")
        found[resident_id] = fingerprints.of_address(address or "")
    return found


# --- Writing -------------------------------------------------------------------------------------


def load(
    store: RecordStore, data: BuildingData, links: list[TelegramLink], addresses: dict[str, str] | None = None
) -> int:
    """Writes what is missing or has a new address, and returns how many records that was."""
    with store.one_change():
        residents = _with_addresses(store, data.residents, addresses or {})
        missing = [record for record in data.records if not _is_there(store, record)]
        for number, link in enumerate(links, start=1):
            found = store.get(TelegramLink, telegramAccount=link.telegramAccount)
            same = found is None or replace(found, linkedAt=link.linkedAt) == link
            _need(same, f"the account of link {number} already belongs to another resident")
            if found is None:
                missing.append(link)
        for record in missing:
            store.insert_once(record)
        before = store.writes
        for resident in residents:
            store.update(resident)  # changes only a resident whose address is new
        return len(missing) + store.writes - before


def _with_addresses(store: RecordStore, residents: list[Resident], addresses: dict[str, str]) -> list[Resident]:
    """The residents with the fingerprints of the file. Who is not in the file keeps the present one."""
    result, owners = [], {}
    for resident in residents:
        present = store.get(Resident, residentId=resident.residentId) or resident
        fingerprint = addresses.get(resident.residentId, present.emailFingerprint)
        if fingerprint is not None:
            other = owners.setdefault(fingerprint, resident.residentId)
            _need(other == resident.residentId, f"{resident.residentId} has the same address as {other}")
        result.append(replace(resident, emailFingerprint=fingerprint))
    return result


def _is_there(store: RecordStore, record: Record) -> bool:
    found = store.get(type(record), **key_of(record))
    if isinstance(found, Resident) and isinstance(record, Resident):
        # The address comes from a private file of its own, so it is no difference here (BR3.10).
        found = replace(found, emailFingerprint=record.emailFingerprint)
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
        has_file = bool(os.environ.get("FAIRSHARE_ADDRESSES_FILE", "").strip())
        addresses = read_addresses(load_address_settings(os.environ), data.residents) if has_file else {}
        with open_record_store(load_store_settings(os.environ)) as store:
            written = load(store, data, links, addresses)
    except (LoadProblem, StoreError, SettingMissing, OSError) as error:
        print(f"Loading stopped: {error}")
        return 1
    if not has_file:
        print("FAIRSHARE_ADDRESSES_FILE is not set, so no addresses were loaded.")
    print(
        f"Loading is complete: {written} new or changed records, {len(links)} linked accounts, "
        f"{len(addresses)} addresses."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
