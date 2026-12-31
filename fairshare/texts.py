"""All texts that the service sends, in English (BR4.9). They are plain: the flows escape them.

Every text starts with its reader (BR8.8). Report text is data: it is shown as it was sent, with
invisible breaks so that Telegram makes no links or commands of it (BR4.10).
"""

import re
from collections.abc import Collection, Sequence
from datetime import date, datetime

from fairshare.building_records import Citation
from fairshare.cost_splitter import LineProblem, format_money
from fairshare.model import (
    MAX_REASON,
    AiProblem,
    AnswerMeaning,
    Audience,
    ButtonAction,
    Case,
    CaseState,
    Emergency,
    Fault,
    NoticeWarning,
    Payer,
    Place,
    Proposal,
    ProposalSource,
    Report,
    Rule,
    RuleStatus,
    Split,
    SplitStatus,
    UnclearReason,
    number_of,
)
from fairshare.settings import AiProvider

LIMIT = 4000  # Telegram allows 4096 UTF-16 units
SHORTENED = " ... (shortened)"
BREAK = "\u200b"
TURNS_TEXT = re.compile("[\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069]")  # signs that change the direction of text

HEADERS = {
    Audience.RESIDENT: "To the resident",
    Audience.COMMITTEE_HEAD: "To the committee head",
}

UNCLEAR_REASONS = {
    UnclearReason.NO_RULE: "No active rule fits this place and fault.",
    UnclearReason.CONFLICTING_RULES: "The rules disagree about who pays.",
    UnclearReason.PLACE_OR_FAULT_UNKNOWN: "The place or the fault is not known.",
    UnclearReason.NOT_A_FAULT: "The text does not describe a fault.",
    UnclearReason.MODEL_UNAVAILABLE: "The text could not be read.",
    UnclearReason.NO_DOCUMENT: "No rule fits, and no document covers this fault.",
    UnclearReason.SUGGESTION_REJECTED: "No rule fits, and the suggestion could not be checked.",
    UnclearReason.SUGGESTION_UNAVAILABLE: "No rule fits, and the model was not available.",
}

# Our own words, for a checked suggestion whose reason cannot be shown.
SUGGESTION_REASON = "No rule fits. The AI model found this clause, which may say who pays."
NOTHING_DECIDED = "Nothing is decided until you choose."

UNUSED_RULES = {  # BR7.11
    RuleStatus.NEEDS_REVIEW: "A rule for this fault is waiting for review and was not used.",
    RuleStatus.DRAFT: "A rule for this fault is only a draft and was not used.",
}

PAYERS = {
    Payer.SHARED: "shared by the apartments",
    Payer.PRIVATE_OWNER: "the owner of the apartment where it started",
    Payer.COVERED: "covered by a contract or warranty",
    Payer.UNCLEAR: "unclear",
}

SOURCES = {
    ProposalSource.AI_SUGGESTION: "Source: AI suggestion, not a rule. Please check the clause.",
    ProposalSource.NONE: "Source: none, no rule applies",
}
YOUR_CHOICE = "Source: your choice"
ALL_TAKE_PART = (
    "All ten apartments take part. If the clause says otherwise, change the shares after entering the price."
)

KEEP = "keep"  # the choice of a button that leaves the present value
BUTTONS_IN_A_ROW = 3

Buttons = tuple[tuple[tuple[str, str], ...], ...]


# --- Helpers -------------------------------------------------------------------------------------


def _to(audience: Audience, *lines: str) -> str:
    return "\n".join((HEADERS[audience], *lines))


def words(value: str) -> str:
    """insideApartment becomes "inside apartment"."""
    return re.sub(r"(?<=[a-z])([A-Z])", lambda m: f" {m[1].lower()}", value)


# How a place and a fault are named in a question for the search (BR14.4).
FAULTS_IN_A_QUESTION = {
    Fault.LEAK: "a leak",
    Fault.BURST_PIPE: "a burst pipe",
    Fault.BLOCKED_DRAIN: "a blocked drain",
    Fault.BROKEN_LIGHT: "a broken light",
    Fault.BROKEN_DOOR_OR_GATE: "a broken door or gate",
    Fault.WALL_CRACK: "a crack in the wall",
    Fault.ROUTINE_LIFT_FAULT: "a routine fault of the lift",
    Fault.LIFT_REPAIR_OUTSIDE_CONTRACT: "a lift repair that the service contract does not cover",
    Fault.PESTS: "pests",
    Fault.NOISE: "noise",
}
PLACES_IN_A_QUESTION = {
    Place.ROOF: " in the roof",
    Place.LOBBY: " in the lobby",
    Place.STAIRWELL: " in the stairwell",
    Place.LIFT: " in the lift",
    Place.PARKING: " in the parking area",
    Place.GARDEN: " in the garden",
    Place.OUTSIDE_WALLS: " in the outside walls",
    Place.MAIN_PIPES: " in the main pipes",
    Place.INSIDE_APARTMENT: " inside an apartment",
}


