"""Notices: messages of the committee head to all signed-in residents (workflows 29 to 31).

The AI model can draft one, or the committee head types it. Only `_send` can start sending, and only for
a press of Send. As with cases, one save makes each action count, and what follows is done only if it is
missing: so a repeat, and the work after a stop, do the same again and nothing twice.

The router checks who presses before anything gets here (BR17.1).
"""

from dataclasses import replace
from datetime import timedelta

from fairshare import texts
from fairshare.ai_assistant import NOTICE_FAULTS, NOTICE_PLACES, Writer
from fairshare.case_manager import OPEN_STATES, CaseFile, CaseManager, Parts
from fairshare.logs import log_failure
from fairshare.model import (
    MAX_ATTEMPTS,
    NOT_SENT,
    ActorRole,
    AwaitedKind,
    ButtonAction,
    CaseState,
    DeliveryStatus,
    EventAction,
    HandledMessage,
    HandledResult,
    MessageKind,
    Notice,
    NoticeSource,
    NoticeStatus,
    OutgoingMessage,
)
from fairshare.notice_checks import MAX_NOTICE, draft_problem, warnings_for
from fairshare.outbox import About
from fairshare.record_store import StoreError

SUMMARY_AFTER = timedelta(minutes=30)
WITH_BUTTONS = (NoticeStatus.UNSENT, NoticeStatus.NO_DRAFT)


