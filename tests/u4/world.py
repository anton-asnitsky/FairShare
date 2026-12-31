"""The world of the earlier tests, with a pretended model that drafts notices."""

from fairshare.model import Notice, TelegramLink
from fairshare.outbox import Outcome
from tests.u1.helpers import HEAD, account
from tests.u3.world import World as ThirdWorld

ME, OTHER = account(4), account(7)
WORDS = "There is a leak in the roof. The committee is dealing with it."
OWN = "The water is off on Tuesday morning. Please fill a bucket."
FIRST_LINES = "To the resident\nNotice from the building committee\n"


class PretendedWriter:
    """Stands in for the everyday model. `meanwhile` is what others do while it is thinking."""

    def __init__(self):
        self.asked = []
        self.answer = WORDS
        self.meanwhile = lambda: None

    def draft_notice(self, place, fault, is_decided):
        self.asked.append((place, fault, is_decided))
        self.meanwhile()
        return self.answer


class World(ThirdWorld):
    def __init__(self, store=None, **options):
        self.writer = PretendedWriter()
        super().__init__(store, **options)

    def more_parts(self):
        return {"writer": self.writer}

    def notices(self):
        """Number, version and status of each."""
        return [(notice.noticeId, notice.version, notice.status) for notice in self.all(Notice)]

    def notice(self, number=1, version=1):
        return self.store.get(Notice, noticeId=number, version=version)

    def reply(self):
        """The newest answer to a press or a text about a notice, without its first line."""
        return self.newest("noticeReply").partition("\n")[2]

    def copies(self):
        """Who has a prepared copy of a notice, and its text."""
        return {message.recipientChat: message.text for message in self.messages("notice")}

    def own_notice(self, text=OWN, case=1):
        """Draft, Write my own, and the text. Gives the values of Send, Write my own and Discard."""
        self.do(f"notice:{case}")
        assert self.do(self.buttons("noticePreview")[-2]) == "done"
        assert self.say(text) == "done"
        return self.buttons("noticePreview")

    def unlink(self, *apartments):
        for link in self.all(TelegramLink):
            if link.telegramAccount in [account(number) for number in apartments]:
                self.store.remove(link)

    def deliver(self, outcomes=None):
        """The rounds of the flow, with everything that the API does after a result (E5, E6). `outcomes` says
        what happens to the copies of a notice for some chats. Gives the messages in their order."""
        sent = []
        while found := self.service.outbox.collect():
            for message in found:
                outcome = (outcomes or {}).get(message.recipientChat) if message.kind == "notice" else None
                self.service.outbox.report_delivery(message.messageId, outcome or Outcome.DELIVERED)
                self.service.outbox.report_failures(self.service.identity.committee_head_chat)
                self.service.open_work.after_delivery()
                sent.append(message)
        return sent


__all__ = ["HEAD", "ME", "OTHER", "World", "account"]
