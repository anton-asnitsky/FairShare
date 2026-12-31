"""QuestionDesk: answers a question of a resident, or refuses it (workflows 22 to 25).

It only reads cases, rules and charges, and writes nothing but its Question and one message to the
writer (BR13.14). Every number and every line comes from stored records; no word of an AI model is
sent. Whoever asks is known from the sign-in alone (BR13.1). If there is no safe answer, for any
reason, the resident reads the one refusal (BR13.7).
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Protocol

from fairshare import texts
from fairshare.ai_assistant import OfferedClause, Picker
from fairshare.building_records import Citation, exact_quote
from fairshare.case_manager import CaseManager, NextStep, Parts, next_step
from fairshare.cost_splitter import split_price
from fairshare.logs import log_event, log_failure
from fairshare.model import (
    MAX_ATTEMPTS,
    Fault,
    IncomingText,
    LiftRepair,
    MessageKind,
    Payer,
    Place,
    Question,
    QuestionKind,
    QuestionResult,
    Rule,
    TextRoute,
    TextStatus,
)
from fairshare.outbox import About
from fairshare.question_checks import UnclearPrice, names_another_apartment, read_price
from fairshare.record_store import StoreError

IN_AN_HOUR, IN_A_DAY = 10, 30
SHOWN_CASES = 5

REPLIES = {
    MessageKind.ANSWER: QuestionResult.ANSWERED,
    MessageKind.QUESTION_REFUSED: QuestionResult.REFUSED,
    MessageKind.QUESTION_LIMIT: QuestionResult.OVER_LIMIT,
}
# What the model says about a repair of the lift decides between its two rules (BR13.10).
LIFT_FAULTS = {
    LiftRepair.ROUTINE: Fault.ROUTINE_LIFT_FAULT,
    LiftRepair.OUTSIDE_CONTRACT: Fault.LIFT_REPAIR_OUTSIDE_CONTRACT,
}


class QuestionSearch(Protocol):
    """The part of DocumentSearch that is needed here."""

    def nearest(self, question: str) -> Sequence[Citation] | None: ...


class QuestionDesk:
    def __init__(
        self, parts: Parts, cases: CaseManager, search: QuestionSearch | None = None, picker: Picker | None = None
    ) -> None:
        self._parts = parts
        self._store = parts.store
        self._cases = cases
        self._search = search
        self._picker = picker
        self._busy: set[str] = set()

    def is_busy(self, key: str) -> bool:
        return key in self._busy

    def answer(self, key: str, ask: bool = True) -> bool:
        """Answers one question and ends its text. False if it is being worked on right now, or if the
        AI model is needed and `ask` is False."""
        with self._store.one_change():
            text = self._question_text(key)
            if text is None:
                return True
            if key in self._busy:
                return False
            question = self._store.get(Question, messageKey=key) or self._count(text)
            if self._is_replied(key) or question.result is not None:
                self._reply(text, question, None)
                return True
            if text.answerAttempts >= MAX_ATTEMPTS:  # three rounds were cut off by a stop (BR12.11)
                self._reply(text, question, None)
                return True
            if question.kind == QuestionKind.DOCUMENT and not ask:
                return False
            text = self._store.update(replace(text, answerAttempts=text.answerAttempts + 1))
            self._busy.add(key)
        try:
            answer = self._find_answer(text, question)
            with self._store.one_change():
                now = self._question_text(key)
                if now:
                    self._reply(now, question, answer)
        finally:
            with self._store.one_change():
                self._busy.discard(key)
        return True

    def _question_text(self, key: str) -> IncomingText | None:
        text = self._store.get(IncomingText, messageKey=key)
        return text if text and (text.status, text.route) == (TextStatus.DECIDED, TextRoute.QUESTION) else None

    # --- Counting (BR13.2) -----------------------------------------------------------------------

    def _count(self, text: IncomingText) -> Question:
        """Checks the limits and saves the question in one locked step, so two at once cannot both be the last."""
        question = Question(
            messageKey=text.messageKey,
            residentId=text.residentId,
            kind=text.questionKind or QuestionKind.OTHER,
            askedAt=text.receivedAt,
        )
        if self._limit_text(question):
            question = replace(question, result=QuestionResult.OVER_LIMIT)
            self._log(question)
        return self._store.insert_once(question)

    def _limit_text(self, question: Question) -> str | None:
        """The text for the limit that is reached. Those over the limit do not count themselves."""
        others = [
            other.askedAt
            for other in self._store.find(Question, residentId=question.residentId)
            if other.result != QuestionResult.OVER_LIMIT and other.messageKey != question.messageKey
        ]
        for limit, time in ((IN_A_DAY, timedelta(hours=24)), (IN_AN_HOUR, timedelta(hours=1))):
            if sum(asked_at > question.askedAt - time for asked_at in others) >= limit:
                return texts.too_many_questions(in_a_day=limit == IN_A_DAY)
        return None

    # --- One reply (BR13.16) ---------------------------------------------------------------------

    def _is_replied(self, key: str) -> bool:
        return any(self._parts.outbox.is_prepared(kind, key) for kind in REPLIES)

    def _reply(self, text: IncomingText, question: Question, answer: str | None) -> None:
        """The message, then the result, then the end of the text; after a stop only what is missing.

        An account that is no longer signed in gets nothing.
        """
        key, account = text.messageKey, text.telegramAccount
        if not self._is_replied(key):
            if self._parts.identity.resident_of(account) != text.residentId:
                self._end(text, question, question.result or QuestionResult.REFUSED)
                return
            if question.result == QuestionResult.OVER_LIMIT:
                kind = MessageKind.QUESTION_LIMIT
                shown = self._limit_text(question) or texts.too_many_questions(in_a_day=False)
            elif answer is not None:
                kind, shown = MessageKind.ANSWER, answer
            else:
                kind, shown = MessageKind.QUESTION_REFUSED, texts.cannot_answer()
            self._parts.outbox.to_resident(kind, About(key), account, shown)
        result = next(found for kind, found in REPLIES.items() if self._parts.outbox.is_prepared(kind, key))
        self._end(text, question, result)

    def _end(self, text: IncomingText, question: Question, result: QuestionResult) -> None:
        if question.result is None:
            question = self._store.update(replace(question, result=result))
            self._log(question)
        self._store.update(text.moved(TextStatus.DONE))
        self._parts.outbox.empty(MessageKind.CHOOSE_KIND, text.messageKey)

    def _log(self, question: Question) -> None:
        """The kind and the result, and nothing else (BR13.18)."""
        log_event("question", f"{question.kind}: {question.result}")

    # --- Finding an answer (BR13.3) --------------------------------------------------------------

    def _find_answer(self, text: IncomingText, question: Question) -> str | None:
        """None means the refusal. Tables that do not answer are tried again; every other problem is refused."""
        try:
            if question.kind == QuestionKind.DOCUMENT:
                return self._from_documents(text.text or "")
            apartment = self._parts.identity.apartment_of(text.residentId)
            if question.kind == QuestionKind.OTHER or apartment is None:
                return None
            place = text.placeApartment if text.place == Place.INSIDE_APARTMENT else None
            if names_another_apartment(text.text or "", apartment, place):  # BR13.13
                return None
            with self._store.one_change():  # one state of the tables for the whole answer
                if question.kind == QuestionKind.OWN_REPORTS:
                    return self._own_reports(text.residentId, apartment)
                return self._possible_share(text, apartment)
        except StoreError:
            raise
        except Exception as error:  # noqa: BLE001  the resident gets a reply all the same
            log_failure("answer question", error)
            return None

    # --- From the documents (workflow 23) --------------------------------------------------------

    def _from_documents(self, question: str) -> str | None:
        if self._search is None or self._picker is None:
            return None
        found, now = self._search.nearest(question), self._parts.clock.now()
        if not found:
            return None
        picked = self._picker.pick(question, [_offered(citation, now) for citation in found])
        if picked is None or picked.number is None or not 1 <= picked.number <= len(found):
            return None
        clause = found[picked.number - 1].clause
        if exact_quote(clause, picked.words) is None:
            log_failure("answer question", "the copied words are not in the clause")
            return None
        # The model took seconds; the clause must still be the latest, as it stands in the tables now (BR13.4).
        latest = next((c for c in self._parts.building.latest_clauses() if c.clause == clause), None)
        return texts.document_answer(latest, now) if latest else None

    # --- Own reports (workflow 24) ---------------------------------------------------------------

    def _own_reports(self, resident_id: str, apartment: int) -> str:
        cases = self._cases.own_cases.of(resident_id)
        shown = [self._cases.own_cases.with_details(case, apartment) for case in cases[:SHOWN_CASES]]
        lines = [
            texts.own_case(own.case, own.decided, own.citation, own.share, own.all_take_part, apartment)
            for own in shown
        ]
        if len(cases) > SHOWN_CASES:
            lines.append(texts.and_more(len(cases) - SHOWN_CASES))
        for report in self._cases.own_cases.reports_without_case(resident_id):
            lines.append(texts.own_report(report.fault, next_step(report) is NextStep.WAIT_FOR_PLACE))
        return texts.own_reports(lines)

    # --- A possible share (workflow 25) ----------------------------------------------------------

    def _possible_share(self, text: IncomingText, apartment: int) -> str | None:
        try:
            price = read_price(text.text or "", text.priceWords)
        except UnclearPrice:
            return None
        if text.place == Place.UNKNOWN:
            return None
        fault = text.fault
        if text.place == Place.LIFT:
            fault = LIFT_FAULTS.get(LiftRepair(text.liftRepair or LiftRepair.NONE), Fault.UNKNOWN)
        if price is None:
            recorded = self._recorded_shares(text, fault, apartment)
            if recorded:
                return texts.recorded_shares(recorded)
        now = self._parts.clock.now()
        rule = self._rule(text.place, fault, now)
        if rule is None:
            return None
        source = self._parts.building.citation(rule.clauseId)
        if rule.payer == Payer.COVERED:
            return texts.covered_share(rule, source)
        if rule.payer == Payer.PRIVATE_OWNER:
            return texts.private_share(rule, source)
        if apartment in rule.exemptApartments:
            return texts.exempt_share(rule, source)
        areas = self._parts.building.floor_areas()
        if price is None:
            total = sum(area for number, area in areas.items() if number not in rule.exemptApartments)
            return texts.possible_part(rule, areas[apartment], total, source)
        share = split_price(price, areas, rule.exemptApartments)[apartment]
        return texts.possible_share(rule, price, share, source)

    def _recorded_shares(self, text: IncomingText, fault: str, apartment: int) -> list[tuple[int, str, str, int]]:
        """BR13.9: number, place, fault and charge of the decided cases that fit, the newest first."""
        found: list[tuple[int, str, str, int]] = []
        for case in self._cases.own_cases.of(text.residentId):
            if len(found) == SHOWN_CASES:
                break
            if case.place != text.place or fault not in (case.fault, Fault.UNKNOWN):
                continue
            own = self._cases.own_cases.with_details(case, apartment)
            if own.is_shared and own.share is not None:
                found.append((case.caseId, case.place, case.fault, own.share))
        return found

    def _rule(self, place: str, fault: str, now: datetime) -> Rule | None:
        """Exactly one rule in force, or none (BR13.10)."""
        if fault != Fault.UNKNOWN:
            found = self._parts.building.look_up(place, fault, now)
            return found if isinstance(found, Rule) else None
        return self._parts.building.single_rule_for(place, now) if place != Place.LIFT else None


def _offered(citation: Citation, now: datetime) -> OfferedClause:
    marks = [("ended", citation.has_ended(now)), ("only proposed", citation.is_only_proposed)]
    return OfferedClause(citation.title, citation.clause.text, tuple(mark for mark, applies in marks if applies))
