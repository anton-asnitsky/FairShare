"""Finishing open work: at the start and with every timer call (workflow 9, BR11.4). The
timer also looks if the daily reminder is due (workflow 33)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from time import monotonic

from fairshare.case_manager import CaseFile, CaseManager, NextStep, Parts, needs_payer, next_step
from fairshare.conversation_router import ConversationRouter, attempt
from fairshare.daily_reminder import DailyReminder
from fairshare.incoming_texts import IncomingTexts
from fairshare.model import (
    NOT_SENT,
    AwaitedInput,
    AwaitedKind,
    Case,
    CaseState,
    Draft,
    HandledMessage,
    HandledStatus,
    IncomingText,
    Meaning,
    Notice,
    NoticeStatus,
    Report,
    Split,
    SplitStatus,
    TextRoute,
    TextStatus,
)
from fairshare.notices import Notices
from fairshare.record_store import DamagedData

LEFT_ALONE = timedelta(minutes=1)  # newer work may still be under way
GRACE = timedelta(minutes=2)  # a text sent in time may arrive late (BR4.4)
FINAL = (CaseState.CLOSED, CaseState.REJECTED, CaseState.JOINED)
PRESSES = (Meaning.BUTTON, Meaning.NOTICE_BUTTON)  # they end in a way of their own
ASK_TIME = 15.0  # seconds in which another item may begin after a failed one; one takes up to 30, the flow waits 50


@dataclass(frozen=True)
class Item:
    """Open work that needs an AI model."""

    about: str | int  # the key of a text or the number of a case
    step: str
    case_id: int | None
    work: Callable[[], bool]


class OpenWork:
    def __init__(
        self,
        parts: Parts,
        cases: CaseManager,
        router: ConversationRouter,
        incoming: IncomingTexts,
        notices: Notices,
        reminder: DailyReminder,
        refresh_search: Callable[[], None] | None = None,
        seconds: Callable[[], float] = monotonic,
    ) -> None:
        self._seconds = seconds
        self._failed: set[str | int] = set()  # items that need an AI model and did not go on the last time
        self._parts = parts
        self._store = parts.store
        self._cases = cases
        self._router = router
        self._incoming = incoming
        self._notices = notices
        self._reminder = reminder
        self._refresh_search = refresh_search
        self._started_at = parts.clock.now()
        self._complete: set[int] = set()  # final cases in which nothing was missing; only this process writes

    def at_start(self) -> None:
        """Everything except the AI model, so that calls are accepted soon."""
        self._run(at_start=True)

    def timer(self) -> tuple[int, int]:
        """E4: how many items were finished, and how many are left."""
        if self._refresh_search:  # it looks whether the clauses have changed, and never waits for the local model
            attempt("build index", None, self._refresh_search)
        finished = self._run(at_start=False)
        attempt("reminder", None, self._reminder.check)  # before the AI model, which can take long (NFR30)
        return finished + self._ask_a_model(), self._count_left()

    def _ask_a_model(self) -> int:
        """One item that needs an AI model. If it fails, the next one has its turn while there is time, and
        the failed one goes last from then on."""
        items, end, finished = self._items(), self._seconds() + ASK_TIME, 0
        self._failed &= {item.about for item in items}
        for item in sorted(items, key=lambda item: item.about in self._failed):
            if self._seconds() >= end:
                break
            went_on: list[bool] = []
            finished += self._count(item.step, item.case_id, lambda item=item, w=went_on: w.append(item.work()))
            if went_on == [True]:
                self._failed.discard(item.about)
                break
            self._failed.add(item.about)
        return finished

    def _items(self) -> list[Item]:
        """First the texts, then the drafts of notices, then the cases that wait for a payer. Each list is
        read by itself."""
        items: list[Item] = []
        attempt("find open texts", None, lambda: items.extend(map(self._text_item, self._texts_to_ask())))
        attempt("find open notices", None, lambda: items.extend(map(self._notice_item, self._notices_to_draft())))
        attempt("find open cases", None, lambda: items.extend(map(self._case_item, self._to_advance())))
        return items

    def _text_item(self, key: str) -> Item:
        return Item(key, "finish text", None, lambda: self._router.advance_text(key))

    def _notice_item(self, notice: Notice) -> Item:
        key = notice.originKey
        return Item(key, "draft notice", notice.caseId, lambda: self._router.advance_notice(key))

    def _case_item(self, case_id: int) -> Item:
        return Item(case_id, "find payer", case_id, lambda: self._cases.progress.advance(case_id))

    def _run(self, at_start: bool) -> int:
        """Each case, message or report is one change of its own, so that a new message never waits
        for all of them. What was found before is therefore looked up again inside its change."""
        finished = 0
        parts = (
            self._all_cases,
            self._messages,
            self._texts,
            self._waitings,
            self._unfinished_notices,
            self._drafts,
            self._reports,
            self._failed_deliveries,
        )
        for part in parts:
            counts: list[int] = []
            attempt("finish open work", None, lambda part=part, counts=counts: counts.append(part(at_start)))
            finished += sum(counts)
        return finished

    def _try(self, step: str, case_id: int | None, work: Callable[[], object]) -> int:
        """Does the work as one change. 1 if something had to be changed."""
        with self._store.one_change():
            return self._count(step, case_id, work)

    def _count(self, step: str, case_id: int | None, work: Callable[[], object]) -> int:
        """The same for work that takes the lock itself, because it may ask the AI model in between."""
        before = self._store.writes
        attempt(step, case_id, work)
        return int(self._store.writes > before)

    # --- The parts -------------------------------------------------------------------------------

    def _all_cases(self, at_start: bool) -> int:
        if at_start:  # nobody else can change anything yet, so one read of each table is enough
            try:
                return self._all_at_once(self._cases.all_files())
            except DamagedData:  # slower, but only the damaged case is left out
                pass
        numbers = [case.caseId for case in self._store.find(Case) if case.caseId not in self._complete]
        return sum(self._try("finish case", n, lambda n=n: self._finish_case(self._cases.file(n))) for n in numbers)

    def _all_at_once(self, files: list[CaseFile]) -> int:
        finished, is_fresh = 0, True
        for file in files:
            now = file if is_fresh else self._cases.file(file.case_id)
            # Joining and correcting also change other cases, so those are read again.
            alone = now is not None and now.case.state != CaseState.JOINED and now.draft is None
            changed = self._try("finish case", file.case_id, lambda now=now: self._finish_case(now))
            is_fresh = is_fresh and (alone or not changed)
            finished += changed
        return finished

    def _finish_case(self, file: CaseFile | None) -> None:
        if file is None:
            return
        before = self._store.writes
        self._cases.recovery.complete(file)
        if needs_payer(file):  # as far as it goes without the AI model
            self._cases.progress.advance(file.case_id, ask=False)
        # Without a committee head some messages could not be prepared, so nothing counts as complete.
        if file.case.state in FINAL and self._store.writes == before and self._parts.identity.committee_head_chat:
            self._complete.add(file.case_id)

    def _messages(self, _: bool) -> int:
        """Texts wait a minute, also at the start: the flow may still send them again."""
        finished = 0
        limit = self._parts.clock.now() - LEFT_ALONE
        for handled in self._store.find(HandledMessage, status=HandledStatus.OPEN):
            if handled.receivedAt <= limit and handled.meaning not in PRESSES:
                finished += self._try("finish message", handled.caseId, lambda h=handled: self._finish_message(h))
        return finished + self._count("finish presses", None, self._router.finish_presses)

    def _finish_message(self, found: HandledMessage) -> None:
        handled = self._store.get(HandledMessage, messageKey=found.messageKey)
        if handled and handled.status == HandledStatus.OPEN:
            self._router.finish_left_over(handled)

    def _texts(self, at_start: bool) -> int:
        """Texts as far as they go without an AI model, and those that nobody answered with a button."""
        now, finished = self._parts.clock.now(), 0
        may_close = not at_start and now >= self._started_at + GRACE
        for text in self._incoming.unfinished():
            is_over = may_close and text.expiresAt is not None and now > text.expiresAt + GRACE
            if text.status == TextStatus.ASKED and is_over:  # BR12.7
                finished += self._try("end choice", None, lambda key=text.messageKey: self._incoming.end_choice(key))
            finished += self._count(
                "finish text", None, lambda key=text.messageKey: self._router.advance_text(key, ask=False)
            )
        return finished + self._try("empty message", None, self._incoming.empty_messages)

    def _waitings(self, at_start: bool) -> int:
        now = self._parts.clock.now()
        may_close = not at_start and now >= self._started_at + GRACE
        finished = 0
        for awaited in self._store.find(AwaitedInput):
            is_over = may_close and now > awaited.expiresAt + GRACE
            ends = {
                AwaitedKind.PRICE: self._end_price,
                AwaitedKind.PLACE: self._end_place,
                AwaitedKind.NOTICE_TEXT: self._end_notice_text,
            }
            end = ends.get(AwaitedKind(awaited.kind), self._end_change)
            finished += self._try("end waiting", awaited.caseId, lambda end=end, a=awaited, over=is_over: end(a, over))
        return finished

    def _end_change(self, awaited: AwaitedInput, is_over: bool) -> None:
        """A reason or shares: only while a change waits for them. Ends without a message (BR8.21)."""
        if not self._is_there(awaited):
            return
        case_id = awaited.caseId or 0
        draft = self._parts.waiting.draft(case_id)
        if draft is None or draft.decidedAt is not None:
            self._store.remove(awaited)
        elif is_over:
            self._parts.waiting.end_change(case_id)

    def _end_notice_text(self, awaited: AwaitedInput, is_over: bool) -> None:
        """It ends without a message, and the notice stays as it is. Until its time is over it goes on, also
        after Send, so that a late text is not taken for a report (BR17.9)."""
        if is_over and self._is_there(awaited):
            self._store.remove(awaited)

    def _unfinished_notices(self, at_start: bool) -> int:
        """Previews, copies, history lines and summaries that are missing. A draft waits for its turn below."""
        finished = 0
        for notice in self._store.find(Notice):
            if notice.status in (*NOT_SENT, NoticeStatus.SENDING):
                about = notice.noticeId, notice.version
                finished += self._try("finish notice", notice.caseId, lambda a=about: self._notices.complete(*a))
        return finished

    def after_delivery(self) -> None:
        """E6: a summary may be due now (BR17.13)."""
        for notice in self._store.find(Notice, status=NoticeStatus.SENDING):
            about = notice.noticeId, notice.version
            self._try("finish notice", notice.caseId, lambda a=about: self._notices.sum_up(*a))

    def _drafts(self, at_start: bool) -> int:
        """Changes that were begun and left, or that their case no longer allows (BR8.15)."""
        may_close = not at_start and self._parts.clock.now() >= self._started_at + GRACE
        finished = 0
        for draft in self._store.find(Draft, decidedAt=None):
            finished += self._try("end change", draft.caseId, lambda d=draft: self._end_draft(d.caseId, may_close))
        return finished

    def _end_draft(self, case_id: int, may_close: bool) -> None:
        draft, file = self._parts.waiting.draft(case_id), self._cases.file(case_id)
        if draft is None or draft.decidedAt is not None:
            return
        is_over = may_close and self._parts.clock.now() > draft.expiresAt + GRACE
        if is_over or file is None or not file.allows(draft):
            self._parts.waiting.end_change(case_id)

    def _is_there(self, awaited: AwaitedInput) -> bool:
        """False if it was answered, or asked again, since the list was read."""
        now = self._store.get(AwaitedInput, telegramAccount=awaited.telegramAccount, kind=awaited.kind)
        return now == awaited

    def _end_price(self, awaited: AwaitedInput, is_over: bool) -> None:
        if not self._is_there(awaited):
            return
        file = self._cases.file(awaited.caseId or 0)
        if is_over or file is None or not self._cases.prices.accepts_price(file):
            self._store.remove(awaited)

    def _end_place(self, awaited: AwaitedInput, is_over: bool) -> None:
        if not self._is_there(awaited):
            return
        report_id = awaited.reportId or ""
        if not self._cases.reports.waits_for_place(report_id):
            self._store.remove(awaited)
        elif is_over and not self._incoming.holds_place_open(report_id):
            report = self._store.get(Report, reportId=awaited.reportId)
            if report:
                self._router.close_question(report)

    def _reports(self, _: bool) -> int:
        """Reports with a missing question or a missing case. One from an older backup that nobody has
        read gets a case without a reading."""
        reports = [r for r in self._store.find(Report, caseId=None) if next_step(r) is not NextStep.NOTHING]
        return sum(
            self._count("finish report", None, lambda r=report: self._router.advance(r.reportId, ask=False))
            for report in reports
        )

    def _failed_deliveries(self, _: bool) -> int:
        chat = self._parts.identity.committee_head_chat
        return self._try("report delivery", None, lambda: self._parts.outbox.report_failures(chat))

    # --- What is left ----------------------------------------------------------------------------

    def _texts_to_ask(self) -> list[str]:
        """The keys of texts to sort and questions to answer, oldest first. New ones are being worked on by
        their own call. Damaged data about one text leaves out only that one."""
        limit = max(self._parts.clock.now() - LEFT_ALONE, self._started_at)
        found: list[str] = []
        for text in self._incoming.unfinished():
            if text.receivedAt <= limit and _needs_a_model(text) and not self._router.is_busy(text.messageKey):
                attempt("find open texts", None, lambda text=text: found.extend(self._if_its_turn(text)))
        return found

    def _if_its_turn(self, text: IncomingText) -> list[str]:
        return [] if self._incoming.waits_for_earlier(text) else [text.messageKey]

    def _notices_to_draft(self) -> list[Notice]:
        """Drafts whose own call was cut off, the oldest first. New ones are being written by it."""
        limit = max(self._parts.clock.now() - LEFT_ALONE, self._started_at)
        found = self._store.find(Notice, status=NoticeStatus.DRAFTING)
        return [n for n in found if n.createdAt <= limit and not self._notices.is_busy(n.originKey)]

    def _to_advance(self) -> list[int]:
        """Cases that wait for the AI model to find the payer, oldest first (workflow 9). The timer
        asks for one of them at a time; new ones are being worked on by their own call."""
        limit = max(self._parts.clock.now() - LEFT_ALONE, self._started_at)
        decided = {draft.caseId: draft.decidedAt for draft in self._decided_drafts()}
        opened = {case.caseId: case.openedAt for case in self._store.find(Case, currentProposalId=None)}
        since = {**opened, **decided}
        waiting = [case_id for case_id, at in since.items() if at and at <= limit]
        return [n for n in sorted(waiting) if not self._cases.progress.is_busy(n)]

    def _decided_drafts(self) -> list[Draft]:
        return [draft for draft in self._store.find(Draft) if draft.decidedAt is not None]

    def _count_left(self) -> int:
        open_messages = self._store.find(HandledMessage, status=HandledStatus.OPEN)
        stopped = self._store.find(Split, status=SplitStatus.CONFIRMING)
        without_proposal = self._store.find(Case, currentProposalId=None)
        return len(open_messages) + len(stopped) + len(self._decided_drafts()) + len(without_proposal)


def _needs_a_model(text: IncomingText) -> bool:
    """Any other decided text is carried out without one (`_texts`)."""
    return text.status == TextStatus.NEW or (text.status, text.route) == (TextStatus.DECIDED, TextRoute.QUESTION)
