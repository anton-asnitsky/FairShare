"""Puts the parts together. The API and the tests use the same assembly."""

from collections.abc import Callable
from dataclasses import dataclass

from fairshare.ai_assistant import Picker, Reader, Writer
from fairshare.building_records import BuildingRecords
from fairshare.case_manager import CaseManager, Parts
from fairshare.case_manager.payers import Suggester
from fairshare.clock import Clock
from fairshare.conversation_router import ConversationRouter
from fairshare.daily_reminder import DailyReminder
from fairshare.document_search import DocumentSearch
from fairshare.identity import Fingerprints, Identity, SignIn, in_a_thread, new_code
from fairshare.incoming_texts import IncomingTexts
from fairshare.mailer import Mailer, NoMailer
from fairshare.notices import Notices
from fairshare.open_work import OpenWork
from fairshare.outbox import Outbox
from fairshare.question_desk import QuestionDesk
from fairshare.record_store import RecordStore
from fairshare.waiting import Waiting


@dataclass(frozen=True)
class Service:
    store: RecordStore
    router: ConversationRouter
    open_work: OpenWork
    outbox: Outbox
    identity: Identity


def build_service(
    store: RecordStore,
    clock: Clock,
    committee_head: str,
    reader: Reader,
    first_case_number: int = 1,
    suggester: Suggester | None = None,
    fingerprint_key: str = "",  # without one, nobody can sign in with a code
    mailer: Mailer | None = None,
    make_code: Callable[[], str] = new_code,
    in_background: Callable[[Callable[[], None]], None] = in_a_thread,
    search: DocumentSearch | None = None,  # without one, or without a picker, document questions are refused
    picker: Picker | None = None,
    writer: Writer | None = None,  # without one, the committee head writes every notice
) -> Service:
    identity = Identity(store, committee_head)
    outbox = Outbox(store, clock, identity.committee_head_chat)
    parts = Parts(
        store,
        clock,
        identity,
        BuildingRecords(store),
        outbox,
        reader,
        Waiting(store, clock),
        first_case_number=first_case_number,
        suggester=suggester,
    )
    cases = CaseManager(parts)
    sign_in = SignIn(store, clock, Fingerprints(fingerprint_key), mailer or NoMailer(), make_code, in_background)
    incoming, questions = IncomingTexts(parts, cases), QuestionDesk(parts, cases, search, picker)
    notices = Notices(parts, cases, writer)
    router = ConversationRouter(parts, cases, sign_in, incoming, questions, notices)
    refresh_search = search.refresh_in_background if search else None
    reminder = DailyReminder(parts, cases)
    open_work = OpenWork(parts, cases, router, incoming, notices, reminder, refresh_search)
    return Service(store, router, open_work, outbox, identity)