def who_pays(place: str, fault: str) -> str:
    """Such as "Who pays for a broken light in the garden?". Made from the lists, never from a resident's words."""
    what = FAULTS_IN_A_QUESTION.get(Fault(fault), "a repair")
    is_named = place == Place.LIFT and fault in (Fault.ROUTINE_LIFT_FAULT, Fault.LIFT_REPAIR_OUTSIDE_CONTRACT)
    return f"Who pays for {what}{'' if is_named else PLACES_IN_A_QUESTION.get(Place(place), '')}?"


def place(value: str, apartment: int | None) -> str:
    return f"inside apartment {apartment}" if value == Place.INSIDE_APARTMENT else words(value)


def payer(value: str, apartment: int | None = None) -> str:
    return f"the owner of apartment {apartment}" if value == Payer.PRIVATE_OWNER else PAYERS[Payer(value)]


def changed(what: str, old: str, new: str) -> str:
    return f"{what}: {old}, now {new}"


def other_case(case_id: int) -> str:
    return f"case {case_id}"


def as_data(text: str) -> str:
    """The text without links, commands or names that Telegram would make clickable."""
    text = re.sub(r"(?<=\w)([.:@])(?=[\w/])", rf"\1{BREAK}", text)
    return re.sub(r"(?<!\w)([/@#$])(?=\w)", rf"\1{BREAK}", text)


def reported_words(text: str) -> str:
    """A resident's text in one line, inside our quotation marks. With line breaks it could imitate our own lines."""
    text = " ".join(TURNS_TEXT.sub("", text).split())
    return as_data(re.sub('["\u201c\u201d\u201e\u201f\u00ab\u00bb]', "'", text))


def units(text: str) -> int:
    """The length as Telegram counts it."""
    return len(text.encode("utf-16-le")) // 2


def shorten(text: str, room: int) -> str:
    if units(text) <= room:
        return text
    cut = text.encode("utf-16-le")[: max(0, room - units(SHORTENED)) * 2]
    return cut.decode("utf-16-le", errors="ignore") + SHORTENED


def button(
    label: str, action: ButtonAction, case_id: int, number: int | None = None, choice: str | int | None = None
) -> tuple[str, str]:
    return (label, ":".join(str(part) for part in (action, case_id, number, choice) if part is not None))


def _in_rows(buttons: Sequence[tuple[str, str]]) -> Buttons:
    """Rows of up to three, as the flows send them (E5)."""
    return tuple(tuple(buttons[at : at + BUTTONS_IN_A_ROW]) for at in range(0, len(buttons), BUTTONS_IN_A_ROW))


# --- To a resident -------------------------------------------------------------------------------


def ask_place() -> str:
    return _to(
        Audience.RESIDENT,
        "Where is it? Please write the place of the fault, for example: the roof, the lobby, or my apartment.",
        "Please answer within 30 minutes.",
    )


def choose_kind(message_key: str, text: str) -> tuple[str, Buttons]:
    """An unsure text (BR12.5). It is shortened in this message only."""
    before, after = _to(Audience.RESIDENT, "Is this a question or a fault report?", '"'), '"'
    shown = shorten(reported_words(text), LIMIT - units(before) - units(after))
    buttons = (("Question", f"{ButtonAction.QUESTION}:{message_key}"), ("Fault", f"{ButtonAction.FAULT}:{message_key}"))
    return before + shown + after, (buttons,)


# Answers to questions (BR13.5 to BR13.7). Every word is fixed, or comes from the stored records.


NOT_LEGAL_ADVICE = (
    "This is what the document says. It is not legal advice. To report a fault, write what is broken and where."
)


def cannot_answer() -> str:
    """For every reason the same, and without saying why (BR13.7)."""
    return _to(Audience.RESIDENT, "I cannot answer this, ask the committee")


def too_many_questions(in_a_day: bool) -> str:
    if in_a_day:
        first = "You have asked 30 questions in the last 24 hours. Please try again tomorrow."
    else:
        first = "You have asked 10 questions in the last hour. Please try again later."
    return _to(Audience.RESIDENT, f"{first} You can still report a fault.")


def document_answer(citation: Citation, now: datetime) -> str:
    """The whole stored clause (BR13.5), and whether it ended or was only proposed (BR13.6)."""
    lines = [f"{citation.label_with_version}:", f'"{citation.clause.text}"']
    if citation.valid_until and citation.has_ended(now):
        day = citation.valid_until
        lines.append(f"This document ended on {day.day} {day:%B} {day.year}.")
    if citation.is_only_proposed:
        lines.append("This was only proposed. It was not decided.")
    return _to(Audience.RESIDENT, *lines, NOT_LEGAL_ADVICE)


# Own reports (workflow 24). No number of another apartment is ever in them (BR13.8).


def own_reports(lines: Sequence[str]) -> str:
    return _to(Audience.RESIDENT, *(["Your reports:", *lines] if lines else ["You have no reports."]))


def and_more(count: int) -> str:
    return f"and {count} more"


def own_report(fault: str, waits_for_place: bool) -> str:
    """A report without a case."""
    name = "A report" if fault == Fault.UNKNOWN else words(fault).capitalize()
    return f"{name}: {'waiting for your answer: where is it?' if waits_for_place else 'being handled.'}"


