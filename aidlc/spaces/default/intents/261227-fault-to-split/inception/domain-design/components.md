# Components: FairShare first release

This design follows `requirements.md` (requirement numbers such as FR8.12 and NFR10 are defined there) and Anton's five answers in `domain-design-questions.md`, cited as `[Q1]` to `[Q5]`. It names the parts to build and what each is responsible for. How they are grouped and installed is decided in the next step.

## In plain language

1. A resident writes to the Telegram bot. **MessageFlows** (built in n8n) checks for emergency words and passes the text on.
2. **ConversationRouter** works out what the text is. **Identity** checks who wrote it.
3. **CaseManager** saves the report, has **AiAssistant** read it, and opens or joins a case.
4. **BuildingRecords** looks for a rule. If none fits, AiAssistant suggests a payer and BuildingRecords checks the quote.
5. The committee head approves, corrects or rejects, and later enters the price. **CostSplitter** calculates the shares.
6. After confirmation, CaseManager records the charges, and **Outbox** prepares the messages that MessageFlows sends. Outbox sends the emails with sign-in codes itself.

All parts except MessageFlows are written in Python. **RecordStore** is the only one that touches stored data.

## Component Catalogue

```yaml
components:
  - name: MessageFlows
    summary: "Receives and sends messages, spots emergencies and runs the timers"
    behaviour: >
      Accepts only calls that carry the right secret. Checks every text and photo caption against the fixed emergency list before anything else. For an emergency it sends the safety message, asks briefly for the sender's apartment, and always alerts the committee head, even when no answer comes. Then it asks for the emergency to be recorded under its Telegram message key. The alert's 'Open a case' button carries that key. If recording fails, the committee head is told 'not saved yet'. Pressing the button brings the alert text back, so the emergency is recorded and the case opened once the service works again. Every other text or button press is passed on unchanged. If the service cannot be reached or cannot save, it sends the text to the committee head marked 'sender not checked, not saved', with anything that looks like a sign-in code or an email address hidden. For a failed button press it tells the committee head to press again. It collects waiting messages right after every call and also on the timer. It decides nothing about cases, money or access. It saves no message content in its run history.
    responsibilities:
      - "Receiving Telegram texts, captions and button presses"
      - "The emergency list, the safety message and the alert"
      - "Sending Telegram messages, and reporting each result"
      - "The regular timer"
      - "Telling the committee head when the service is unavailable"
    depends_on:
      - component: ConversationRouter
        interaction: "pass on messages and button presses, ask for the sender's apartment, record emergencies, report the timer"
        style: sync
      - component: Outbox
        interaction: "collect waiting messages and confirm each delivery"
        style: sync
    dependents: []
    external_dependencies:
      - name: "Telegram"
        kind: third-party-api
        purpose: "Chat with residents and the committee head"
    entities: []
  - name: ConversationRouter
    summary: "Decides what each incoming message or button press means"
    behaviour: >
      Refuses any call without the right secret. Marks a Telegram message as handled only when its work is finished. A repeat of a finished message returns the earlier result, and a repeat of an unfinished one completes it. At every start and on the timer it asks CaseManager to finish open work. Reads a text in this order: a value the committee head was asked for, a sign-in step, an answer to 'where is it?', and then a new report. A value is awaited only after a button press on one case, and Cancel ends it. An unanswered 'where is it?' is handed over after 30 minutes. If a second report without a place arrives first, the earlier one goes to the committee head as 'unclear' before the bot asks again. Someone who has not signed in reaches only the sign-in. Photos and voice messages end here.
    responsibilities:
      - "Order in which a text is interpreted"
      - "Awaited values and awaited places"
      - "The 30-minute limit"
      - "Ignoring repeated messages"
    depends_on:
      - component: Identity
        interaction: "find out who is writing, get the chat to write to and run the sign-in"
        style: sync
      - component: CaseManager
        interaction: "save reports and emergencies, carry out committee head actions, end an unanswered question, finish open work"
        style: sync
      - component: Outbox
        interaction: "ask the committee head for a value, or a resident for a place"
        style: sync
      - component: RecordStore
        interaction: "keep awaited values and handled messages"
        style: sync
    dependents:
      - component: MessageFlows
        interaction: "pass on messages and button presses, ask for the sender's apartment, record emergencies, report the timer"
    entities:
      - name: AwaitedInput
        identifier: telegramAccount and kind
        attributes: [telegramAccount, kind, caseId, reportId, askedAt, expiresAt]
        references:
          - entity: Case
            owned_by: CaseManager
            relationship: "an awaited value belongs to one case"
          - entity: Report
            owned_by: CaseManager
            relationship: "an awaited place belongs to one report"
      - name: HandledMessage
        identifier: messageKey
        attributes: [messageKey, result, handledAt]
  - name: Identity
    summary: "Knows who is writing and what they may do"
    behaviour: >
      Links a Telegram account to one resident through a 6-digit code: valid for 10 minutes, 3 attempts, one use, tied to the account that asked, and cancelled by a newer code. At most 3 codes an hour for each account. Gives the same reply for known and unknown addresses. Keeps codes and addresses only in a form that cannot be read back. A small loading step reads the invented addresses from a private file on this PC, which is never published, and saves only that form. Recognises the committee head by one private account number; if it is missing, every committee head action is refused.
    responsibilities:
      - "Resident sign-in"
      - "Loading the residents"
      - "The link between a Telegram account and an apartment"
      - "The committee head check"
    depends_on:
      - component: BuildingRecords
        interaction: "check that the resident's apartment exists"
        style: sync
      - component: Outbox
        interaction: "send sign-in texts and codes"
        style: sync
      - component: RecordStore
        interaction: "keep residents, links and codes"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "find out who is writing, get the chat to write to and run the sign-in"
      - component: CaseManager
        interaction: "check the committee head, find the reporters' apartments and get the chat to write to"
    entities:
      - name: Resident
        identifier: residentId
        attributes: [residentId, name, apartmentNumber, emailFingerprint]
        references:
          - entity: Apartment
            owned_by: BuildingRecords
            relationship: "each resident belongs to one apartment"
      - name: TelegramLink
        identifier: telegramAccount
        attributes: [telegramAccount, residentId, linkedAt]
      - name: SignInCode
        identifier: codeId
        attributes: [codeId, telegramAccount, residentId, codeFingerprint, attempts, issuedAt, status]
  - name: CaseManager
    summary: "Runs each case from report to closure and is the only writer of cases and charges"
    behaviour: >
      Saves a report and confirms 'saved' before anything else happens to it, so a slow AI model does not look like an outage. Then has it read. If only the place is missing, it reports that to ConversationRouter, which asks once; until then the report has no case. Then it joins the report to an open case with the same known place and fault, or opens a new case. Names related cases and warns about the same fault in two apartments. Looks for an active rule first and asks for an AI suggestion only when no rule fits. Checks the committee head's identity on every action and accepts a button only for the current proposal. Follows the case states in FR8.12. A correction checks the rules and open cases again, and a match joins the two cases. Shows every share before confirmation. Accepts changed shares only when none is negative and they add up to the exact price. Saves one change at a time, never while waiting for an AI model, and checks the case again afterwards. Writes the charges first and marks the split as confirmed last, so a repeat completes a half-finished confirmation without duplicates. Unconfirmed charges never count. Keeps the message key on each report, so one message never makes two reports. When asked to finish open work, it completes reports that have no case and are not waiting for a place, or passes them to the committee head as 'unclear', and prepares any decision message that is missing after an approval or a confirmation.
    responsibilities:
      - "Reports, emergencies, cases and their states"
      - "Matching, joining and warnings"
      - "Proposals and decisions"
      - "Prices, changed shares and charges"
      - "The history of each case"
    depends_on:
      - component: Identity
        interaction: "check the committee head, find the reporters' apartments and get the chat to write to"
        style: sync
      - component: BuildingRecords
        interaction: "look up rules, get clauses, check quotes and list apartments"
        style: sync
      - component: AiAssistant
        interaction: "read a report, suggest a payer"
        style: sync
      - component: CostSplitter
        interaction: "calculate shares and check changed ones"
        style: sync
      - component: Outbox
        interaction: "send proposals, warnings and decisions"
        style: sync
      - component: RecordStore
        interaction: "keep reports, cases, splits and charges"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "save reports and emergencies, carry out committee head actions, end an unanswered question, finish open work"
    entities:
      - name: Report
        identifier: reportId
        attributes: [reportId, messageKey, residentId, caseId, text, place, fault, urgency, receivedAt, readingResult]
        references:
          - entity: Resident
            owned_by: Identity
            relationship: "each report comes from one resident"
      - name: Emergency
        identifier: emergencyId
        attributes: [emergencyId, messageKey, text, senderApartment, receivedAt, alertedAt, caseId]
      - name: Case
        identifier: caseId
        attributes: [caseId, place, fault, urgency, state, joinedToCaseId, currentProposalId, confirmedSplitId, openedAt, closedAt]
      - name: Proposal
        identifier: proposalId
        attributes: [proposalId, caseId, payer, responsibleApartment, reason, source, ruleId, ruleVersion, clauseId, quote, relatedCaseIds, status]
        references:
          - entity: Rule
            owned_by: BuildingRecords
            relationship: "a proposal can name the rule version it used"
          - entity: Clause
            owned_by: BuildingRecords
            relationship: "a proposal can cite one clause"
      - name: Split
        identifier: splitId
        attributes: [splitId, caseId, price, shares, exemptions, changeReason, status]
      - name: Charge
        identifier: caseId and apartmentNumber
        attributes: [caseId, apartmentNumber, splitId, amount]
        references:
          - entity: Apartment
            owned_by: BuildingRecords
            relationship: "each charge belongs to one apartment"
      - name: CaseEvent
        identifier: eventId
        attributes: [eventId, caseId, action, actorRole, reason, proposalId, splitId, occurredAt]
  - name: BuildingRecords
    summary: "Holds the building, the documents and the rules, and answers questions about them"
    behaviour: >
      Finds the active rule for a place and fault. Two active rules with different payers give 'unclear'. Draft, needs-review and superseded rules are never used, and an expired warranty covers nothing. Gives clauses from the latest document versions only; older versions stay readable for past cases. Finds a quote only if it is in the cited clause word for word, ignoring differences in spacing. Holds the fixed lists of places, faults and payers, including faults that no rule covers. 'Routine lift fault' and 'lift repair outside the contract' are separate faults.
    responsibilities:
      - "Apartments and floor areas"
      - "Documents, versions and clauses"
      - "Rules, versions and statuses"
      - "Fixed lists"
      - "Rule lookup and quote check"
    depends_on:
      - component: RecordStore
        interaction: "read the building, documents and rules"
        style: sync
    dependents:
      - component: Identity
        interaction: "check that the resident's apartment exists"
      - component: CaseManager
        interaction: "look up rules, get clauses, check quotes and list apartments"
    entities:
      - name: Apartment
        identifier: apartmentNumber
        attributes: [apartmentNumber, floorArea, isGroundFloor]
      - name: Document
        identifier: documentId and version
        attributes: [documentId, version, title, validUntil, isLatest]
      - name: Clause
        identifier: clauseId
        attributes: [clauseId, documentId, documentVersion, clauseNumber, text]
      - name: Rule
        identifier: ruleId and version
        attributes: [ruleId, version, place, fault, payer, reason, clauseId, exemptApartments, status]
  - name: CostSplitter
    summary: "Divides a price exactly"
    behaviour: >
      Works in whole agorot. Divides by floor area among the apartments that take part, rounds each share down, and gives the leftover agorot one each to the apartments rounded down the most, with ties going to the lowest apartment number. Checks that changed shares are not negative and add up to the exact price, and points out a share given to an exempt apartment. Knows nothing about cases and saves nothing.
    responsibilities:
      - "Calculating shares"
      - "Checking changed shares"
    depends_on: []
    dependents:
      - component: CaseManager
        interaction: "calculate shares and check changed ones"
    entities: []
  - name: AiAssistant
    summary: "Reads reports and suggests a payer when no rule fits"
    behaviour: >
      Reading: turns a report into values from the fixed lists and says whether it is a fault at all. The place is where the fault started. It never picks 'lift repair outside the contract'. Suggesting: receives the place, the fault and the clauses, never the resident's text, and returns a payer, a reason and a quote. Any answer outside the lists becomes 'unknown'. A short outage gets one more try; a used-up free limit does not. If a model is unavailable it says so and invents nothing. It has no access to records and cannot change anything.
    responsibilities:
      - "Both calls to the AI models"
      - "Limiting answers to the fixed lists"
      - "Time limits and failures of the models"
    depends_on: []
    dependents:
      - component: CaseManager
        interaction: "read a report, suggest a payer"
    external_dependencies:
      - name: "Gemini (everyday model)"
        kind: third-party-api
        purpose: "Reading reports"
      - name: "Gemini (larger model)"
        kind: third-party-api
        purpose: "Suggesting a payer"
    entities: []
  - name: Outbox
    summary: "Writes every message and keeps it until it is delivered"
    behaviour: >
      Refuses any call from the flows without the right secret. Receives the chat to write to together with each request, because it never asks Identity itself. Builds each message from a fixed text, keeps its buttons with the case and proposal each one acts on, and says whether it is for the resident or the committee head. Residents get only the texts allowed in FR10. Each message is saved before it is sent. If delivery is uncertain it is sent again, so a message can rarely arrive twice. A decision message exists once for each case and resident. Sign-in codes are the exception: they are held only in memory and never saved, so after a restart the resident asks for a new one. Outbox emails the codes itself through Gmail, with permission to send only. A failed or slow email never changes the reply in the chat, so the reply does not show whether an address is known. The saved Google sign-in stays in a private folder on this PC, never in Git, NocoDB, n8n, a log or a backup.
    responsibilities:
      - "Message texts and recipients"
      - "Delivery status and resending"
      - "Sending the emails with sign-in codes"
    depends_on:
      - component: RecordStore
        interaction: "keep messages and their delivery status"
        style: sync
    dependents:
      - component: MessageFlows
        interaction: "collect waiting messages and confirm each delivery"
      - component: ConversationRouter
        interaction: "ask the committee head for a value, or a resident for a place"
      - component: Identity
        interaction: "send sign-in texts and codes"
      - component: CaseManager
        interaction: "send proposals, warnings and decisions"
    external_dependencies:
      - name: "Gmail"
        kind: third-party-api
        purpose: "Sending sign-in codes"
    entities:
      - name: OutgoingMessage
        identifier: messageId
        attributes: [messageId, kind, recipientChat, caseId, proposalId, text, buttons, status, createdAt, deliveredAt]
  - name: RecordStore
    summary: "The only code that reads and writes stored data"
    behaviour: >
      Hides which product holds the data, so NocoDB can be replaced without changing other components. Performs one write at a time and uses fixed keys, so repeating a write changes nothing. Keeps private data (Telegram accounts, sign-in codes, awaited values, handled messages and outgoing messages) in a separate store on this PC, outside NocoDB. Reports a failed save clearly and never hides it.
    responsibilities:
      - "Access to both stores"
      - "One write at a time and repeatable writes"
      - "Backup and restore of both stores together"
    depends_on: []
    dependents:
      - component: ConversationRouter
        interaction: "keep awaited values and handled messages"
      - component: Identity
        interaction: "keep residents, links and codes"
      - component: CaseManager
        interaction: "keep reports, cases, splits and charges"
      - component: BuildingRecords
        interaction: "read the building, documents and rules"
      - component: Outbox
        interaction: "keep messages and their delivery status"
    external_dependencies:
      - name: "NocoDB"
        kind: database
        purpose: "Building, documents, rules, residents, reports, cases and charges"
      - name: "Private local store"
        kind: database
        purpose: "Telegram accounts, codes, awaited values and messages"
    entities: []
```

