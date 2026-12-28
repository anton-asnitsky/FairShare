"""All texts that the service sends, in English (BR4.9). They are plain: the flows escape them.

Every text starts with its reader (BR8.8). Report text is data: it is shown as it was sent, with
invisible breaks so that Telegram makes no links or commands of it (BR4.10).
"""

import re

from fairshare.building_records import Citation
from fairshare.cost_splitter import format_money
from fairshare.model import (
    AnswerMeaning,
    Audience,
    ButtonAction,
    Case,
    CaseState,
    Payer,
    Place,
    Proposal,
    ProposalSource,
    Report,
    Split,
    SplitStatus,
    UnclearReason,
    number_of,
)

LIMIT = 4000  # Telegram allows 4096 UTF-16 units
SHORTENED = " ... (shortened)"
BREAK = "\u200b"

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
}

PAYERS = {
    Payer.SHARED: "shared by the apartments",
    Payer.PRIVATE_OWNER: "the owner of the apartment where it started",
    Payer.COVERED: "covered by a contract or warranty",
    Payer.UNCLEAR: "unclear",
}

Buttons = tuple[tuple[tuple[str, str], ...], ...]


# --- Helpers -------------------------------------------------------------------------------------


def _to(audience: Audience, *lines: str) -> str:
    return "\n".join((HEADERS[audience], *lines))


def _words(value: str) -> str:
    """insideApartment becomes "inside apartment"."""
    return re.sub(r"(?<=[a-z])([A-Z])", lambda m: f" {m[1].lower()}", value)


def _place(place: str, apartment: int | None) -> str:
    return f"inside apartment {apartment}" if place == Place.INSIDE_APARTMENT else _words(place)


def as_data(text: str) -> str:
    """The text without links, commands or names that Telegram would make clickable."""
    text = re.sub(r"(?<=\w)([.:@])(?=[\w/])", rf"\1{BREAK}", text)
    return re.sub(r"(?<!\w)([/@#$])(?=\w)", rf"\1{BREAK}", text)


def units(text: str) -> int:
    """The length as Telegram counts it."""
    return len(text.encode("utf-16-le")) // 2


def shorten(text: str, room: int) -> str:
    if units(text) <= room:
        return text
    cut = text.encode("utf-16-le")[: max(0, room - units(SHORTENED)) * 2]
    return cut.decode("utf-16-le", errors="ignore") + SHORTENED


def button(label: str, action: ButtonAction, case_id: int, number: int | None = None) -> tuple[str, str]:
    value = f"{action}:{case_id}" + ("" if number is None else f":{number}")
    return (label, value)


# --- To a resident -------------------------------------------------------------------------------


def ask_place() -> str:
    return _to(
        Audience.RESIDENT,
        "Where is it? Please write the place of the fault, for example: the roof, the lobby, or my apartment.",
        "Please answer within 30 minutes.",
    )


def not_registered() -> str:
    return _to(Audience.RESIDENT, "Please sign in; sign-in is not open yet.")


def decision(case: Case, proposal: Proposal, citation: Citation, share: int | None) -> str:
    """Only the reader's own share; no names, numbers of apartments or report texts (BR10.4)."""
    inside = case.place == Place.INSIDE_APARTMENT
    lines = [
        "The committee decided about the fault that you reported.",
        f"Place: {'inside an apartment' if inside else _words(case.place)}",
        f"Fault: {_words(case.fault)}",
    ]
    if proposal.payer == Payer.SHARED:
        lines.append("Decision: the cost is shared by floor area.")
    elif proposal.payer == Payer.COVERED:
        lines.append("Decision: the repair is covered by a contract or warranty.")
    else:
        lines.append("Decision: the owner of the apartment where the fault started is responsible.")
    lines.append(f'{citation.label}: "{proposal.quote}"')
    lines.append("No share is charged." if share is None else f"Your share: {format_money(share)}")
    return _to(Audience.RESIDENT, *lines)


# --- To the committee head -----------------------------------------------------------------------