def own_case(
    case: Case,
    decided: Proposal | None,
    citation: Citation | None,
    share: int | None,
    all_take_part: bool,
    apartment: int,
) -> str:
    """One case in one line. `decided` is missing until the committee has decided (BR13.8)."""
    start = f"Case {case.caseId}: {_own_place(case, apartment)}, {words(case.fault)}."
    if case.state == CaseState.REJECTED:
        return f"{start} Closed without a decision."
    if case.state == CaseState.WAITING_FOR_PRICE:
        return f"{start} Waiting for the price."
    if decided is None:
        return f"{start} Waiting for a decision."
    state = "Closed" if case.state == CaseState.CLOSED else "Decided"
    if decided.source == ProposalSource.NONE:
        state = "Closed. Decided by the committee" if state == "Closed" else "Decided by the committee"
    end = _own_part(decided, share, apartment)
    return f"{start} {state}: {_who_pays(decided, citation, all_take_part, apartment)}{end and f' {end}'}"


def _who_pays(decided: Proposal, citation: Citation | None, all_take_part: bool, apartment: int | None) -> str:
    """The payer and the clause (BR13.8). Without an apartment it is for everyone, and names nobody's (BR17.5)."""
    if decided.payer == Payer.SHARED:
        payer_ = f"the cost is shared by {'all apartments' if all_take_part else 'the apartments that take part'}"
    elif decided.payer == Payer.COVERED:
        payer_ = "covered by a contract or warranty"
    elif apartment is not None and decided.responsibleApartment == apartment:
        payer_ = "paid by you"
    else:
        payer_ = "paid by the owner of the apartment where the fault started"
    return f"{payer_}{f' ({citation.label_with_version})' if citation else ''}."


def _own_part(decided: Proposal, share: int | None, apartment: int) -> str:
    """What the decision means for the reader's own apartment (BR13.8)."""
    if decided.payer == Payer.SHARED:
        return f"Your share: {format_money(share)}." if share is not None else ""
    if decided.payer == Payer.COVERED:
        return "No share is charged."
    return "" if decided.responsibleApartment == apartment else "No share is charged to the others."


def _own_place(case: Case, apartment: int) -> str:
    if case.place != Place.INSIDE_APARTMENT:
        return words(case.place)
    return "inside your apartment" if case.placeApartment == apartment else "inside an apartment"


# A possible share (workflow 25). It is never a decision, and shows the own apartment only (BR13.12).
REPAIRS = {
    Place.ROOF: "roof repair",
    Place.LOBBY: "repair in the lobby",
    Place.STAIRWELL: "repair in the stairwell",
    Place.LIFT: "lift repair",
    Place.PARKING: "repair in the parking area",
    Place.GARDEN: "repair in the garden",
    Place.OUTSIDE_WALLS: "repair of the outside walls",
    Place.MAIN_PIPES: "repair of the main pipes",
    Place.INSIDE_APARTMENT: "repair inside an apartment",
}
NOT_DECIDED = "This is not decided."
OUTSIDE_CONTRACT = ", if the contract does not cover the repair"


def recorded_shares(cases: Sequence[tuple[int, str, str, int]]) -> str:
    """BR13.9: what was confirmed, also when the shares were changed by hand."""
    lines = [
        f"Case {number} ({words(where)}, {words(fault)}): your recorded share is {format_money(share)}."
        for number, where, fault, share in cases
    ]
    return _to(Audience.RESIDENT, *lines)


def possible_share(rule: Rule, price: int, share: int, source: Citation) -> str:
    return _by_rule(
        f"If the {REPAIRS[Place(rule.place)]} costs {format_money(price)}, "
        f"your share would be {format_money(share)}{_condition(rule)}. {NOT_DECIDED}",
        rule,
        source,
    )


def possible_part(rule: Rule, area: int, total: int, source: Citation) -> str:
    """Without a price: the part, not an amount."""
    return _by_rule(
        f"The cost of a {REPAIRS[Place(rule.place)]} would be shared by floor area{_condition(rule)}. "
        f"Your part is {area} of {total} m². {NOT_DECIDED}",
        rule,
        source,
    )


def exempt_share(rule: Rule, source: Citation) -> str:
    reason = (rule.exemptionReason or "").rstrip(".")
    return _by_rule(f"Your share would be {format_money(0)}. {reason}. {NOT_DECIDED}", rule, source)


def covered_share(rule: Rule, source: Citation) -> str:
    return _by_rule("The contract covers this. No share is charged.", rule, source)


def private_share(rule: Rule, source: Citation) -> str:
    return _by_rule(
        "The owner of the apartment where the fault started pays. No share is charged to the others. " + NOT_DECIDED,
        rule,
        source,
    )


def _condition(rule: Rule) -> str:
    return OUTSIDE_CONTRACT if rule.fault == Fault.LIFT_REPAIR_OUTSIDE_CONTRACT else ""


def _by_rule(text: str, rule: Rule, source: Citation) -> str:
    """Names the place and the fault of the rule, so that the resident sees if it is about something else."""
    where = "inside an apartment" if rule.place == Place.INSIDE_APARTMENT else words(rule.place)
    used = f"Rule used: {where}, {words(rule.fault)}."
    return _to(Audience.RESIDENT, f"{text} {used} Source: {source.label_with_version}.")


# Fixed texts of the sign-in. None of them shows whether an address is known (BR3.4 to BR3.8).


def not_registered() -> str:
    return _to(Audience.RESIDENT, "You are not signed in. Please send your email address.")


