"""Puts the parts together. The API and the tests use the same assembly."""

from collections.abc import Callable
from dataclasses import dataclass

from fairshare.ai_assistant import Reader
from fairshare.building_records import BuildingRecords
from fairshare.case_manager import CaseManager, Parts
from fairshare.case_manager.payers import Suggester
from fairshare.clock import Clock
from fairshare.conversation_router import ConversationRouter
from fairshare.identity import Fingerprints, Identity, SignIn, in_a_thread, new_code
from fairshare.mailer import Mailer, NoMailer
from fairshare.open_work import OpenWork
from fairshare.outbox import Outbox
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
    router = ConversationRouter(parts, cases, sign_in)
    return Service(store, router, OpenWork(parts, cases, router), outbox, identity)
