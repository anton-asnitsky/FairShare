## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-27
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > components Outbox, Identity, CaseManager | Proposals, warnings and decision messages have no way to reach a person. Only Identity knows which Telegram chat belongs to a resident or to the committee head, but Outbox does not ask Identity, and CaseManager asks it only for permission and apartments. A saved message also holds no buttons, so Approve, Correct, Reject, Close and Cancel have no place to be kept. | Have CaseManager and ConversationRouter get the chat from Identity and give it to Outbox with the message (Outbox must not call Identity, which already calls Outbox). Add the buttons, with the case and proposal each one acts on, to OutgoingMessage. | New |
| R-02 | Major | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > components ConversationRouter, CaseManager (crash and retry) | Recovery after a crash is not designed. A report saved just before a crash can stay without a case, because nothing looks for it and no one is told. A repeated message is either ignored (work lost) or processed again (a second report), since a report does not record which message it came from. If the service stops after marking a split confirmed but before saving the decision messages, pressing again does nothing and residents are never told. | Add one recovery step, run at start and on the regular timer, that finishes half-done work: reports without a case (or tells the committee head), and confirmed or approved cases without their messages. Keep the message key on each report, and mark a message as handled only after its work is finished. | New |
| R-03 | Major | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > component MessageFlows (emergencies) | The alert is sent before the emergency is recorded, so its "Open a case" button has no record to point to. When Python or the database is down, the emergency is never recorded afterwards, and the committee head is not told that it was not saved. | Put the Telegram message key in the button and record the emergency under that key. If recording fails, say in the alert or a follow-up "not saved, no case can be opened here", and have the flow keep trying to record it (without keeping the text in run history, or state that the committee head enters it by hand). | New |
| R-04 | Minor | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > components MessageFlows, Outbox (delivery) | Outbox cannot call MessageFlows, and the design does not say when waiting messages are collected. A timer alone may miss the 5-second reply target. A slow AI reading may also look like an unavailable service, so the committee head gets "not saved" for a report that was saved. | State that MessageFlows collects right after every call it makes and also on the timer, and that the service confirms "saved" before it calls the AI model. | New |
| R-05 | Minor | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > entity AwaitedInput | There is room for only one "where is it?" per account. A second report without a place replaces the first, which then never gets a case or a 30-minute hand-over. | When a second one arrives, send the earlier report to the committee head as "unclear" before asking again. | New |
| R-06 | Minor | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > entity Resident | Residents are entered by hand, but only an unreadable form of the email address is stored. A person cannot type that form, and no component creates it, so sign-in cannot be set up. | Give Identity a small loading step that reads the private local list of invented addresses and writes the unreadable form. | New |
| R-07 | Minor | aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/components.md > components ConversationRouter, Outbox (entry points) | The secret check is described only for MessageFlows. The requirements also ask the Python service to refuse calls without the secret; otherwise a call could pretend to be the committee head. | Add the secret check to the behaviour of both Python parts that MessageFlows calls. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| None listed by the stage | Not run | Checked by reading: the listed calls match on both sides and form no circle. The traceability file marks every functional requirement covered, but that only names a part and does not show that the flow works. |

### Summary

The split into parts is sound and simple enough for the deadline, and no circles were found. Three gaps should be closed before approval: how messages and buttons reach the right person, how half-done work is finished after a crash, and how an emergency is recorded.