def code_sent() -> str:
    return _to(
        Audience.RESIDENT,
        "If this address is registered, a code was sent.",
        "Please type its 6 digits here within 10 minutes.",
    )


def too_many_codes() -> str:
    return _to(Audience.RESIDENT, "Too many tries. Please send your email address again later.")


def wrong_code() -> str:
    return _to(Audience.RESIDENT, "This code is wrong or no longer valid. Send your email address to get a new one.")


def signed_in() -> str:
    return _to(Audience.RESIDENT, "You are signed in. To report a fault, write what is broken and where.")


def decision(
    case: Case, proposal: Proposal, citation: Citation | None, share: int | None, shares_by_hand: bool = False
) -> str:
    """Only the reader's own share; no names, numbers of apartments or report texts (BR10.4). A payer
    or shares chosen by hand are named as such, but never with the typed reason (BR10.6)."""
    inside = case.place == Place.INSIDE_APARTMENT
    lines = [
        "The committee decided about the fault that you reported.",
        f"Place: {'inside an apartment' if inside else words(case.place)}",
        f"Fault: {words(case.fault)}",
    ]
    by_hand = proposal.source == ProposalSource.NONE
    if proposal.payer == Payer.SHARED:
        how = "" if shares_by_hand else " by floor area"
        lines.append(f"{'The committee decided that' if by_hand else 'Decision:'} the cost is shared{how}.")
    elif proposal.payer == Payer.COVERED:
        covered = "is covered by a contract or warranty."
        lines.append(f"The committee decided that the cost {covered}" if by_hand else f"Decision: the repair {covered}")
    elif by_hand:
        lines.append(
            "The committee decided that the cost is paid by the owner of the apartment where the fault started."
        )
    else:
        lines.append("Decision: the owner of the apartment where the fault started is responsible.")
    if shares_by_hand:
        lines.append("The committee set the shares.")
    if citation:
        lines.append(f'{citation.label}: "{proposal.quote}"')
    lines.append("No share is charged." if share is None else f"Your share: {format_money(share)}")
    return _to(Audience.RESIDENT, *lines)


def closing(
    case: Case, decided: Proposal, citation: Citation | None, share: int | None, all_take_part: bool, apartment: int
) -> str:
    """BR18.3, in the words of BR13.8. It does not say that anything is repaired."""
    label = "Decided by the committee" if decided.source == ProposalSource.NONE else "Decided"
    lines = [
        f"Case {case.caseId} is closed: {_own_place(case, apartment)}, {words(case.fault)}.",
        f"{label}: {_who_pays(decided, citation, all_take_part, apartment)}",
    ]
    own_part = _own_part(decided, share, apartment)
    return _to(Audience.RESIDENT, *lines, *([own_part] if own_part else []))


# Notices (BR17.5, BR17.9). What is made here is saved, and residents get exactly that.


def notice(words_: str, decision_line: str | None = None) -> str:
    """The whole message to residents: two fixed lines, the words, and who pays if that is decided."""
    lines = ["Notice from the building committee", words_, *([decision_line] if decision_line else [])]
    return _to(Audience.RESIDENT, *lines)


def notice_decision(decided: Proposal, citation: Citation | None, all_take_part: bool) -> str:
    """One line for everyone, without a share and without an apartment (BR17.5)."""
    label = "Decided by the committee" if decided.source == ProposalSource.NONE else "Decision"
    return f"{label}: {_who_pays(decided, citation, all_take_part, None)}"


# --- To the committee head -----------------------------------------------------------------------


def _draft_notice(case_id: int) -> tuple[tuple[str, str], ...]:
    """The button on every message about an open case (BR17.2). It names only the case."""
    return (button("Draft a notice", ButtonAction.NOTICE, case_id),)


def proposal_message(
    case: Case, origin: Report | Emergency, proposal: Proposal, citation: Citation | None, notes: Sequence[str] = ()
) -> tuple[str, Buttons]:
    """Everything needed to decide (BR8.1). Only the report texts are shortened if it is too long."""
    reported = _reported(origin)
    empty = [(label, "") for label, _ in reported]
    room = LIMIT - units(_proposal_text(case, empty, proposal, citation, notes))
    reported = _shortened(reported, room)
    text = _proposal_text(case, reported, proposal, citation, notes)
    number = number_of(proposal.proposalId)
    buttons = [
        button("Correct", ButtonAction.CORRECT, case.caseId, number),
        button("Reject", ButtonAction.REJECT, case.caseId, number),
    ]
    if proposal.payer != Payer.UNCLEAR:  # BR8.2, now BR8.13
        buttons.insert(0, button("Approve", ButtonAction.APPROVE, case.caseId, number))
    return text, (tuple(buttons), _draft_notice(case.caseId))


def _reported(origin: Report | Emergency) -> list[tuple[str, str]]:
    """What was written, with its label."""
    if isinstance(origin, Emergency):
        return [("Emergency message", reported_words(origin.text))]
    texts = [("Report", reported_words(origin.text))]
    if origin.placeAnswer is not None and origin.answerMeaning != AnswerMeaning.NEW_REPORT:
        texts.append(('Answer to "Where is it?"', reported_words(origin.placeAnswer)))
    return texts


