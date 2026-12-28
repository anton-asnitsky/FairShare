"""BuildingRecords: the building, the documents and the rules, and who pays by rule."""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from fairshare.model import Apartment, Clause, Document, Rule, RuleStatus, UnclearReason
from fairshare.record_store import DamagedData, RecordStore

ISRAEL = ZoneInfo("Asia/Jerusalem")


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
        day = received_at.astimezone(ISRAEL).date()
        fitting = []
        for rule in self._store.find(Rule, place=place, fault=fault):
            if rule.status != RuleStatus.ACTIVE:  # BR2.2
                continue
            document = self._document_of(rule)
            is_valid = document.validUntil is None or document.validUntil >= day  # BR1.3
            if document.isLatest and is_valid:  # BR1.4
                fitting.append(rule)
        if not fitting:
            return UnclearReason.NO_RULE
        if len({(rule.payer, frozenset(rule.exemptApartments)) for rule in fitting}) > 1:  # BR2.5
            return UnclearReason.CONFLICTING_RULES
        return min(fitting, key=lambda rule: rule.ruleId)

    def _document_of(self, rule: Rule) -> Document:
        clause = self._store.get(Clause, clauseId=rule.clauseId)
        document = clause and self._store.get(Document, documentId=clause.documentId, version=clause.documentVersion)
        if not document:
            raise DamagedData("A rule cites a clause that does not exist.")
        return document
