"""BuildingRecords: the building, the documents and the rules, and who pays by rule."""

import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from fairshare.model import Apartment, Clause, Document, Rule, RuleStatus, UnclearReason
from fairshare.record_store import DamagedData, RecordStore

ISRAEL = ZoneInfo("Asia/Jerusalem")
MIN_QUOTE = 5  # words; fewer could stand in any clause (BR7.8)


@dataclass(frozen=True)
class Citation:
    """A clause with the title of its document, ready to show."""

    clause: Clause
    title: str

    @property
    def label(self) -> str:
        return f"{self.title}, clause {self.clause.clauseNumber}"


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
        return Citation(clause, document.title)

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

    def clauses_in_force(self, received_at: datetime) -> list[Clause]:
        """All clauses that count on the day of the report, for the AI model (BR7.7)."""
        in_force = {
            (document.documentId, document.version)
            for document in self._store.find(Document)
            if _in_force(document, received_at)
        }
        clauses = [c for c in self._store.find(Clause) if (c.documentId, c.documentVersion) in in_force]
        return sorted(clauses, key=lambda clause: clause.clauseId)

    def _document_of(self, rule: Rule) -> Document:
        clause = self._store.get(Clause, clauseId=rule.clauseId)
        document = clause and self._store.get(Document, documentId=clause.documentId, version=clause.documentVersion)
        if not document:
            raise DamagedData("A rule cites a clause that does not exist.")
        return document


def _in_force(document: Document, received_at: datetime) -> bool:
    """The latest version (BR1.4), and still valid on the day of the report (BR1.3)."""
    day = received_at.astimezone(ISRAEL).date()
    return document.isLatest and (document.validUntil is None or document.validUntil >= day)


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