## Component Diagram

```mermaid
graph TD
  MessageFlows[MessageFlows]
  ConversationRouter[ConversationRouter]
  Identity[Identity]
  CaseManager[CaseManager]
  BuildingRecords[BuildingRecords]
  CostSplitter[CostSplitter]
  AiAssistant[AiAssistant]
  Outbox[Outbox]
  RecordStore[RecordStore]
  MessageFlows -->|messages, buttons, timer| ConversationRouter
  MessageFlows -->|collect and confirm| Outbox
  ConversationRouter -->|who is writing| Identity
  ConversationRouter -->|reports and actions| CaseManager
  ConversationRouter -->|questions| Outbox
  ConversationRouter -->|awaited values| RecordStore
  Identity -->|apartment exists| BuildingRecords
  Identity -->|codes| Outbox
  Identity -->|residents, codes| RecordStore
  CaseManager -->|permission| Identity
  CaseManager -->|rules, quotes| BuildingRecords
  CaseManager -->|read, suggest| AiAssistant
  CaseManager -->|shares| CostSplitter
  CaseManager -->|proposals, decisions| Outbox
  CaseManager -->|cases, charges| RecordStore
  BuildingRecords -->|read records| RecordStore
  Outbox -->|messages| RecordStore
```

In words: MessageFlows calls ConversationRouter and Outbox. ConversationRouter calls Identity and CaseManager. CaseManager calls BuildingRecords, AiAssistant and CostSplitter. All stored data goes through RecordStore. No part calls back to one that called it, so there are no circles.

