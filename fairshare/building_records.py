"""BuildingRecords: the building, the documents and the rules, and who pays by rule."""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fairshare.model import Apartment, Clause, Document, Rule, RuleStatus, UnclearReason
from fairshare.record_store import DamagedData, RecordStore

ISRAEL = ZoneInfo("Asia/Jerusalem")
DOCUMENTS = Path(__file__).parent / "data" / "documents.json"
# Clauses that were proposed but not decided. A file names them, so that no table changes and older backups fit.
ONLY_PROPOSED = frozenset(json.loads(DOCUMENTS.read_text(encoding="utf-8"))["onlyProposed"])
MIN_QUOTE = 5  # words; fewer could stand in any clause (BR7.8)


@dataclass(frozen=True)
class Citation:
    """A clause with the title of its document, ready to show."""

    clause: Clause
    title: str
    valid_until: date | None = None

    @property
    def label(self) -> str:
        return f"{self.title}, clause {self.clause.clauseNumber}"

    @property
    def label_with_version(self) -> str:
        """As a resident reads it in the answer to a question (BR13.5)."""
        return f"{self.title}, version {self.clause.documentVersion}, clause {self.clause.clauseNumber}"

    @property
    def is_only_proposed(self) -> bool:
        return self.clause.clauseId in ONLY_PROPOSED

    def has_ended(self, at: datetime) -> bool:
        """Its last day is before this day in Israel."""
        return not _still_valid(self.valid_until, at)


class BuildingRecords:
    def __init__(self, store: RecordStore) -> None:
        self._store = store

    def floor_areas(self) -> dict[int, int]:
        areas = {a.apartmentNumber: a.floorArea for a in self._store.find(Apartment)}
        if len(areas) != 10:
            raise DamagedData("The building does not have ten apartments; load the data first.")
        return areas

    def rule(self, rule_id: str, version: int) -> Rule:
        found = self._store.get(Rule, ruleId=rule_id, version=version)
        if found is None:
            raise DamagedData("The rule of a proposal does not exist any more.")
        return found

    def citation(self, clause_id: str) -> Citation:
        """Also for older document versions, so past cases stay readable (BR1.4)."""
        clause = self._store.get(Clause, clauseId=clause_id)
        document = clause and self._store.get(Document, documentId=clause.documentId, version=clause.documentVersion)
        if not clause or not document:
            raise DamagedData("A cited clause does not exist any more.")
        return Citation(clause, document.title, document.validUntil)

    def latest_clauses(self) -> list[Citation]:
        """The clauses of every latest document version, also of ended documents: what the index holds (BR14.1)."""
        latest = {(d.documentId, d.version): d for d in self._store.find(Document) if d.isLatest}
        found = [
            Citation(clause, document.title, document.validUntil)
            for clause in self._store.find(Clause)
            if (document := latest.get((clause.documentId, clause.documentVersion)))
        ]
        return sorted(found, key=lambda citation: citation.clause.clauseId)

    def look_up(self, place: str, fault: str, received_at: datetime) -> Rule | UnclearReason:
        """The rule that decides (BR2.3), or why there is none. No AI model is asked."""
        fitting = []
        for rule in self._store.find(Rule, place=place, fault=fault):
            if rule.status == RuleStatus.ACTIVE and _in_force(self._document_of(rule), received_at):  # BR2.2
                fitting.append(rule)
        if not fitting:
            return UnclearReason.NO_RULE
        if len({(rule.payer, frozenset(rule.exemptApartments)) for rule in fitting}) > 1:  # BR2.5
            return UnclearReason.CONFLICTING_RULES
        return min(fitting, key=lambda rule: rule.ruleId)

    def single_rule_for(self, place: str, at: datetime) -> Rule | None:
        """The rule for a question that names only a place: there must be exactly one in force (BR13.10)."""
        rules = [r for r in self._store.find(Rule, place=place) if r.status == RuleStatus.ACTIVE]
        fitting = [rule for rule in rules if _in_force(self._document_of(rule), at)]
        return fitting[0] if len(fitting) == 1 else None

    def unused_rules(self, place: str, fault: str, received_at: datetime) -> list[RuleStatus]:
        """Why a rule for this place and fault was not used: it waits for review, or is a draft (BR7.11).

        Empty if an active rule fits, and for older versions of a rule.
        """
        if self.look_up(place, fault, received_at) is not UnclearReason.NO_RULE:
            return []
        rules = self._store.find(Rule)
        newest = {rule.ruleId: rule for rule in sorted(rules, key=lambda rule: rule.version)}
        found = {rule.status for rule in newest.values() if (rule.place, rule.fault) == (place, fault)}
        return [status for status in (RuleStatus.NEEDS_REVIEW, RuleStatus.DRAFT) if status in found]

    def _document_of(self, rule: Rule) -> Document:
        clause = self._store.get(Clause, clauseId=rule.clauseId)
        document = clause and self._store.get(Document, documentId=clause.documentId, version=clause.documentVersion)
        if not document:
            raise DamagedData("A rule cites a clause that does not exist.")
        return document


def _in_force(document: Document, received_at: datetime) -> bool:
    """The latest version (BR1.4), and still valid on the day of the report (BR1.3)."""
    return document.isLatest and _still_valid(document.validUntil, received_at)


def _still_valid(last_day: date | None, at: datetime) -> bool:
    return last_day is None or last_day >= at.astimezone(ISRAEL).date()


def exact_quote(clause: Clause, quote: object) -> str | None:
    """The quote as it stands in the clause, or None if it is not there word for word (BR7.8).

    Only the spacing may differ. A quote cannot begin or end inside a word, which could turn its meaning.
    """
    words = quote.split() if isinstance(quote, str) else []
    if sum(any(sign.isalnum() for sign in word) for word in words) < MIN_QUOTE:
        return None
    pattern = r"\s+".join(re.escape(word) for word in words)
    found = re.search(rf"(?<![\w'’-]){pattern}(?![\w'’-])", clause.text)
    return found[0] if found else None
