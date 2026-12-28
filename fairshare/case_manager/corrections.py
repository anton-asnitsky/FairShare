"""Correct: another place, fault or payer, chosen from lists (workflow 16).

Each press is saved in the draft of the case. The correction counts from the moment the draft is
decided; Progress then applies it, because finding the payer can need the AI model.
"""

from dataclasses import replace

from fairshare import texts
from fairshare.case_manager.files import Answer, CaseFile, Parts
from fairshare.case_manager.payers import Finding, PayerFinder, Question
from fairshare.case_manager.proposals import Proposals
from fairshare.model import (
    ActorRole,
    AwaitedKind,
    ButtonAction,
    CaseState,
    Draft,
    DraftKind,
    EventAction,
    Fault,
    MessageKind,
    Payer,
    Place,
    ProposalSource,
    ProposalStatus,
    proposal_key,
)
from fairshare.outbox import About
from fairshare.waiting import WAITING_TIME

KEEP = texts.KEEP
STEPS = (
    ButtonAction.FIX_PLACE,
    ButtonAction.FIX_PAYER,
    ButtonAction.SET_PLACE,
    ButtonAction.SET_FAULT,
    ButtonAction.SET_PAYER,
    ButtonAction.SET_APARTMENT,
)
NOTHING_CHOSEN = {
    "place": None,
    "placeApartment": None,
    "fault": None,
    "payer": None,
    "responsibleApartment": None,
}


class Corrections:
    def __init__(self, parts: Parts, payers: PayerFinder, proposals: Proposals) -> None:
        self._parts = parts
        self._payers = payers
        self._proposals = proposals

    # --- Choosing (steps 1 to 7) -----------------------------------------------------------------

    def begin(self, file: CaseFile, number: int, key: str, again: bool) -> Answer:
        """Correct: a new draft for the present proposal."""
        draft = Draft(
            caseId=file.case_id,
            kind=DraftKind.CORRECTION,
            basedOn=number,
            lastKey=key,
            expiresAt=file.now + WAITING_TIME,
        )
        if not file.allows(draft):
            return Answer.INACTIVE
        if not (again and file.draft and file.draft.lastKey == key):
            file.end_change()
            file.save_draft(draft)
        text, buttons = texts.correct(file.case_id, number)
        self._say(file, MessageKind.CORRECT_STEP, key, text, buttons)
        return Answer.DONE

    def choose(
        self, file: CaseFile, action: ButtonAction, number: int, choice: str | None, key: str, again: bool
    ) -> Answer:
        """One press on a list. The last press on a list counts (BR8.14)."""
        draft = file.draft
        if draft is None or draft.kind != DraftKind.CORRECTION or draft.basedOn != number or not file.allows(draft):
            return Answer.INACTIVE
        if not (again and draft.lastKey == key):
            if file.now > draft.expiresAt:
                return Answer.INACTIVE
            changed = _with_choice(file, draft, action, choice)
            if changed is None:
                return Answer.INACTIVE
            if changed.complete and _changes_nothing(file, changed):
                self._say(file, MessageKind.NOTHING_CHANGED, key, texts.nothing_changed(file.case_id))
                file.end_change()
                return Answer.DONE
            self._parts.waiting.end(AwaitedKind.REASON, case_id=file.case_id)
            decided = changed.complete and not _needs_reason(file, changed)
            draft = file.save_draft(
                replace(
                    changed,
                    lastKey=key,
                    expiresAt=file.now + WAITING_TIME,
                    decidedAt=file.now if decided else None,
                )
            )
        if draft.decidedAt:
            return Answer.MORE_WORK
        if draft.complete:
            self.ask_reason(file, draft, key)
        else:
            text, buttons = _next_list(file, draft, action)
            self._say(file, MessageKind.CORRECT_STEP, key, text, buttons)
        return Answer.DONE

    def ask_reason(self, file: CaseFile, draft: Draft, key: str) -> None:
        self._parts.waiting.start(self._chat, AwaitedKind.REASON, case_id=file.case_id)
        proposal = file.proposal
        by_hand = proposal is not None and proposal.source == ProposalSource.NONE and proposal.payer != Payer.UNCLEAR
        text, buttons = texts.ask_reason(
            file.case_id,
            draft.basedOn,
            self._change(file, draft),
            drops_choice=by_hand and draft.payer is None,  # BR8.17
            lift_hint=draft.payer == Payer.SHARED and is_lift(file),
        )
        self._say(file, MessageKind.ASK_REASON, key, text, buttons)

    # --- Applying it (steps 11 and 13) -----------------------------------------------------------

    def question(self, file: CaseFile, draft: Draft) -> Question:
        """What to do is read from the draft, never from what differs on the case."""
        case, at = file.case, file.origin.receivedAt
        if draft.payer is not None:
            return Question(case.place, case.placeApartment, case.fault, at)
        return Question(draft.place or Place.UNKNOWN, draft.placeApartment, draft.fault or Fault.UNKNOWN, at)

    def chosen_payer(self, file: CaseFile, draft: Draft) -> Finding | None:
        if draft.payer is None:
            return None
        return self._payers.chosen(
            self.question(file, draft), draft.payer, draft.responsibleApartment, draft.reason or ""
        )

    def note(self, file: CaseFile, draft: Draft) -> None:
        """The old and the new values and the reason, before anything of the case changes (BR8.16)."""
        about = proposal_key(file.case_id, draft.basedOn)
        if file.event_id(EventAction.CORRECTED, about) not in file.events:
            reason = texts.correction_history(self._change(file, draft), draft.reason)
            file.add_event(EventAction.CORRECTED, ActorRole.COMMITTEE_HEAD, about, reason=reason, proposalId=about)

    def apply(self, file: CaseFile, draft: Draft, finding: Finding) -> None:
        """BR8.19. The old proposal ends first, so that its buttons stop working at once."""
        self.note(file, draft)
        old_key, number = proposal_key(file.case_id, draft.basedOn), draft.basedOn + 1
        for old in [p for p in file.proposals if p.proposalId == old_key]:
            file.change_proposal(old, status=ProposalStatus.REPLACED)
        placed = {"place": draft.place, "placeApartment": draft.placeApartment, "fault": draft.fault}
        file.move(
            CaseState.WAITING_FOR_DECISION,
            currentProposalId=proposal_key(file.case_id, number),
            **({} if draft.payer else placed),
        )
        self._proposals.save(file, number, finding)

    # --- Helpers ---------------------------------------------------------------------------------

    def _change(self, file: CaseFile, draft: Draft) -> list[str]:
        """The changed values, for example "Place: roof, now lobby"."""
        case, proposal = file.case, file.proposal
        if draft.payer is not None:
            old = texts.payer(proposal.payer, proposal.responsibleApartment) if proposal else texts.payer("unclear")
            return [texts.changed("Payer", old, texts.payer(draft.payer, draft.responsibleApartment))]
        old_place, new_place = (case.place, case.placeApartment), (draft.place or "", draft.placeApartment)
        lines = []
        if old_place != new_place:
            lines.append(texts.changed("Place", texts.place(*old_place), texts.place(*new_place)))
        if case.fault != draft.fault:
            lines.append(texts.changed("Fault", texts.words(case.fault), texts.words(draft.fault or "")))
        return lines

    @property
    def _chat(self) -> str:
        return self._parts.identity.committee_head_chat or ""

    def _say(self, file: CaseFile, kind: MessageKind, key: str, text: str, buttons: texts.Buttons = ()) -> None:
        about = About(key, file.case_id, file.case.currentProposalId)
        self._parts.outbox.to_committee_head(kind, about, self._chat, text, buttons)


