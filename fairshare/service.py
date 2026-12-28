"""Puts the parts together. The API and the tests use the same assembly."""

from dataclasses import dataclass

from fairshare.ai_assistant import Reader
from fairshare.building_records import BuildingRecords
from fairshare.case_manager import CaseManager, Parts
from fairshare.clock import Clock
from fairshare.conversation_router import ConversationRouter
from fairshare.identity import Identity
from fairshare.open_work import OpenWork
from fairshare.outbox import Outbox
from fairshare.record_store import RecordStore


@dataclass(frozen=True)
class Service:
    store: RecordStore
    router: ConversationRouter
    open_work: OpenWork
    outbox: Outbox
    identity: Identity


def build_service(store: RecordStore, clock: Clock, committee_head: str, reader: Reader) -> Service:
    identity = Identity(store, committee_head)
    outbox = Outbox(store, clock, identity.committee_head_chat)
    parts = Parts(store, clock, identity, BuildingRecords(store), outbox, reader)
    cases = CaseManager(parts)
    router = ConversationRouter(parts, cases)
    return Service(store, router, OpenWork(parts, cases, router), outbox, identity)