## Component Summary

| Component | Purpose | Depends On | Dependents | Entities Owned |
|---|---|---|---|---|
| MessageFlows | Receives and sends messages, spots emergencies and runs the timers | ConversationRouter, Outbox | None | None |
| ConversationRouter | Decides what each incoming message or button press means | Identity, CaseManager, Outbox, RecordStore | MessageFlows | AwaitedInput, HandledMessage |
| Identity | Knows who is writing and what they may do | BuildingRecords, Outbox, RecordStore | ConversationRouter, CaseManager | Resident, TelegramLink, SignInCode |
| CaseManager | Runs each case from report to closure and is the only writer of cases and charges | Identity, BuildingRecords, AiAssistant, CostSplitter, Outbox, RecordStore | ConversationRouter | Report, Emergency, Case, Proposal, Split, Charge, CaseEvent |
| BuildingRecords | Holds the building, the documents and the rules, and answers questions about them | RecordStore | Identity, CaseManager | Apartment, Document, Clause, Rule |
| CostSplitter | Divides a price exactly | None | CaseManager | None |
| AiAssistant | Reads reports and suggests a payer when no rule fits | None | CaseManager | None |
| Outbox | Writes every message and keeps it until it is delivered | RecordStore | MessageFlows, ConversationRouter, Identity, CaseManager | OutgoingMessage |
| RecordStore | The only code that reads and writes stored data | None | ConversationRouter, Identity, CaseManager, BuildingRecords, Outbox | None |