class Notices:
    def __init__(self, parts: Parts, cases: CaseManager, writer: Writer | None = None) -> None:
        self._parts = parts
        self._store = parts.store
        self._cases = cases
        self._writer = writer
        self._busy: set[str] = set()

    def is_busy(self, key: str) -> bool:
        return key in self._busy

    # --- Finding ---------------------------------------------------------------------------------

    def _versions(self, notice_id: int) -> list[Notice]:
        return sorted(self._store.find(Notice, noticeId=notice_id), key=lambda notice: notice.version)

    def _newest(self, notice_id: int) -> Notice | None:
        return next(reversed(self._versions(notice_id)), None)

    def _newest_of(self, case_id: int) -> Notice | None:
        """The last version of the last notice of a case, whatever its status. No other one can be unsent (BR17.3)."""
        found = self._store.find(Notice, caseId=case_id)
        return max(found, key=lambda notice: (notice.noticeId, notice.version), default=None)

    def _move(self, notice: Notice, status: NoticeStatus, **changes: object) -> Notice:
        return self._store.update(notice.moved(status, **changes))

    # --- Buttons ---------------------------------------------------------------------------------

    def press(self, handled: HandledMessage, version: int | None) -> HandledResult | None:
        """None: the draft counts, and E2 or the timer writes it. Without a version the press has counted
        before, and only what is missing is done."""
        match handled.action:
            case ButtonAction.NOTICE:
                return self._draft(handled.caseId or 0, handled.messageKey)
            case ButtonAction.SEND_NOTICE:
                return self._send(handled, version)
            case ButtonAction.OWN_NOTICE:
                return self._ask_text(handled, version)
        return self._discard(handled, version)

    def has_counted(self, handled: HandledMessage) -> bool:
        """Whether the save that makes this press count is there. Otherwise it must never act later."""
        key = handled.messageKey
        if self._is_answered(key):
            return True
        if handled.action == ButtonAction.NOTICE:
            return self._store.get(Notice, originKey=key) is not None or self._was_shown_again(handled)
        return self._store.get(Notice, endKey=key) is not None

    def undo(self, handled: HandledMessage) -> None:
        """ "Write my own" counts only with its answer. If a stop came before it, nothing waits for a text."""
        chat = self._parts.identity.committee_head_chat
        if handled.action == ButtonAction.OWN_NOTICE and chat:
            awaited = self._parts.waiting.awaited(chat, AwaitedKind.NOTICE_TEXT)
            if awaited and awaited.askedAt >= handled.receivedAt:
                self._store.remove(awaited)

    def _is_answered(self, key: str) -> bool:
        return self._parts.outbox.is_prepared(MessageKind.NOTICE_REPLY, key)

    def _was_shown_again(self, handled: HandledMessage) -> bool:
        key = handled.messageKey
        found = self._store.find(Notice, caseId=handled.caseId or 0)
        return any(self._parts.outbox.is_prepared(MessageKind.NOTICE_PREVIEW, _shown_as(n, key)) for n in found)

    def _reply(self, key: str, case_id: int | None, text: str, buttons: texts.Buttons = ()) -> HandledResult:
        """The answer to a press or a text. The result is for those that could not be used."""
        self._to_head(MessageKind.NOTICE_REPLY, About(key, case_id), text, buttons)
        return HandledResult.REFUSED

    def _to_head(self, kind: MessageKind, about: About, text: str, buttons: texts.Buttons = ()) -> None:
        self._parts.outbox.to_committee_head(kind, about, self._parts.identity.committee_head_chat, text, buttons)

    def _open_file(self, case_id: int) -> CaseFile | None:
        """The case if it is still open (BR17.2). Finishing it has ended its unsent notice otherwise."""
        file = self._cases.finish(case_id)
        return file if file and file.case.state in OPEN_STATES else None

    def _with_buttons(self, handled: HandledMessage, version: int | None) -> tuple[Notice, CaseFile] | None:
        """The version that these buttons are about, if it is the newest one and can still be changed or sent."""
        newest = self._newest(handled.targetNumber or 0)
        file = self._open_file(newest.caseId) if newest else None
        newest = self._newest(handled.targetNumber or 0)  # the end of its case may have ended it just now
        if newest is None or file is None or newest.version != version or newest.status not in WITH_BUTTONS:
            return None
        self._replace_older(newest)
        return newest, file

    def _over(self, handled: HandledMessage) -> HandledResult:
        newest = self._newest(handled.targetNumber or 0)
        return self._reply(handled.messageKey, newest and newest.caseId, texts.notice_over())

    # --- Drafting (workflow 29) ------------------------------------------------------------------

    def _draft(self, case_id: int, key: str) -> HandledResult | None:
        mine = self._store.get(Notice, originKey=key)
        if mine:
            return self._after_drafting(mine)
        if self._is_answered(key):
            return HandledResult.REFUSED
        file = self._cases.finish(case_id)
        if file is None or file.case.state not in OPEN_STATES:
            return self._reply(key, case_id, self._how_it_is(case_id, file))
        newest = self._newest_of(case_id)
        if newest and newest.status == NoticeStatus.DRAFTING:
            return self._reply(key, case_id, texts.being_written(case_id))
        if newest and newest.status in WITH_BUTTONS and self._is_outdated(newest, file):  # also "there is no draft"
            newest = self._move(newest, NoticeStatus.ENDED)
        if newest and newest.status in WITH_BUTTONS:  # BR17.3
            self._show(newest, key)
            return HandledResult.DONE
        number = max((notice.noticeId for notice in self._store.find(Notice)), default=0) + 1
        begun = self._store.insert_once(  # from here on the draft is wanted
            Notice(
                noticeId=number,
                version=1,
                caseId=case_id,
                source=NoticeSource.AI,
                originKey=key,
                basis=_basis(file),
                createdAt=file.now,
            )
        )
        if not _is_known(file):  # nothing to tell a model (BR17.4)
            self._end_draft(begun, None)
            return HandledResult.DONE
        return None

    def _after_drafting(self, notice: Notice) -> HandledResult | None:
        """What became of a draft that a press began: None while it is still wanted."""
        if notice.status == NoticeStatus.DRAFTING:
            return None
        self._complete(notice)
        return HandledResult.DONE

    def _how_it_is(self, case_id: int, file: CaseFile | None) -> str:
        if file and file.case.state == CaseState.JOINED:
            return texts.joined_elsewhere(case_id, self._cases.joining.last_of_chain(case_id))
        return texts.button_refused(case_id, file and file.case, file and file.open_split)

    def advance(self, key: str, ask: bool = True) -> bool:
        """Writes the draft that this press began (E2, or the timer). False if it is being written right now,
        or if the AI model is needed and `ask` is False."""
        with self._store.one_change():
            notice = self._store.get(Notice, originKey=key)
            if notice is None or notice.status != NoticeStatus.DRAFTING:
                if notice:
                    self._complete(notice)
                return True
            if key in self._busy:
                return False
            file = self._open_file(notice.caseId)
            if file is None:
                return True  # its case has ended, and the draft with it (BR17.17)
            if notice.attempts >= MAX_ATTEMPTS or self._writer is None or not _is_known(file):  # BR17.7
                self._end_draft(notice, None)
                return True
            if not ask:
                return False
            self._store.update(replace(notice, attempts=notice.attempts + 1))
            self._busy.add(key)
        try:
            words = self._ask_model(self._writer, file, was_decided=notice.basis.endswith(DECIDED))
            with self._store.one_change():
                now = self._store.get(Notice, originKey=key)
                if now and now.status == NoticeStatus.DRAFTING:  # otherwise nobody wants it any more
                    self._end_draft(now, words)
        finally:
            with self._store.one_change():
                self._busy.discard(key)
        return True

    def _ask_model(self, writer: Writer, file: CaseFile, was_decided: bool) -> str | None:
        """Checked words, or None. Nobody waits for the store meanwhile. The log never names the words."""
        try:
            words = writer.draft_notice(file.case.place, file.case.fault, was_decided)
        except StoreError:
            raise
        except Exception as error:  # noqa: BLE001  the committee head can write all the same
            log_failure("draft notice", error, file.case_id)
            return None
        if words is None:
            return None
        problem = draft_problem(words, self._parts.identity.names())  # BR17.6
        if problem:
            log_failure("draft notice", f"the draft was refused: {problem}", file.case_id)
            return None
        return words.strip()

    def _end_draft(self, notice: Notice, words: str | None) -> None:
        if words is None:
            self._show(self._move(notice, NoticeStatus.NO_DRAFT))
        else:
            text = texts.notice(words, self._decision_line(notice))
            self._show(self._move(notice, NoticeStatus.UNSENT, text=text))

    def _decision_line(self, notice: Notice) -> str | None:
        """Who pays, in the words of the program, if the case was decided when the draft was begun (BR17.5)."""
        file = self._cases.file(notice.caseId) if notice.basis.endswith(DECIDED) else None
        own = self._cases.own_cases.decision(file.case) if file else None
        if own is None or own.decided is None:
            return None
        return texts.notice_decision(own.decided, own.citation, own.all_take_part)

    def _is_outdated(self, notice: Notice, file: CaseFile) -> bool:
        """The case has another proposal, or was decided since. A price and an own text do not count (BR17.10)."""
        return notice.source == NoticeSource.AI and notice.basis != _basis(file)

    def _show(self, notice: Notice, press_key: str | None = None) -> None:
        """The preview, or that there is no draft (BR17.7, BR17.8)."""
        about, case_id = About(_shown_as(notice, press_key), notice.caseId), notice.caseId
        number, version = notice.noticeId, notice.version
        if notice.text is None:
            text, buttons = texts.no_draft(case_id, number, version)
        else:
            count, by_ai = len(self._parts.identity.signed_in()), notice.source == NoticeSource.AI
            warnings = notice.warnings or ()
            text, buttons = texts.notice_preview(case_id, number, version, notice.text, count, by_ai, warnings)
        self._to_head(MessageKind.NOTICE_PREVIEW, about, text, buttons)

    # --- An own text (workflow 31) ---------------------------------------------------------------

    def _ask_text(self, handled: HandledMessage, version: int | None) -> HandledResult:
        """The waiting is saved before the answer; both together count (BR17.9)."""
        key = handled.messageKey
        if self._is_answered(key):
            message = self._store.get(OutgoingMessage, messageId=f"{MessageKind.NOTICE_REPLY}:{key}")
            was_asked = message is not None and message.text == texts.ask_notice(message.caseId or 0)
            return HandledResult.DONE if was_asked else HandledResult.REFUSED
        found = self._with_buttons(handled, version)
        if found is None:
            return self._over(handled)
        notice, _ = found
        chat = self._parts.identity.committee_head_chat or ""
        self._parts.waiting.start(chat, AwaitedKind.NOTICE_TEXT, case_id=notice.caseId)
        self._reply(key, notice.caseId, texts.ask_notice(notice.caseId))
        return HandledResult.DONE

    def is_known_text(self, key: str) -> bool:
        return self._is_answered(key) or self._store.get(Notice, originKey=key) is not None

    def own_text(self, key: str, case_id: int | None, text: str, has_emergency: bool = False) -> HandledResult:
        """The whole notice as it was typed. It becomes the next version, and the older one is replaced."""
        known = self.end_text(key)
        if known or case_id is None:
            return known or HandledResult.REFUSED
        file, newest, words = self._cases.finish(case_id), self._newest_of(case_id), text.strip()
        if file is None or newest is None or newest.status not in NOT_SENT:
            was_sent = newest is not None and newest.status in (NoticeStatus.SENDING, NoticeStatus.FINISHED)
            self._parts.waiting.end(AwaitedKind.NOTICE_TEXT, case_id=case_id)
            return self._reply(key, case_id, texts.notice_text_unused(was_sent, has_emergency))
        length = texts.units(words)
        if length > MAX_NOTICE:  # BR17.14; the waiting goes on
            return self._reply(key, case_id, texts.notice_too_long(length, MAX_NOTICE))
        own = self._store.insert_once(  # from here on this is the notice
            Notice(
                noticeId=newest.noticeId,
                version=newest.version + 1,
                caseId=case_id,
                source=NoticeSource.OWN,
                originKey=key,
                text=texts.notice(words),
                basis=_basis(file),
                status=NoticeStatus.UNSENT,
                warnings=warnings_for(words, has_emergency) or None,
                createdAt=file.now,
            )
        )
        self._complete(own)
        return HandledResult.DONE

    def end_text(self, key: str) -> HandledResult | None:
        """What became of a text that was read before; what is missing is added. None if nothing did."""
        own = self._store.get(Notice, originKey=key)
        if own:
            self._complete(own)
            return HandledResult.DONE
        return HandledResult.REFUSED if self._is_answered(key) else None

    def _replace_older(self, newest: Notice) -> None:
        """A case has one unsent version (BR17.3). A draft that is still being written is not wanted any more."""
        for older in self._versions(newest.noticeId):
            if older.version < newest.version and older.status in NOT_SENT:
                if older.status == NoticeStatus.DRAFTING:
                    older = self._move(older, NoticeStatus.NO_DRAFT)
                self._move(older, NoticeStatus.REPLACED)

    # --- Send and Discard (workflow 30) ----------------------------------------------------------

    def _send(self, handled: HandledMessage, version: int | None) -> HandledResult:
        key = handled.messageKey
        sent = self._store.get(Notice, endKey=key)
        if sent:  # the same press again gets the same result (BR17.11)
            self._complete(sent)
            return HandledResult.DONE
        if self._is_answered(key):
            self._end_outdated(handled)
            return HandledResult.REFUSED
        found = self._with_buttons(handled, version)
        if found is None or found[0].status != NoticeStatus.UNSENT:
            return self._over(handled)
        notice, file = found
        if self._is_outdated(notice, file):
            self._reply(key, notice.caseId, *texts.notice_outdated(notice.caseId))
            self._end_outdated(handled)
            return HandledResult.REFUSED
        recipients = self._parts.identity.signed_in()
        if not recipients:
            return self._reply(key, notice.caseId, texts.nobody_signed_in(notice.caseId))
        now = self._parts.clock.now()
        # From here on it counts and cannot be stopped.
        self._complete(self._move(notice, NoticeStatus.SENDING, sentAt=now, recipients=recipients, endKey=key))
        return HandledResult.DONE

    def _end_outdated(self, handled: HandledMessage) -> None:
        newest = self._newest(handled.targetNumber or 0)
        file = self._cases.file(newest.caseId) if newest and newest.status == NoticeStatus.UNSENT else None
        if newest and file and self._is_outdated(newest, file):
            self._move(newest, NoticeStatus.ENDED)

    def _discard(self, handled: HandledMessage, version: int | None) -> HandledResult:
        key = handled.messageKey
        discarded = self._store.get(Notice, endKey=key)
        if discarded is None:
            if self._is_answered(key):
                return HandledResult.REFUSED
            found = self._with_buttons(handled, version)
            if found is None:
                return self._over(handled)
            discarded = self._move(found[0], NoticeStatus.DISCARDED, endKey=key)
        self._parts.waiting.end(AwaitedKind.NOTICE_TEXT, case_id=discarded.caseId)
        self._add_line(discarded, EventAction.NOTICE_DISCARDED, None)
        self._reply(key, discarded.caseId, texts.notice_discarded(discarded.caseId))
        return HandledResult.DONE

    def _add_line(self, notice: Notice, action: EventAction, reason: str | None) -> None:
        """Who acted and how many get it, never the text (BR17.19)."""
        file = self._cases.file(notice.caseId)
        if file:
            file.add_event(action, ActorRole.COMMITTEE_HEAD, _line_about(notice), reason=reason)

    # --- Finishing (workflow 9) ------------------------------------------------------------------

    def complete(self, notice_id: int, version: int) -> None:
        """What is missing of one version. Only the AI model is left to `advance`, and a notice whose case has
        ended to the case (BR17.17)."""
        notice = self._store.get(Notice, noticeId=notice_id, version=version)
        if notice and notice.status == NoticeStatus.DRAFTING:
            if notice.attempts >= MAX_ATTEMPTS and not self.is_busy(notice.originKey):
                self._end_draft(notice, None)
        elif notice:
            self._complete(notice)

    def _complete(self, notice: Notice) -> None:
        if notice.status in WITH_BUTTONS:
            if self._parts.outbox.is_prepared(MessageKind.NOTICE_PREVIEW, _shown_as(notice)):
                return
            if notice.source == NoticeSource.OWN:
                self._replace_older(notice)
                self._parts.waiting.end(AwaitedKind.NOTICE_TEXT, case_id=notice.caseId)
            self._show(notice)
        elif notice.status == NoticeStatus.SENDING:
            if notice.endKey:  # the answer to the press of Send
                text = texts.notice_on_its_way(notice.caseId, len(notice.recipients or ()))
                self._reply(notice.endKey, notice.caseId, text)
            self._deliver(notice)
            self._sum_up(notice)

    def _deliver(self, notice: Notice) -> None:
        """One copy for each recipient that was fixed with Send (BR17.12), then the line in the history. After
        that line no copy is added, so nobody gets one late."""
        file = self._cases.file(notice.caseId)
        if file is None or file.event_id(EventAction.NOTICE_SENT, _line_about(notice)) in file.events:
            return
        for resident_id in notice.recipients or ():
            chat = self._parts.identity.account_of(resident_id)
            if chat is None:
                log_failure("tell resident", "the resident has no linked account", notice.caseId)
                continue
            about = About(_copy_for(notice, resident_id), notice.caseId)
            self._parts.outbox.to_resident(MessageKind.NOTICE, about, chat, notice.text or "")
        self._add_line(notice, EventAction.NOTICE_SENT, texts.notice_history(len(notice.recipients or ())))

    def sum_up(self, notice_id: int, version: int) -> None:
        """After a delivery result. The tables are read only when the summary is due."""
        notice = self._store.get(Notice, noticeId=notice_id, version=version)
        if notice and notice.status == NoticeStatus.SENDING and self._counts(notice):
            self._complete(notice)

    def _sum_up(self, notice: Notice) -> None:
        """One summary, then the end (BR17.13). Copies that are still being tried go on."""
        counts, about = self._counts(notice), About(_shown_as(notice), notice.caseId)
        if counts is None:
            return
        self._to_head(MessageKind.NOTICE_SUMMARY, about, texts.notice_summary(notice.caseId, *counts))
        if self._parts.outbox.is_prepared(MessageKind.NOTICE_SUMMARY, about.cause):
            self._move(notice, NoticeStatus.FINISHED, summaryAt=self._parts.clock.now())

    def _counts(self, notice: Notice) -> tuple[int, int, int] | None:
        """Delivered, failed, and still being tried; None while it is too early to say."""
        found = [
            self._store.get(OutgoingMessage, messageId=f"{MessageKind.NOTICE}:{_copy_for(notice, resident_id)}")
            for resident_id in notice.recipients or ()
        ]
        states = [message.status if message else DeliveryStatus.FAILED for message in found]
        delivered, failed = states.count(DeliveryStatus.DELIVERED), states.count(DeliveryStatus.FAILED)
        trying = len(states) - delivered - failed
        is_late = notice.sentAt is not None and self._parts.clock.now() >= notice.sentAt + SUMMARY_AFTER
        return None if trying and not is_late else (delivered, failed, trying)


DECIDED = ":decided"


def _basis(file: CaseFile) -> str:
    """The proposal of the case, and whether it is decided (BR17.10)."""
    is_decided = file.case.state == CaseState.DECIDED
    return f"{file.case.currentProposalId or 'none'}{DECIDED if is_decided else ':open'}"


def _is_known(file: CaseFile) -> bool:
    return file.case.place in NOTICE_PLACES and file.case.fault in NOTICE_FAULTS


def _shown_as(notice: Notice, press_key: str | None = None) -> str:
    """What makes a preview or a summary unique; a preview that is shown again also has the key of the press."""
    return ":".join([str(notice.noticeId), str(notice.version), *([press_key] if press_key else [])])


def _copy_for(notice: Notice, resident_id: str) -> str:
    return f"{notice.noticeId}:{notice.version}:{resident_id}"


def _line_about(notice: Notice) -> str:
    return f"notice-{notice.noticeId}"
