"""Emergencies: saving them, reading a returned alert, and opening a case (workflows 13 and 14).

An emergency becomes a case only when the committee head says so (BR5.7). It counts from the moment
the case is saved; what follows is completed here and by the other parts, each step only if missing.
"""

import re
from dataclasses import dataclass, replace
from datetime import datetime

from fairshare import texts
from fairshare.case_manager.files import CaseFile, Parts, next_case_number
from fairshare.model import (
    Case,
    CaseState,
    Emergency,
    Fault,
    Place,
    ReadingResult,
    Report,
    Urgency,
    emergency_key,
    report_key,
)

# The same as in the flows, which hide them when a text cannot be saved (BR5.6, BR11.13).
ADDRESS = re.compile(r"(?<![^\s@])[^\s@]+@\S*")
DASHES = "\\-\u058a\u05be\u2010-\u2015\u2212\ufe58\ufe63\uff0d"
NUMBER = re.compile(rf"\d(?:[ {DASHES}]?\d){{5,}}")

# The alert of the flow "Messages", from its very start. The message below the first empty line can
# hold anything, also a second heading, so nothing but the text is ever taken from there.
ALERT = re.compile(
    r"To the committee head\nEMERGENCY MESSAGE\n"
    r'No case is open yet\. Press "Open a case" to open one\.\n'
    r"(?P<continued>Continued in the next message\n)?"
    r"From: (?:apartment (?P<apartment>[1-9]|10)|not signed in|sender not checked)\n"
    r"\n(?P<text>.+)",
    re.DOTALL,
)


def hidden(text: str) -> str:
    """Without email addresses and without numbers that could be a sign-in code."""
    return NUMBER.sub("[number hidden]", ADDRESS.sub("[address hidden]", text))


@dataclass(frozen=True)
class Alert:
    apartment: int | None
    shortened: bool
    text: str


def read_alert(alert_text: str) -> Alert | None:
    """What a returned alert says (BR5.8). None if it is not exactly an alert of FairShare."""
    found = ALERT.fullmatch(alert_text.replace(texts.BREAK, ""))
    if found is None:
        return None
    apartment = found["apartment"]
    return Alert(int(apartment) if apartment else None, found["continued"] is not None, found["text"])


class Emergencies:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        self._store = parts.store

    def find(self, message_key: str) -> Emergency | None:
        return self._store.get(Emergency, emergencyId=emergency_key(message_key))

    def save(
        self,
        message_key: str,
        text: str,
        apartment: int | None,
        received_at: datetime,
        alerted_at: datetime | None = None,
    ) -> Emergency:
        """Once for each message; a repeat saves nothing new (BR5.6)."""
        return self.find(message_key) or self._store.insert_once(
            Emergency(
                emergencyId=emergency_key(message_key),
                messageKey=message_key,
                text=hidden(text),
                senderApartment=apartment,
                receivedAt=received_at,
                alertedAt=alerted_at,
            )
        )

    def save_from_alert(self, message_key: str, alert_text: str, received_at: datetime) -> Emergency | None:
        """BR5.8. The alert does not say when the message came, so the time of the press is used."""
        alert = read_alert(alert_text)
        if alert is None:
            return None
        text = hidden(alert.text) + (texts.SHORTENED if alert.shortened else "")
        return self.save(message_key, text, alert.apartment, received_at)

    # --- Its case --------------------------------------------------------------------------------

    def case_of(self, message_key: str) -> int | None:
        """The case that this emergency has opened, also if that case joined another one since."""
        found = self._store.find(Case, originKey=emergency_key(message_key))
        return found[0].caseId if found else None

    def open_case(self, emergency: Emergency) -> int:
        """From here on it counts. Place and fault are chosen with Correct."""
        case = Case(
            caseId=next_case_number(self._parts),
            originKey=emergency.emergencyId,
            place=Place.UNKNOWN,
            fault=Fault.UNKNOWN,
            urgency=Urgency.URGENT,
            openedAt=self._parts.clock.now(),
        )
        return self._store.insert_once(case).caseId

    def has_opened_a_case_since(self, moment: datetime) -> bool:
        prefix = emergency_key("")
        return any(c.originKey.startswith(prefix) and c.openedAt >= moment for c in self._store.find(Case))

    def complete(self, file: CaseFile) -> None:
        """Links the emergency to the case that it opened, and saves the report of its sender. Not
        for a case that has ended by joining or rejecting: what it had may belong to another now (R-13)."""
        origin = file.origin
        if not isinstance(origin, Emergency) or file.case.state in (CaseState.JOINED, CaseState.REJECTED):
            return
        if origin.caseId is None:
            linked = self._store.update(replace(origin, caseId=file.case_id))
            file.emergencies[file.emergencies.index(origin)] = linked
        if origin.senderApartment is None or any(r.messageKey == origin.messageKey for r in file.reports):
            return
        resident_id = self._parts.identity.resident_in(origin.senderApartment)
        if resident_id is None:
            return
        report = Report(
            reportId=report_key(origin.messageKey),
            messageKey=origin.messageKey,
            residentId=resident_id,
            caseId=file.case_id,
            text=origin.text,
            urgency=Urgency.URGENT,
            receivedAt=origin.receivedAt,
            readingResult=ReadingResult.READ,
        )
        file.reports.append(self._store.insert_once(report))
