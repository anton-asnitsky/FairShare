"""The world of the first release's tests, with questions, the real search on pretended numbers, and a picker."""

from functools import cache

from fairshare.ai_assistant import Picked, Reading
from fairshare.building_records import BuildingRecords
from fairshare.document_search import DocumentSearch
from fairshare.model import IncomingText, Question, StoreName
from fairshare.record_store import RecordStore
from fairshare.record_store.memory import MemoryStore
from fairshare.service import build_service
from tests.u1.helpers import account, loaded_store
from tests.u1.world import reading
from tests.u2.world import FINGERPRINT_KEY
from tests.u2.world import World as SecondWorld
from tests.u3.numbers import PretendedNumbers

ME, OTHER = account(4), account(7)


def asking(kind, place="unknown", fault="unknown", price=None, fault_too="no", **more):
    """What the model says about a question."""
    values = {"place_apartment": None, "urgency": "unknown", **more}
    return Reading(fault_too, "yes", place, fault=fault, question_kind=kind, price_words=price, **values)


def unsure(place="unknown", fault="unknown", **more):
    return Reading("unsure", "unsure", place, None, fault, "unknown", **more)


GATE = "Who pays for the parking gate?"
WARRANTY = "Who repairs leaks in the roof?"
GARDEN_PIPES = "Who pays for burst garden pipes?"
MINE = "What became of my reports?"
ROOF_4400 = "How much if the roof costs 4400?"
ROOF_PART = "What is my part of a roof repair?"
BOTH = "The roof leaks, who pays?"

QUESTIONS = {
    GATE: asking("document", "parking", "brokenDoorOrGate"),
    WARRANTY: asking("document", "roof", "leak"),
    GARDEN_PIPES: asking("document", "garden", "burstPipe"),
    MINE: asking("ownReports"),
    ROOF_4400: asking("possibleShare", "roof", "leak", "4400"),
    ROOF_PART: asking("possibleShare", "roof"),
    "Tell me a joke": asking("other"),
    BOTH: asking("document", "roof", "leak", fault_too="yes"),
    "Lift?": unsure("lift"),
    "Roof?": unsure("roof", "leak", question_kind="document"),
    "The lift is broken": None,
    "A leak, maybe?": unsure(fault="leak"),
}


class PretendedPicker:
    """Stands in for the model that picks a clause: the first one with these words in it."""

    def __init__(self):
        self.asked = []
        self.words = "parking gate is shared by the apartments"
        self.answer = self.find
        self.meanwhile = lambda: None

    def find(self, clauses):
        numbers = [number for number, clause in enumerate(clauses, 1) if self.words in clause.text]
        return Picked(numbers[0] if numbers else None, self.words)

    def pick(self, question, clauses):
        self.asked.append((question, list(clauses)))
        self.meanwhile()
        return self.answer(clauses)


@cache
def _loaded():
    return loaded_store()


def copied_store():
    """Loading takes most of the time, so the loaded stores are copied."""
    copies = []
    for loaded in (_loaded().tables, _loaded().private):
        copy = MemoryStore(StoreName(loaded.name))
        for name, rows in loaded.tables.items():
            copy.tables[name] = {f"loaded {row_id}": dict(row) for row_id, row in rows.items()}
        copies.append(copy)
    return RecordStore(*copies)


class World(SecondWorld):
    def __init__(self, store=None, **options):
        self.numbers = PretendedNumbers()
        self.picker = PretendedPicker()
        super().__init__(store or copied_store(), **options)
        self.reader.answers.update(QUESTIONS)

    def restart(self):
        self.search = DocumentSearch(BuildingRecords(self.store), self.numbers, lambda work: work())
        self.service = build_service(
            self.store,
            self.clock,
            self.head,
            self.reader,
            self.first_case_number,
            self.suggester,
            fingerprint_key=FINGERPRINT_KEY,
            mailer=self.mailer,
            make_code=self.next_code,
            in_background=lambda work: self.in_background(work),
            search=self.search,
            picker=self.picker,
            **self.more_parts(),
        )
        self.service.open_work.at_start()
        self.search.refresh()

    def more_parts(self):
        """What the tests of a later unit add to the service."""
        return {}

    def ask(self, text, account=ME, reading_=None, key=None):
        """Writes a question and gives the reply, or None."""
        if reading_:
            self.reader.answers[text] = reading_
        key = self._key(key)
        self.write(account, text, key)
        return self.reply_to(key)

    def reply_to(self, key):
        kinds = ("answer", "questionRefused", "questionLimit")
        found = [m for m in self.messages() if m.messageId in [f"{kind}:{key}" for kind in kinds]]
        assert len(found) <= 1, "more than one reply"
        return found[0].text if found else None

    def text(self, key):
        return self.store.get(IncomingText, messageKey=key)

    def questions(self):
        return [(question.kind, question.result) for question in self.all(Question)]

    def decided_roof(self, sender=ME, price="4400"):
        """Case 1, shared and confirmed."""
        self.shown_shares(sender, price)
        self.press("confirm:1:1")
        assert self.case(1).state == "decided"


__all__ = ["ME", "OTHER", "World", "asking", "reading", "unsure"]