def is_lift(file: CaseFile) -> bool:
    lift_faults = (Fault.ROUTINE_LIFT_FAULT, Fault.LIFT_REPAIR_OUTSIDE_CONTRACT)
    return file.case.place == Place.LIFT or file.case.fault in lift_faults


def _with_choice(file: CaseFile, draft: Draft, action: ButtonAction, choice: str | None) -> Draft | None:
    """The draft after this press. None for a value that was not offered.

    An earlier choice on a list also takes back the steps after it, and choosing a payer takes
    back a chosen place and fault, and the other way round.
    """
    case, empty = file.case, replace(draft, **NOTHING_CHOSEN)
    match action:
        case ButtonAction.SET_PLACE:
            if choice != KEEP:
                return replace(empty, place=choice)
            if case.place == Place.UNKNOWN:
                return None
            return replace(empty, place=case.place, placeApartment=case.placeApartment)
        case ButtonAction.SET_FAULT:
            if choice == KEEP and case.fault == Fault.UNKNOWN:
                return None
            if draft.place is None or (draft.place == Place.INSIDE_APARTMENT) != (draft.placeApartment is not None):
                return replace(empty, place=draft.place)  # the place comes first, so it is asked again
            return replace(draft, fault=case.fault if choice == KEEP else choice)
        case ButtonAction.SET_PAYER:
            return replace(empty, payer=choice)
        case ButtonAction.SET_APARTMENT:
            apartment = int(choice or 0)
            if draft.payer == Payer.PRIVATE_OWNER:
                return replace(draft, responsibleApartment=apartment)
            if draft.place == Place.INSIDE_APARTMENT:
                return replace(empty, place=draft.place, placeApartment=apartment)
            return None  # the list before it was answered differently since
    return empty  # the first list of "Place and fault" or of "Who pays"


def _changes_nothing(file: CaseFile, draft: Draft) -> bool:
    case, proposal = file.case, file.proposal
    if draft.payer is not None:
        present = (proposal.payer, proposal.responsibleApartment) if proposal else None
        return present == (draft.payer, draft.responsibleApartment)
    return (case.place, case.placeApartment, case.fault) == (draft.place, draft.placeApartment, draft.fault)


def _needs_reason(file: CaseFile, draft: Draft) -> bool:
    """BR8.16: for a chosen payer, and when a known value changes; not for filling in unknown ones."""
    case = file.case
    if draft.payer is not None:
        return True
    moved = (case.place, case.placeApartment) != (draft.place, draft.placeApartment)
    return (moved and case.place != Place.UNKNOWN) or (case.fault not in (Fault.UNKNOWN, draft.fault))


def _next_list(file: CaseFile, draft: Draft, action: ButtonAction) -> tuple[str, texts.Buttons]:
    case_id, number = file.case_id, draft.basedOn
    if draft.payer == Payer.PRIVATE_OWNER:
        return texts.choose_apartment(case_id, number, "Which apartment pays?")
    if action == ButtonAction.FIX_PAYER:
        return texts.choose_payer(case_id, number, is_lift(file))
    if draft.place is None:
        return texts.choose_place(case_id, number, file.case.place, file.case.placeApartment)
    if draft.place == Place.INSIDE_APARTMENT and draft.placeApartment is None:
        return texts.choose_apartment(case_id, number, "In which apartment did the fault start?")
    return texts.choose_fault(case_id, number, file.case.fault)