def _shortened(reported: list[tuple[str, str]], room: int) -> list[tuple[str, str]]:
    if sum(units(text) for _, text in reported) <= room:
        return reported
    label, first = reported[0]
    rest = [(name, shorten(text, room // 2)) for name, text in reported[1:]]
    return [(label, shorten(first, room - sum(units(text) for _, text in rest))), *rest]


def _proposal_text(
    case: Case,
    reported: list[tuple[str, str]],
    proposal: Proposal,
    citation: Citation | None,
    notes: Sequence[str],
) -> str:
    by_hand = proposal.source == ProposalSource.NONE and proposal.payer != Payer.UNCLEAR
    by_model = proposal.source == ProposalSource.AI_SUGGESTION
    lines = [
        f"Case {case.caseId}: please decide",
        f"Place: {place(case.place, case.placeApartment)}",
        f"Fault: {words(case.fault)}",
        f"Urgency: {case.urgency}",
        *(f'{label}: "{text}"' for label, text in reported),
        f"Payer: {PAYERS[Payer(proposal.payer)]}",
    ]
    if proposal.responsibleApartment is not None:
        lines.append(f"Responsible: the owner of apartment {proposal.responsibleApartment}")
    if by_model and proposal.reason != SUGGESTION_REASON:  # words of the model, so marked as such
        lines.append(f'The AI model\'s reason: "{as_data(proposal.reason)}"')
    else:
        lines.append(f"Reason: {as_data(proposal.reason) if by_hand else proposal.reason}")
    if citation:
        lines.append(f'{citation.label}: "{proposal.quote}"')
    if proposal.source == ProposalSource.RULE:  # BR7.3, now BR7.10
        lines.append(f"Source: rule {proposal.ruleId}, version {proposal.ruleVersion}")
    else:
        lines.append(YOUR_CHOICE if by_hand else SOURCES[ProposalSource(proposal.source)])
    if by_model:
        lines.append(NOTHING_DECIDED)
    if proposal.payer == Payer.SHARED and proposal.source != ProposalSource.RULE:  # BR7.12
        lines.append(ALL_TAKE_PART)
    lines.extend(notes)
    if proposal.payer == Payer.UNCLEAR:
        lines.append("This case cannot be approved like this. Press Correct to choose, or Reject.")
    return _to(Audience.COMMITTEE_HEAD, *lines)


def related(case_id: int) -> str:
    return f"Related: case {case_id}, same place, another fault."


def closed_recently(case_id: int, state: str, day: date) -> str:
    return f"Closed recently: case {case_id}, same place and fault, {state} on {day.day} {day:%B}."


def possible_duplicate(case_id: int, apartment: int) -> str:
    return f"Possible duplicate: case {case_id}, the same fault in apartment {apartment}."


def ask_price(case_id: int, number: int, drops_changes: bool = False) -> tuple[str, Buttons]:
    lines = [f"Case {case_id}: please type the price in shekels, for example 4400 or 4,400.50."]
    if drops_changes:  # BR9.12
        lines.append("All shares are calculated afresh, so the shares that you changed by hand are dropped.")
    text = _to(Audience.COMMITTEE_HEAD, *lines, "Your next text within 30 minutes is the price.")
    return text, ((button("Cancel", ButtonAction.CANCEL_PRICE, case_id, number),),)


def price_refused(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: this is not a price that I can use.",
        "Please type an amount above 0 and up to 9,999,999.99, with at most two decimals, "
        "for example 4400 or 4,400.50. I am still waiting for the price.",
    )


def waiting_for_price(case_id: int, number: int) -> tuple[str, Buttons]:
    text = _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id} is shared by the apartments and waits for a price.",
        "Press Enter price when you know it.",
    )
    buttons = (
        button("Enter price", ButtonAction.PRICE, case_id, number),
        button("Correct", ButtonAction.CORRECT, case_id, number),
        button("Reject", ButtonAction.REJECT, case_id, number),
    )
    return text, (buttons, _draft_notice(case_id))


def show_shares(split: Split, by_hand: Collection[int] = ()) -> tuple[str, Buttons]:
    """All ten shares (BR9.12, before BR9.4). `by_hand`: the apartments whose share was changed (BR9.10)."""
    exempt = dict(split.exemptions)
    lines = [f"Case {split.caseId}: please check the shares", f"Price: {format_money(split.price)}"]
    for apartment, share in split.shares:
        marks = ["changed"] if apartment in by_hand else []
        if apartment in exempt:  # BR9.11
            marks.append("exempt by the rule, but pays" if share else f"exempt: {exempt[apartment]}")
        lines.append(f"Apartment {apartment}: {format_money(share)}" + (f" ({'; '.join(marks)})" if marks else ""))
    lines.append(f"Sum: {format_money(sum(share for _, share in split.shares))}")
    if split.changeReason is not None:
        lines.append(f"Changed by you. Reason: {as_data(split.changeReason)}")
    lines.append("Nothing is charged until you confirm.")
    buttons = [
        button("Confirm", ButtonAction.CONFIRM, split.caseId, split.sequence),
        button("Change price", ButtonAction.CHANGE, split.caseId, split.sequence),
        button("Change shares", ButtonAction.CHANGE_SHARES, split.caseId, split.sequence),
        button("Cancel", ButtonAction.CANCEL_SPLIT, split.caseId, split.sequence),
    ]
    return _to(Audience.COMMITTEE_HEAD, *lines), _in_rows(buttons)


# --- Correct (BR8.14) ----------------------------------------------------------------------------


def _cancel_change(case_id: int, number: int) -> tuple[str, str]:
    return button("Cancel", ButtonAction.CANCEL_DRAFT, case_id, number)


def correct(case_id: int, number: int) -> tuple[str, Buttons]:
    text = _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: what do you want to correct?")
    buttons = [
        button("Place and fault", ButtonAction.FIX_PLACE, case_id, number),
        button("Who pays", ButtonAction.FIX_PAYER, case_id, number),
        _cancel_change(case_id, number),
    ]
    return text, _in_rows(buttons)


def choose_place(case_id: int, number: int, present: str, apartment: int | None) -> tuple[str, Buttons]:
    buttons = [
        button(words(value).capitalize(), ButtonAction.SET_PLACE, case_id, number, value)
        for value in Place
        if value is not Place.UNKNOWN
    ]
    return _list(case_id, number, "Where is the fault?", buttons, ButtonAction.SET_PLACE, place(present, apartment))


def choose_fault(case_id: int, number: int, present: str) -> tuple[str, Buttons]:
    buttons = [
        button(words(value).capitalize(), ButtonAction.SET_FAULT, case_id, number, value)
        for value in Fault
        if value is not Fault.UNKNOWN
    ]
    return _list(case_id, number, "What is the fault?", buttons, ButtonAction.SET_FAULT, words(present))


def _list(
    case_id: int, number: int, question: str, buttons: list[tuple[str, str]], action: ButtonAction, present: str
) -> tuple[str, Buttons]:
    lines = [f"Case {case_id}: {question}", f"Now: {present}"]
    if present != Place.UNKNOWN:  # the same word in both lists
        buttons.append(button("Keep", action, case_id, number, KEEP))
    return _to(Audience.COMMITTEE_HEAD, *lines), _in_rows([*buttons, _cancel_change(case_id, number)])


def choose_apartment(case_id: int, number: int, question: str) -> tuple[str, Buttons]:
    buttons = [button(str(n), ButtonAction.SET_APARTMENT, case_id, number, n) for n in range(1, 11)]
    text = _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: {question}")
    return text, _in_rows([*buttons, _cancel_change(case_id, number)])


def choose_payer(case_id: int, number: int, lift_hint: bool) -> tuple[str, Buttons]:
    labels = {Payer.SHARED: "Shared", Payer.PRIVATE_OWNER: "Private owner", Payer.COVERED: "Covered"}
    buttons = [button(label, ButtonAction.SET_PAYER, case_id, number, value) for value, label in labels.items()]
    lines = [f"Case {case_id}: who pays?", *([LIFT_HINT] if lift_hint else [])]
    return _to(Audience.COMMITTEE_HEAD, *lines), _in_rows([*buttons, _cancel_change(case_id, number)])


LIFT_HINT = (
    "The two ground-floor apartments are left out only when the fault is "
    f'"{words(Fault.LIFT_REPAIR_OUTSIDE_CONTRACT)}".'
)


def ask_reason(
    case_id: int, number: int, changes: Sequence[str], drops_choice: bool = False, lift_hint: bool = False
) -> tuple[str, Buttons]:
    lines = [f"Case {case_id}: please type the reason for this change.", *changes]
    if drops_choice:  # BR8.17
        lines.append("Who pays is then decided afresh; the payer that you chose no longer counts.")
    if lift_hint:  # BR8.18
        lines.append(LIFT_HINT)
    lines.append(f"Your next text within 30 minutes is the reason, up to {MAX_REASON} characters.")
    return _to(Audience.COMMITTEE_HEAD, *lines), ((_cancel_change(case_id, number),),)


def reason_refused(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: the reason must have 1 to {MAX_REASON} characters.",
        "I am still waiting for the reason.",
    )


def nothing_changed(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: these are the present values, so nothing changed.")


def draft_cancelled(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: the change is cancelled, and nothing changed.",
        "The earlier buttons of the case still work.",
    )


def change_ended(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD, f"Case {case_id}: this change is no longer possible. Your text changed nothing."
    )


def correction_history(changes: Sequence[str], reason: str | None) -> str:
    """For the history of the case, not for a message."""
    return "; ".join(changes) + (f". Reason: {reason}" if reason else "")


# --- Changed shares (BR9.8 to BR9.10) ------------------------------------------------------------


def ask_shares(case_id: int, sequence: int) -> tuple[str, Buttons]:
    text = _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: please type the new shares, one line for each apartment that changes, for example:",
        "3: 500.00",
        "The other apartments keep their shares. All ten must add up to the price.",
        "Your next text within 30 minutes is the shares.",
    )
    return text, ((_cancel_change(case_id, sequence),),)


def shares_not_read(case_id: int, problem: LineProblem, line: str) -> str:
    shown = f'"{as_data(shorten(line, 100))}"'
    explained = {
        LineProblem.NOT_READ: f"I cannot read the line {shown}." if line else "I cannot read any line.",
        LineProblem.NO_SUCH_APARTMENT: f"There is no such apartment: {shown}. The apartments are 1 to 10.",
        LineProblem.TWICE: f"This apartment is there twice: {shown}.",
    }
    return _shares_refused(case_id, explained[problem], 'Please type lines such as "3: 500.00".')


def wrong_sum(case_id: int, total: int, price: int) -> str:
    difference = f"{format_money(abs(total - price))} {'more' if total > price else 'less'} than the price"
    return _shares_refused(case_id, f"The shares add up to {format_money(total)}. That is {difference}.")


def same_shares(case_id: int) -> str:
    return _shares_refused(case_id, "These are the present shares, so nothing changed.")


def _shares_refused(case_id: int, *lines: str) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id}:", *lines, "I am still waiting for the shares.")