## Entity Ownership

| Entity | Owning Component | Identifier | Attributes | References |
|---|---|---|---|---|
| AwaitedInput | ConversationRouter | telegramAccount and kind | telegramAccount, kind, caseId, reportId, askedAt, expiresAt | Case, Report |
| HandledMessage | ConversationRouter | messageKey | messageKey, result, handledAt | None |
| Resident | Identity | residentId | residentId, name, apartmentNumber, emailFingerprint | Apartment |
| TelegramLink | Identity | telegramAccount | telegramAccount, residentId, linkedAt | None |
| SignInCode | Identity | codeId | codeId, telegramAccount, residentId, codeFingerprint, attempts, issuedAt, status | None |
| Report | CaseManager | reportId | reportId, messageKey, residentId, caseId, text, place, fault, urgency, receivedAt, readingResult | Resident |
| Emergency | CaseManager | emergencyId | emergencyId, messageKey, text, senderApartment, receivedAt, alertedAt, caseId | None |
| Case | CaseManager | caseId | caseId, place, fault, urgency, state, joinedToCaseId, currentProposalId, confirmedSplitId, openedAt, closedAt | None |
| Proposal | CaseManager | proposalId | proposalId, caseId, payer, responsibleApartment, reason, source, ruleId, ruleVersion, clauseId, quote, relatedCaseIds, status | Rule, Clause |
| Split | CaseManager | splitId | splitId, caseId, price, shares, exemptions, changeReason, status | None |
| Charge | CaseManager | caseId and apartmentNumber | caseId, apartmentNumber, splitId, amount | Apartment |
| CaseEvent | CaseManager | eventId | eventId, caseId, action, actorRole, reason, proposalId, splitId, occurredAt | None |
| Apartment | BuildingRecords | apartmentNumber | apartmentNumber, floorArea, isGroundFloor | None |
| Document | BuildingRecords | documentId and version | documentId, version, title, validUntil, isLatest | None |
| Clause | BuildingRecords | clauseId | clauseId, documentId, documentVersion, clauseNumber, text | None |
| Rule | BuildingRecords | ruleId and version | ruleId, version, place, fault, payer, reason, clauseId, exemptApartments, status | None |
| OutgoingMessage | Outbox | messageId | messageId, kind, recipientChat, caseId, proposalId, text, buttons, status, createdAt, deliveredAt | None |