def proposal_message(case: Case, report: Report, proposal: Proposal, citation: Citation | None) -> tuple[str, Buttons]:
    """Everything needed to decide (BR8.1). Only the report texts are shortened if it is too long."""
    answer = report.placeAnswer if report.answerMeaning != AnswerMeaning.NEW_REPORT else None
    texts = [as_data(report.text), as_data(answer or "")]
    room = LIMIT - units(_proposal_text(case, ["", ""], answer is not None, proposal, citation))
    if units(texts[0]) + units(texts[1]) > room:
        texts[1] = shorten(texts[1], room // 2)
        texts[0] = shorten(texts[0], room - units(texts[1]))
    text = _proposal_text(case, texts, answer is not None, proposal, citation)
    number = number_of(proposal.proposalId)
    reject = button("Reject", ButtonAction.REJECT, case.caseId, number)
    if proposal.payer == Payer.UNCLEAR:  # BR8.2
        return text, ((reject,),)
    return text, ((button("Approve", ButtonAction.APPROVE, case.caseId, number), reject),)


def _proposal_text(
    case: Case, texts: list[str], has_answer: bool, proposal: Proposal, citation: Citation | None
) -> str:
    lines = [
        f"Case {case.caseId}: please decide",
        f"Place: {_place(case.place, case.placeApartment)}",
        f"Fault: {_words(case.fault)}",
        f"Urgency: {case.urgency}",
        f'Report: "{texts[0]}"',
    ]
    if has_answer:
        lines.append(f'Answer to "Where is it?": "{texts[1]}"')
    lines.append(f"Payer: {PAYERS[Payer(proposal.payer)]}")
    if proposal.responsibleApartment is not None:
        lines.append(f"Responsible: the owner of apartment {proposal.responsibleApartment}")
    lines.append(f"Reason: {proposal.reason}")
    if citation:
        lines.append(f'{citation.label}: "{proposal.quote}"')
    if proposal.source == ProposalSource.RULE:  # BR7.3
        lines.append(f"Source: rule {proposal.ruleId}, version {proposal.ruleVersion}")
    else:
        lines.append("Source: none, no rule applies")
    if proposal.payer == Payer.UNCLEAR:
        lines.append("This case cannot be approved, only rejected.")
    return _to(Audience.COMMITTEE_HEAD, *lines)


def ask_price(case_id: int, number: int) -> tuple[str, Buttons]:
    text = _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id}: please type the price in shekels, for example 4400 or 4,400.50.",
        "Your next text within 30 minutes is the price.",
    )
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
        button("Reject", ButtonAction.REJECT, case_id, number),
    )
    return text, (buttons,)


def show_shares(split: Split) -> tuple[str, Buttons]:
    exempt = dict(split.exemptions)
    lines = [f"Case {split.caseId}: please check the shares", f"Price: {format_money(split.price)}"]
    for apartment, share in split.shares:
        reason = f" (exempt: {exempt[apartment]})" if apartment in exempt else ""
        lines.append(f"Apartment {apartment}: {format_money(share)}{reason}")
    lines.append(f"Sum: {format_money(sum(share for _, share in split.shares))}")
    lines.append("Nothing is charged until you confirm.")
    buttons = (
        button("Confirm", ButtonAction.CONFIRM, split.caseId, split.sequence),
        button("Change price", ButtonAction.CHANGE, split.caseId, split.sequence),
        button("Cancel", ButtonAction.CANCEL_SPLIT, split.caseId, split.sequence),
    )
    return _to(Audience.COMMITTEE_HEAD, *lines), (buttons,)


def case_decided(case_id: int, proposal: Proposal, split: Split | None) -> tuple[str, Buttons]:
    if split:
        result = f"Ten charges are saved, {format_money(split.price)} in total."
    elif proposal.payer == Payer.PRIVATE_OWNER:
        result = f"The owner of apartment {proposal.responsibleApartment} is responsible. Nothing is charged."
    else:
        result = "It is covered by a contract or warranty. Nothing is charged."
    text = _to(Audience.COMMITTEE_HEAD, f"Case {case_id} is decided.", result, "Close it when everything is done.")
    return text, ((button("Close", ButtonAction.CLOSE, case_id),),)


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


def charge_problem(case_id: int) -> str:
    return _to(
        Audience.COMMITTEE_HEAD,
        f"Case {case_id} needs checking: a saved charge differs from the shares that you confirmed.",
        "The confirmation has stopped and does not count.",
    )
