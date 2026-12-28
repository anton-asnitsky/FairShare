"""The world of piece 1's tests, with corrections, a pretended larger model, and E2 after a press."""

from dataclasses import replace

from fairshare.case_manager.payers import Finding, unclear
from fairshare.conversation_router import Message, Result
from fairshare.identity import Fingerprints
from fairshare.model import Draft, ProposalSource, Resident, SignInCode, UnclearReason
from fairshare.service import build_service
from tests.u1.helpers import HEAD, STRANGER
from tests.u1.world import World as FirstWorld
from tests.u1.world import reading

FINGERPRINT_KEY = "invented-key-of-the-tests"
NO_DOCUMENT = unclear(UnclearReason.NO_DOCUMENT)
SUGGESTED = Finding(
    payer="shared",
    reason="The bylaws name it.",
    source=ProposalSource.AI_SUGGESTION,
    clauseId="bylaws:2:4.1",
    quote="Invented words of a clause.",
)

MORE_READINGS = {
    "Pests in the lobby": reading("lobby", "pests"),
    "The roof is leaking badly": reading("roof", "leak", urgency="urgent"),
    "A crack in the roof": reading("roof", "wallCrack"),
    "A pipe burst in apartment 2": reading("insideApartment", "burstPipe", 2),
    "A pipe burst in apartment 7": reading("insideApartment", "burstPipe", 7),
    "A drain is blocked in apartment 2": reading("insideApartment", "blockedDrain", 2),
}


class PretendedSuggester:
    """Stands in for step 12. `meanwhile` is what others do while the model is thinking."""

    def __init__(self):
        self.asked = []
        self.answer = NO_DOCUMENT
        self.meanwhile = lambda: None

    def suggest(self, place, fault, received_at):
        self.asked.append((place, fault))
        self.meanwhile()
        return self.answer


def address(apartment):
    """The invented address of the resident of this apartment."""
    return f"resident{apartment}@mail.example"


class PretendedMailer:
    """Keeps the emails. `meanwhile` is what happens while Google is thinking."""

    def __init__(self):
        self.sent = []
        self.meanwhile = lambda: None

    def send_code(self, address, code):
        self.meanwhile()
        self.sent.append((address, code))
        return True


class World(FirstWorld):
    def __init__(self, store=None, head=HEAD, clock=None, suggester=None, first_case_number=1):
        self.mailer = PretendedMailer()
        self.in_background = lambda work: work()
        self.suggester = suggester
        self.first_case_number = first_case_number
        super().__init__(store, head, clock)
        self.reader.answers.update(MORE_READINGS)

    def restart(self):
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
        )
        self.service.open_work.at_start()

    def do(self, value, key=None, account=HEAD):
        """A press, and E2 if there is more work, as the flow does it."""
        key = self._key(key)
        result = self.press(value, account, key)
        if result is Result.MORE_WORK:
            assert self.service.router.carry_on(key)
            return Result.DONE
        return result

    def say(self, text, key=None, at=None):
        """A text of the committee head, and E2."""
        return self.write(HEAD, text, key, at)

    def next_code(self):
        """Known in advance, so that a run with a stop can be compared with one without."""
        return f"{100001 + len(self.all(SignInCode))}"

    def register_addresses(self):
        """As if the private file had been loaded."""
        fingerprints = Fingerprints(FINGERPRINT_KEY)
        for resident in self.all(Resident):
            fingerprint = fingerprints.of_address(address(resident.apartmentNumber))
            self.store.update(replace(resident, emailFingerprint=fingerprint))

    def emergency(self, key, content="I smell gas", account=STRANGER, at=None, alerted_at=None):
        """E8."""
        message = Message(key, account, at or self.clock.now(), text=content)
        self.service.router.save_emergency(message, alerted_at)

    def open_case(self, emergency, key=None, account=HEAD, alert_text=""):
        """The button "Open a case" on the alert of this emergency."""
        value = f"open:{emergency}"
        message = Message(self._key(key), account, self.clock.now(), button=value, alert_text=alert_text)
        return self.service.router.submit(message)

    # Shortcuts

    def choose_place(self, place, fault, case=1, number=1, apartment=None):
        """All presses of "Place and fault". Gives the last result."""
        about = f"{case}:{number}"
        steps = [f"correct:{about}", f"fixplace:{about}", f"setplace:{about}:{place}"]
        steps += [f"setapt:{about}:{apartment}"] if apartment else []
        for step in steps:
            assert self.do(step) is Result.DONE, step
        return self.do(f"setfault:{about}:{fault}")

    def choose_payer(self, payer, case=1, number=1, apartment=None):
        about = f"{case}:{number}"
        steps = [f"correct:{about}", f"fixpayer:{about}", f"setpayer:{about}:{payer}"]
        steps += [f"setapt:{about}:{apartment}"] if apartment else []
        return [self.do(step) for step in steps][-1]

    def draft(self, case=1):
        return self.store.get(Draft, caseId=case)

    def all_corrected(self):
        return "corrected" in self.history()

    def newest(self, kind):
        return self.messages(kind)[-1].text

    def about_case(self, number=1):
        """State, place, apartment and fault."""
        case = self.case(number)
        return case.state, case.place, case.placeApartment, case.fault