**Where the data is kept**

- **The six tables from the proposal:** Apartment, Resident, Report, Case, Charge and Rule. [Q5]
- **Added tables in NocoDB:** Document, Clause, Proposal, Split, CaseEvent and Emergency. [Q5]
- **Private store on this PC, outside NocoDB:** TelegramLink, SignInCode, AwaitedInput, HandledMessage and OutgoingMessage. Codes and email addresses are kept only in a form that cannot be read back.

## External Dependencies

| Component | Dependency | Kind | Purpose |
|---|---|---|---|
| MessageFlows | Telegram | third-party-api | Chat with residents and the committee head |
| Outbox | Gmail | third-party-api | Sending sign-in codes |
| AiAssistant | Gemini (everyday model) | third-party-api | Reading reports |
| AiAssistant | Gemini (larger model) | third-party-api | Suggesting a payer |
| RecordStore | NocoDB | database | Building, documents, rules, residents, reports, cases and charges |
| RecordStore | Private local store | database | Telegram accounts, codes, awaited values and messages |

## When something fails

| What fails | What happens |
|---|---|
| Everyday Gemini model | The report is already saved. The committee head chooses the place and the fault (FR4.4) |
| Larger Gemini model, or an invented quote | "Unclear" without a suggestion (FR7.3) |
| Python service or NocoDB | Emergencies still get the safety message and an alert, without the apartment if it cannot be found. The alert is followed by "not saved yet", and its button can open the case later. Other texts go to the committee head marked "sender not checked, not saved", with codes and email addresses hidden (NFR10) [Q1] |
| A crash in the middle of work | At the next start, and on the timer, open work is finished without creating anything twice (NFR9) |
| Sending a message | It stays waiting and is sent again (NFR9) [Q4] |
| Gmail, or an expired Google sign-in | The code is not sent and the resident asks again later. The log says why, without the code or the address. Residents who already signed in are not affected |
| n8n, Telegram or the PC | Nothing works. This is an accepted limit; a backup video covers the demo |