def ask_reason_for_shares(case_id: int, sequence: int) -> tuple[str, Buttons]:
    return ask_reason(case_id, sequence, ["The new shares add up to the price."])


# --- Similar reports (BR6.4, BR6.6, BR6.7) -------------------------------------------------------


def report_joined(case: Case, split: Split | None, report: Report, apartment: int | None) -> str:
    sender = "a resident" if apartment is None else f"apartment {apartment}"
    lines = [
        f"Case {case.caseId}: another report about the same fault, from {sender}.",
        f"Place: {place(case.place, case.placeApartment)}",
        f"Fault: {words(case.fault)}",
        _case_now(case, split),
    ]
    room = LIMIT - 200 - units("\n".join(lines))
    reported = _shortened(_reported(report), room)
    return _to(Audience.COMMITTEE_HEAD, *lines, *(f'{label}: "{text}"' for label, text in reported))


def case_joined(case_id: int, other_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id} joined case {other_id}.",
        f"It has the same place and fault now. Please go on with case {other_id}.",
    )


def joined_elsewhere(case_id: int, other_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id} is joined to case {other_id}. This press changed nothing.")


# --- What became of a case -----------------------------------------------------------------------


def case_decided(case_id: int, proposal: Proposal, split: Split | None) -> tuple[str, Buttons]:
    if split:
        result = f"Ten charges are saved, {format_money(split.price)} in total."
    elif proposal.payer == Payer.PRIVATE_OWNER:
        result = f"The owner of apartment {proposal.responsibleApartment} is responsible. Nothing is charged."
    else:
        result = "It is covered by a contract or warranty. Nothing is charged."
    text = _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id} is decided.",
        result,
        "Close it when everything is done. Everyone who reported it then gets a message.",  # BR18.6
    )
    return text, ((button("Close", ButtonAction.CLOSE, case_id),), _draft_notice(case_id))


