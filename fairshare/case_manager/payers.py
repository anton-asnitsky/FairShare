"""Who pays: by rule, by a suggestion, by the committee head's choice, or unclear (workflow 18)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from fairshare import texts
from fairshare.building_records import BuildingRecords
from fairshare.model import (
    Emergency,
    Fault,
    Payer,
    Place,
    ProposalSource,
    ReadingResult,
    Report,
    Rule,
    UnclearReason,
)


@dataclass(frozen=True)
class Question:
    """For which place and fault, on the day of the report that opened the case."""

    place: str
    place_apartment: int | None
    fault: str
    received_at: datetime


@dataclass(frozen=True)
class Finding:
    """What a proposal says about the payer. The names are those of Proposal."""

    payer: str
    reason: str
    source: str = ProposalSource.NONE
    responsibleApartment: int | None = None
    unclearReason: str | None = None
    ruleId: str | None = None
    ruleVersion: int | None = None
    clauseId: str | None = None
    quote: str | None = None


class Suggester(Protocol):
    """Asks the larger AI model and checks its answer (BR7.6 to BR7.9). Takes seconds, so it is never
    called while other changes wait, and it never raises: without a usable answer it is unclear."""

    def suggest(self, place: str, fault: str, received_at: datetime) -> Finding: ...


def unclear(reason: UnclearReason) -> Finding:
    return Finding(Payer.UNCLEAR, texts.UNCLEAR_REASONS[reason], unclearReason=reason)


def unclear_from_the_start(origin: Report | Emergency, question: Question) -> Finding | None:
    """Why nobody can be found for the first proposal of a case (BR4.6, BR7.2)."""
    result = origin.readingResult if isinstance(origin, Report) else ReadingResult.READ
    if result == ReadingResult.UNAVAILABLE:
        return unclear(UnclearReason.MODEL_UNAVAILABLE)
    if result == ReadingResult.NOT_A_FAULT:
        return unclear(UnclearReason.NOT_A_FAULT)
    if question.place == Place.UNKNOWN or question.fault == Fault.UNKNOWN:
        return unclear(UnclearReason.PLACE_OR_FAULT_UNKNOWN)
    return None


class PayerFinder:
    def __init__(self, building: BuildingRecords, suggester: Suggester | None) -> None:
        self._building = building
        self._suggester = suggester

    def at_once(self, question: Question, may_ask: bool) -> Finding | None:
        """By rule, or why not. None: only the AI model can still say more, so `ask` it."""
        found = self._building.look_up(question.place, question.fault, question.received_at)
        if isinstance(found, Rule):
            return self._by_rule(found, question)
        inside_leak = question.place == Place.INSIDE_APARTMENT and question.fault == Fault.LEAK  # BR7.6
        if found is not UnclearReason.NO_RULE or inside_leak or self._suggester is None:
            return unclear(found)
        return None if may_ask else unclear(UnclearReason.SUGGESTION_UNAVAILABLE)

    def ask(self, question: Question) -> Finding:
        """Workflow 18, steps 5 to 7. Never call it while holding back other changes."""
        if self._suggester is None:
            return unclear(UnclearReason.NO_RULE)
        return self._suggester.suggest(question.place, question.fault, question.received_at)

    def chosen(self, question: Question, payer: str, apartment: int | None, reason: str) -> Finding:
        """BR8.18: the choice of the committee head, or the rule again if it says the same."""
        found = self._building.look_up(question.place, question.fault, question.received_at)
        if isinstance(found, Rule):
            by_rule = self._by_rule(found, question)
            if (by_rule.payer, by_rule.responsibleApartment) == (payer, apartment):
                return by_rule
        return Finding(payer, reason, responsibleApartment=apartment)

    def _by_rule(self, rule: Rule, question: Question) -> Finding:
        """BR7.1; a copy, so later versions never change it (BR2.4)."""
        return Finding(
            payer=rule.payer,
            reason=rule.reason,
            source=ProposalSource.RULE,
            responsibleApartment=question.place_apartment if rule.payer == Payer.PRIVATE_OWNER else None,
            ruleId=rule.ruleId,
            ruleVersion=rule.version,
            clauseId=rule.clauseId,
            quote=self._building.citation(rule.clauseId).clause.text,
        )