## Rationale

| Component | Why it is separate |
|---|---|
| MessageFlows | Different tool, and it must handle emergencies when everything else is down |
| ConversationRouter | One place decides what a text means, because one account plays two roles |
| Identity | Security rules and private data, tested on their own |
| CaseManager | One owner for everything that must stay consistent when a case changes |
| BuildingRecords | Rules and documents change for other reasons than cases do. The search index planned for 20 January replaces only how it gives clauses |
| CostSplitter | Pure calculation, so exactness can be tested with thousands of prices |
| AiAssistant | The only part that is unpredictable or limited by a free quota. Tests replace it with recorded replies |
| Outbox | Keeps a lost message from losing a decision, and holds all fixed texts in one place |
| RecordStore | One write at a time, and NocoDB can still be replaced |

### Component-boundary options

**Should charges be separate from cases?**

- Option A, charges inside CaseManager: one owner for a confirmation, simpler to keep consistent. CaseManager is larger. Easy to split later.
- Option B, a separate charges component: smaller parts, but a confirmation would span two owners without a shared transaction. Harder to undo.
- Recommendation: Option A, because NocoDB cannot save a case and its charges in one step.

**Where are emergency words checked?**

- Option A, in MessageFlows: works when Python or the database is down. The list lives in n8n and is tested with scripted messages. Easy to move later.
- Option B, in Python: easier to test, but no safety message when Python is down.
- Option C, in both: safest, but two copies can drift apart.
- Recommendation: Option A, because the safety message matters most when something fails.

**Alternatives rejected:** Options B and C above. `decisions.md` gives the full reasons.

## Points to know

- `docs/technical-environment.md` still says that residents are told when a report joins a case, that closed cases can be reopened, and that there are six tables. `requirements.md` is newer and wins.
- n8n must not save message contents in its run history for the FairShare flows, because typed sign-in codes pass through it (NFR5). Anton confirms that setting when the flows are created.
- An emergency from someone who has not signed in can become a case without a reporter. Nobody gets a decision message for it.
- The "Open a case" button after an outage relies on Telegram sending the alert text back with the button press. This is tested with the real bot on 29 December. If it fails, the committee head types the report by hand.
- While the Google project is in "Testing", its sign-in lasts 7 days. Anton signs in when U2 is built and again on 12 January.
- The real n8n connection, Gmail access and Gemini limits are still untested.