def case_rejected(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id} is rejected. Nothing was sent to the resident or charged.")


def case_closed(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id} is closed.")


def button_refused(case_id: int, case: Case | None, split: Split | None) -> str:
    """Also says how the case is now: an earlier press may have counted although its answer was lost."""
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: this button is no longer active. This press changed nothing.",
        _case_now(case, split),
    )


def being_changed(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: this case is being changed. Please try again in a moment.")


def finish_change_first(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: you have begun a change of this case. Please finish it or cancel it first.",
        "This press changed nothing.",
    )


def emergency_has_case(case_id: int, now_in: int) -> str:
    joined = f", which has joined case {now_in}" if now_in != case_id else ""
    return _to(
        Audience.COMMITTEE_HEAD,
        f"This emergency already has a case: case {case_id}{joined}.",
        "This press changed nothing.",
    )


def emergency_not_saved() -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        "This emergency was not saved, and its text did not come back with your press, so no case was opened.",
        "Please report the fault yourself, in your own words.",
    )


def _case_now(case: Case | None, split: Split | None) -> str:
    if case is None:
        return "There is no such case."
    match case.state:
        case CaseState.WAITING_FOR_DECISION:
            return "The case waits for your decision."
        case CaseState.WAITING_FOR_PRICE if split is None:
            return "The case is approved and waits for a price."
        case CaseState.WAITING_FOR_PRICE if split.status == SplitStatus.SHOWN:
            return "The case is approved, and its newest shares wait for your answer."
        case CaseState.WAITING_FOR_PRICE:
            return "The confirmation has started, but it is not finished."
        case CaseState.DECIDED if split:
            return "The case is decided: the shares are confirmed, and ten charges are saved."
        case CaseState.DECIDED:
            return "The case is approved and decided, and nothing is charged."
    return f"The case is {case.state}."


def delivery_problem(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: the message to the resident could not be delivered.")


AI_COMPANIES = {AiProvider.OPENAI: "OpenAI", AiProvider.GEMINI: "Google"}
AI_PROBLEMS = {
    AiProblem.CREDIT: "the prepaid credit at {company} is used up",
    AiProblem.KEY: "{company} does not accept the key",
    AiProblem.LIMIT: "the limit at {company} is used up",
}


def ai_problem(cause: str, provider: str) -> str:
    """BR13.20. An unread question becomes a case as well (BR12.9)."""
    why = AI_PROBLEMS[AiProblem(cause)].format(company=AI_COMPANIES[AiProvider(provider)])
    return _to(
        Audience.COMMITTEE_HEAD,
        f"FairShare cannot use the AI: {why}.",
        "Until this is solved, new texts of residents, also questions, can reach you unread. "
        'Questions about the documents can get "I cannot answer".',
    )


def charge_problem(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id} needs checking: a saved charge differs from the shares that you confirmed.",
        "The confirmation has stopped and does not count.",
    )


# --- Notices (workflows 29 to 31) ----------------------------------------------------------------

NOTICE_WARNINGS = {  # BR17.15
    NoticeWarning.APARTMENT_NUMBER: "This text names an apartment. Everyone will read it.",
    NoticeWarning.EMERGENCY_WORD: "This text has an emergency word. Send it only if everyone should read it.",
}


def _residents(count: int) -> str:
    return "1 resident" if count == 1 else f"{count} residents"


def notice_preview(
    case_id: int, notice_id: int, version: int, text: str, count: int, by_ai: bool, warnings: Collection[str]
) -> tuple[str, Buttons]:
    """BR17.8. Below the empty line stands exactly what residents would get."""
    lines = [f"Case {case_id}: draft, not sent. {_residents(count)} would get it."]
    if by_ai:
        lines.append("Written by the AI. Please check it.")
    lines += [NOTICE_WARNINGS[NoticeWarning(warning)] for warning in warnings]
    send = button("Send", ButtonAction.SEND_NOTICE, notice_id, version)
    return _to(Audience.COMMITTEE_HEAD, *lines, "", text), ((send, *_other_buttons(notice_id, version)),)


def no_draft(case_id: int, notice_id: int, version: int) -> tuple[str, Buttons]:
    text = _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: there is no draft. You can write your own text.")
    return text, (_other_buttons(notice_id, version),)


def _other_buttons(notice_id: int, version: int) -> tuple[tuple[str, str], ...]:
    return (
        button("Write my own", ButtonAction.OWN_NOTICE, notice_id, version),
        button("Discard", ButtonAction.DROP_NOTICE, notice_id, version),
    )


def being_written(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: the draft is being written. You get it in a moment.")


def ask_notice(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: please type the whole notice, up to 3,000 characters. "
        "Your next text within 30 minutes is the notice.",
    )


def notice_too_long(length: int, limit: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"This text has {length:,} characters. A notice can have at most {limit:,}. I am still waiting for the text.",
    )


def notice_text_unused(was_sent: bool, is_emergency: bool) -> str:
    first = "This notice was already sent." if was_sent else "This notice can no longer be sent."
    last = "The emergency was saved." if is_emergency else "To report a fault, please send it again."
    return _to(Audience.COMMITTEE_HEAD, f"{first} Your text was not used as a notice. {last}")


def notice_on_its_way(case_id: int, count: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: the notice goes out to {_residents(count)} now. A summary follows.",
    )


def notice_discarded(case_id: int) -> str:
    return _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: the notice is discarded. Nobody gets it.")


def notice_over() -> str:
    return _to(Audience.COMMITTEE_HEAD, "This notice can no longer be changed or sent.")


def notice_outdated(case_id: int) -> tuple[str, Buttons]:
    text = _to(Audience.COMMITTEE_HEAD, f"Case {case_id}: this notice was not sent. The case has changed, draft again.")
    return text, (_draft_notice(case_id),)


def nobody_signed_in(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: this notice was not sent, because no resident is signed in. It stays as it is.",
    )


def notice_summary(case_id: int, delivered: int, failed: int, trying: int) -> str:
    """BR17.13."""
    parts = [
        f"Case {case_id}: the notice was delivered to {_residents(delivered)}.",
        f"{failed} could not be reached.",
    ]
    if trying:
        parts.append(f"{trying} {'is' if trying == 1 else 'are'} still being tried.")
    return _to(Audience.COMMITTEE_HEAD, " ".join(parts))


def notice_history(count: int) -> str:
    """For the history of the case, not for a message (BR17.19)."""
    return f"To {_residents(count)}"


# --- The daily reminder (workflow 33) ------------------------------------------------------------


def _days(count: int) -> str:
    return "1 day" if count == 1 else f"{count} days"


def _waiting_line(case: Case, days: int) -> str:
    start = f"Case {case.caseId}: {place(case.place, case.placeApartment)}, {words(case.fault)}."
    if case.state == CaseState.DECIDED:
        return f"{start} Decided {_days(days)} ago."
    what = "a price" if case.state == CaseState.WAITING_FOR_PRICE else "a decision"
    return f"{start} Waits for {what}, {_days(days)}."


def reminder(
    waiting: Sequence[tuple[Case, int]], decided: Sequence[tuple[Case, int]], shown: int, for_notices: Sequence[int]
) -> tuple[str, Buttons]:
    """Two groups, each with the longest waiting first (BR19.3), and a button for some cases (BR19.5)."""
    lines = ["Good morning. These cases wait for you."]
    for title, group in (("Waiting for a decision or a price:", waiting), ("Decided, but not closed:", decided)):
        if group:
            lines += [title, *(_waiting_line(case, days) for case, days in group[:shown])]
        if len(group) > shown:
            lines.append(and_more(len(group) - shown))
    buttons = [button(f"Notice: case {case_id}", ButtonAction.NOTICE, case_id) for case_id in for_notices]
    return _to(Audience.COMMITTEE_HEAD, *lines), _in_rows(buttons)
