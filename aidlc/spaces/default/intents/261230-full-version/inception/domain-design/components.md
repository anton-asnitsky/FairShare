# Components: FairShare full version

This design follows `requirements.md` (requirement numbers such as FR12.4 and NFR28 are defined there) and Anton's answers in `domain-design-questions.md`, cited as `[Q1]`, `[Q2]` and `[Summary]`. It builds on the first release's design in `aidlc/spaces/default/intents/261227-fault-to-split/inception/domain-design/`. Where a part says "as in the first release", that design still holds. How the parts are grouped and in which order they are built is decided in the next step.

## In plain language

1. A resident writes to the bot. The flows check for emergency words, as before.
2. **ConversationRouter** saves the text privately. The AI says if it is a question or a fault. When it is unsure, the resident chooses with a button.
3. A fault becomes a report and a case, as before.
4. A question goes to **QuestionDesk**. It finds the clause with **DocumentSearch**, or reads the resident's own cases, or calculates a possible share. The program writes the answer, never the AI.
5. On an open case the committee head can ask **Notices** for a draft, change it and send it to everyone.
6. When a case is closed, everyone who reported it hears the result.
7. At 09:00 **DailyReminder** lists the cases that wait.
8. **CommitteePage** shows open cases and costs. It gets them from **PageData** through the flows.
9. **Experiment** is a separate program that measures how well the AI finds who pays.

## Component Catalogue

```yaml
components:
  - name: MessageFlows
    summary: "Receives and sends messages, spots emergencies, runs the timer and passes the page its data"
    behaviour: >
      As in the first release. The five existing flows stay unchanged: they already carry any text, button and saved message. One small flow is added for the committee page. It refuses a missing or wrong page key with one identical reply, checks that the signed-in user named by the page's server is the one allowed admin, asks only PageData, and passes an error on as an error, never as an empty list. It saves no run data.
    responsibilities:
      - "Everything it did in the first release"
      - "The page's data address"
    depends_on:
      - component: ConversationRouter
        interaction: "pass on messages, button presses, emergencies and the timer"
        style: sync
      - component: Outbox
        interaction: "collect waiting messages and confirm each delivery"
        style: sync
      - component: PageData
        interaction: "fetch the open cases and costs for the page"
        style: sync
    dependents:
      - component: CommitteePage
        interaction: "fetch the data with the page key"
    external_dependencies:
      - name: "Telegram"
        kind: third-party-api
        purpose: "Chat with residents and the committee head"
    entities: []
  - name: ConversationRouter
    summary: "Decides what each incoming message or button press means"
    behaviour: >
      As in the first release, with these additions. After the awaited values and the sign-in, a new text is saved privately as an IncomingText before any AI model sees it. AiAssistant then says fault, question, neither or unsure, and reads place, fault and price in the same call. This happens in the step after saving, not in the first quick reply to MessageFlows. A fault goes to CaseManager with that reading, and only then becomes a report. A question goes to QuestionDesk. A text that is neither becomes a report and a case with the payer 'unclear', as in the first release. A text with both a question and a fault is unsure. For an unsure text the resident gets the buttons Question and Fault; only that resident can press them, the first press counts, and the saved reading is used again. After 30 minutes without a press the text becomes such a report too, and later presses change nothing. If the model is unavailable, the text becomes a report without a reading. A text that arrives while 'where is it?' is open is read here in the same way, and its reading goes to CaseManager with the text. If it names a place or is unsure, it is the answer about the place, judged as in the first release. If it names a different fault, it is a new report. If it is a question, it is answered and the place is still awaited. If the model is unavailable, the committee head chooses the place. When the committee head's own notice text is awaited and it contains an emergency word, the emergency is recorded as usual and the original text is also given to Notices. This happens only for a notice, not for a price or a reason. At every start and on the timer it finishes saved texts that are not handled yet and residents' button presses, each with at most three tries of the model; after that the text becomes a report without a reading. A press by a resident is finished as a resident's press, never as one by the committee head. It also asks Notices and DailyReminder to finish their open work.
    responsibilities:
      - "Order in which a text is interpreted"
      - "Question, fault or unsure, and the two buttons"
      - "Awaited values, places and notice texts"
      - "The 30-minute limits"
      - "Ignoring repeated messages"
    depends_on:
      - component: Identity
        interaction: "find out who is writing and run the sign-in"
        style: sync
      - component: AiAssistant
        interaction: "sort and read a new text"
        style: sync
      - component: CaseManager
        interaction: "save reports and emergencies, carry out committee head actions, finish open work"
        style: sync
      - component: QuestionDesk
        interaction: "answer a question"
        style: sync
      - component: Notices
        interaction: "draft, change, send or discard a notice, and finish open work"
        style: sync
      - component: DailyReminder
        interaction: "check on the timer if the reminder is due"
        style: sync
      - component: RuleDrafting
        interaction: "later: carry out the committee head's actions on rule drafts"
        style: sync
      - component: Outbox
        interaction: "send the two buttons, or ask for a value or a place"
        style: sync
      - component: RecordStore
        interaction: "keep incoming texts, awaited values and handled messages"
        style: sync
    dependents:
      - component: MessageFlows
        interaction: "pass on messages, button presses, emergencies and the timer"
    entities:
      - name: IncomingText
        identifier: messageKey
        attributes: [messageKey, residentId, text, reading, status, receivedAt, expiresAt]
        references:
          - entity: Resident
            owned_by: Identity
            relationship: "each text comes from one signed-in resident"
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
  - name: QuestionDesk
    summary: "Answers residents' questions in fixed steps"
    behaviour: >
      Checks the limit of 10 questions an hour and 30 a day first; over the limit it sends the fixed text, with no search and no answer from a model. The one call that sorted the text has already happened, because a fault must never be limited. It takes the resident from the sign-in and accepts no apartment, resident or account from the text or the AI. There are three kinds of question. Document: DocumentSearch finds clauses, AiAssistant picks one by its number and copies words from it, BuildingRecords checks the words, and the answer shows the whole stored clause with document, version and number. It says when a document has ended, and that this is not legal advice. Own reports: fixed text from the saved cases; a waiting proposal is never shown. Possible share: the rule for the place and fault, the price the resident typed, and CostSplitter, marked 'not decided'; for a confirmed case the recorded share. Without a price it gives only the apartment's part by floor area. An exempt apartment sees ₪0 and the reason. The model only points to the price words; the program checks that they are in the text and converts them. Two prices, no fitting rule, or no named fault when the place does not have exactly one active rule lead to the fixed refusal. The lift repair outside the contract can be recognised in share questions. Every failure gives the fixed refusal. It changes no case, rule or charge, and keeps no question text after the answer.
    responsibilities:
      - "Question limits"
      - "The three kinds of answer"
      - "The fixed refusal"
      - "A log of kind and result without text"
    depends_on:
      - component: CaseManager
        interaction: "read the resident's own cases and recorded shares, nothing else"
        style: sync
      - component: BuildingRecords
        interaction: "look up rules, get clauses, check copied words and list apartments"
        style: sync
      - component: DocumentSearch
        interaction: "find the clauses nearest to a question"
        style: sync
      - component: AiAssistant
        interaction: "pick the clause that answers a question"
        style: sync
      - component: CostSplitter
        interaction: "calculate a possible share"
        style: sync
      - component: Outbox
        interaction: "send the answer"
        style: sync
      - component: RecordStore
        interaction: "keep the question log"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "answer a question"
    entities:
      - name: Question
        identifier: messageKey
        attributes: [messageKey, residentId, kind, result, askedAt]
        references:
          - entity: Resident
            owned_by: Identity
            relationship: "each question comes from one resident"
  - name: DocumentSearch
    summary: "Finds the clauses nearest to a text"
    behaviour: >
      Builds its index in memory after the start, one entry for each clause of the latest document versions, with a local model on this PC. Until it is built, and whenever the local model is unavailable, it says so and is tried again on the timer. It holds nothing but clauses. For every hit it asks BuildingRecords whether the clause is still in the latest version, so an old index cannot show an old clause. When the documents changed, the index is built again. For payer suggestions it leaves out documents that ended before the report date; for answers it keeps them, marked. It returns a fixed number of clauses, starting with 8, because closeness alone does not prove that a clause answers the question.
    responsibilities:
      - "The search index"
      - "Leaving out old versions, and ended documents for suggestions"
    depends_on:
      - component: BuildingRecords
        interaction: "read clauses, versions and end dates"
        style: sync
    dependents:
      - component: QuestionDesk
        interaction: "find the clauses nearest to a question"
      - component: CaseManager
        interaction: "find clauses for a payer suggestion"
      - component: Experiment
        interaction: "find the clauses for each report"
    external_dependencies:
      - name: "Ollama with EmbeddingGemma"
        kind: other
        purpose: "Turning clauses and texts into comparable numbers, on this PC"
    entities:
      - name: IndexEntry
        identifier: clauseId
        attributes: [clauseId, vector, textFingerprint]
        references:
          - entity: Clause
            owned_by: BuildingRecords
            relationship: "each entry stands for one clause"
  - name: Notices
    summary: "Drafts, previews and sends notices to all signed-in residents"
    behaviour: >
      Only the committee head can use it; this is checked on every action. A draft can be asked for on any open case. AiAssistant gets only place, fault and state; never the payer, a clause, report texts or an apartment number. After the decision Notices adds a fixed line with the payer and the checked clause. A draft of the AI that names a payer, payment or clause is refused. A draft with a resident's name, an apartment number, an amount, a link or a phone number is refused, and the committee head can write their own. Their own text with an apartment number or an emergency word is kept and shown with a warning. The preview shows exactly the text that would be sent and the number of recipients. A new text makes a new version, and older buttons stop working. Send checks the version and that the case is open, then saves the status, the exact text and the list of recipients in one step. From then on the notice counts. Outbox gets one message for each recipient under a fixed key, so a second press or a restart prepares no second one. When all are delivered or failed, or after 30 minutes, the committee head gets one summary. Closing the case stops unsent drafts but not a notice being sent.
    responsibilities:
      - "Drafts, versions and previews"
      - "Checks of the text"
      - "The fixed list of recipients"
      - "One summary of the delivery"
    depends_on:
      - component: Identity
        interaction: "check the committee head, list signed-in residents and get their chats"
        style: sync
      - component: CaseManager
        interaction: "read a case and note the notice in its history"
        style: sync
      - component: AiAssistant
        interaction: "draft a text"
        style: sync
      - component: Outbox
        interaction: "send previews and notices, and count deliveries"
        style: sync
      - component: RecordStore
        interaction: "keep notices"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "draft, change, send or discard a notice, and finish open work"
    entities:
      - name: Notice
        identifier: noticeId and version
        attributes: [noticeId, version, caseId, source, text, status, recipients, createdAt, sentAt]
        references:
          - entity: Case
            owned_by: CaseManager
            relationship: "each notice is about one case"
  - name: DailyReminder
    summary: "Sends the committee head one message a day about waiting cases"
    behaviour: >
      On the timer, from 09:00 Israel time, it checks once for each day. It asks CaseManager for open cases whose state has not changed for more than 24 hours, and makes two groups: waiting for a decision or a price, and decided but not closed. The oldest come first, and more than 10 in a group end with 'and N more'. It saves the message first and then marks the day as done, also when there was nothing to send, so a case that becomes due later the same day does not start a second message. After a late start it sends once on the same day.
    responsibilities:
      - "Deciding if the reminder is due"
      - "Its two groups"
    depends_on:
      - component: Identity
        interaction: "get the committee head's chat"
        style: sync
      - component: CaseManager
        interaction: "list open cases and since when their state is unchanged"
        style: sync
      - component: Outbox
        interaction: "send the reminder"
        style: sync
      - component: RecordStore
        interaction: "remember the finished days"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "check on the timer if the reminder is due"
    entities:
      - name: ReminderDay
        identifier: day
        attributes: [day, result, doneAt]
  - name: PageData
    summary: "Gives the committee page its data, read only"
    behaviour: >
      Offers one call with its own key. That key opens nothing else, and the other keys do not open this call. It returns the open cases with number, place, fault, state, payer, days waiting, price and total cost, and the time of the data. It returns no names, report texts or Telegram accounts. The exact columns are settled by about 5 January.
    responsibilities:
      - "The page's view of the cases"
      - "The page's own key"
    depends_on:
      - component: CaseManager
        interaction: "list open cases and their costs"
        style: sync
    dependents:
      - component: MessageFlows
        interaction: "fetch the open cases and costs for the page"
    entities: []
  - name: CommitteePage
    summary: "Shows open cases and costs to the admin in a browser"
    behaviour: >
      Built with Lovable. Its server checks the sign-in and that the user is the admin, and only then asks MessageFlows for the data. It sends the page key and the ID of the signed-in user, both from the server and never from the browser. Public sign-up is off. Loading, no open cases, an error and no access look different. It shows the time of the data, changes nothing, and works at 360 pixels and by keyboard. Its details are settled by about 5 January.
    responsibilities:
      - "The page and its sign-in"
    depends_on:
      - component: MessageFlows
        interaction: "fetch the data with the page key"
        style: sync
    dependents: []
    external_dependencies:
      - name: "Lovable"
        kind: other
        purpose: "Hosting the page, its server and its sign-in"
    entities: []
  - name: Identity
    summary: "Knows who is writing and what they may do"
    behaviour: >
      As in the first release. New: it lists all signed-in residents with their chats, for notices.
    responsibilities:
      - "Resident sign-in and the link to an apartment"
      - "The committee head check"
      - "The list of signed-in residents"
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
        interaction: "find out who is writing and run the sign-in"
      - component: Notices
        interaction: "check the committee head, list signed-in residents and get their chats"
      - component: DailyReminder
        interaction: "get the committee head's chat"
      - component: CaseManager
        interaction: "check the committee head, find the reporters' apartments and chats"
      - component: RuleDrafting
        interaction: "check the committee head"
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
      As in the first release, with these changes. It gets a report, or an answer about a missing place, together with its reading, or without one when the model is unavailable. It no longer asks for the reading itself, but still decides whether the answer completes the report or starts a new one. When it asks for a payer suggestion, the clauses come from DocumentSearch. Pressing Close first saves a ClosingNotice for the case and then closes it. The closing message goes to everyone who reported the case, late joiners too, once each, with the decision, its clause or 'Decided by the committee', and their own recorded share or that no share is charged. Open work sends the closing message only for a case that is closed and has an unfinished ClosingNotice. Cases closed before this version have none and stay silent. If the case is still open after a crash, nothing is sent, and the committee head can press Close again. A rejected case and a case joined to another one send nothing of their own. It offers read-only views of cases, including since when the state is unchanged. That is the time of the last history line that set a new state: the first report, a correction or a rejected split that brings the case back, an approval, a confirmation. A late joiner, a notice, a new proposal in the same state, or a typed or cancelled price does not count.
    responsibilities:
      - "Everything it did in the first release, except asking for the reading"
      - "Closing messages"
      - "Read-only views for the other parts"
    depends_on:
      - component: Identity
        interaction: "check the committee head, find the reporters' apartments and chats"
        style: sync
      - component: BuildingRecords
        interaction: "look up rules, get clauses, check quotes and list apartments"
        style: sync
      - component: DocumentSearch
        interaction: "find clauses for a payer suggestion"
        style: sync
      - component: AiAssistant
        interaction: "suggest a payer"
        style: sync
      - component: CostSplitter
        interaction: "calculate shares and check changed ones"
        style: sync
      - component: Outbox
        interaction: "send proposals, warnings, decisions and closing messages"
        style: sync
      - component: RecordStore
        interaction: "keep reports, cases, splits and charges"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "save reports and emergencies, carry out committee head actions, finish open work"
      - component: QuestionDesk
        interaction: "read the resident's own cases and recorded shares, nothing else"
      - component: Notices
        interaction: "read a case and note the notice in its history"
      - component: DailyReminder
        interaction: "list open cases and since when their state is unchanged"
      - component: PageData
        interaction: "list open cases and their costs"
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
      - name: ClosingNotice
        identifier: caseId
        attributes: [caseId, dueAt, finishedAt]
  - name: BuildingRecords
    summary: "Holds the building, the documents and the rules, and answers questions about them"
    behaviour: >
      As in the first release. New: it says whether a clause belongs to the latest version and whether its document has ended. It can load an added document. Later, for rule drafting: it adds a rule only as a draft, changes the status of a rule when the committee head decides, and sets rules on a changed clause to 'needs review'.
    responsibilities:
      - "Apartments, documents, clauses, rules and fixed lists"
      - "Rule lookup and quote check"
      - "Status changes of rules, later"
    depends_on:
      - component: RecordStore
        interaction: "read and save the building, documents and rules"
        style: sync
    dependents:
      - component: QuestionDesk
        interaction: "look up rules, get clauses, check copied words and list apartments"
      - component: DocumentSearch
        interaction: "read clauses, versions and end dates"
      - component: Identity
        interaction: "check that the resident's apartment exists"
      - component: CaseManager
        interaction: "look up rules, get clauses, check quotes and list apartments"
      - component: RuleDrafting
        interaction: "check the clause, save the draft and change its status"
      - component: Experiment
        interaction: "look up rules and check quotes"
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
      As in the first release: whole agorot, by floor area, always adding up to the exact price. It knows nothing about cases and saves nothing. Possible shares use the same calculation as real charges.
    responsibilities:
      - "Calculating shares"
      - "Checking changed shares"
    depends_on: []
    dependents:
      - component: QuestionDesk
        interaction: "calculate a possible share"
      - component: CaseManager
        interaction: "calculate shares and check changed ones"
    entities: []
  - name: AiAssistant
    summary: "Makes every call to a language model"
    behaviour: >
      Offers five tasks: sort and read a text, pick the clause that answers a question, suggest a payer, draft a notice and, later, draft a rule. The instructions of a task are separate from the model that carries it out, so the experiment can use the same instructions with another model. A setting chooses the provider: OpenAI with `gpt-6-luna`, or Gemini as the way back. The program never changes the provider by itself. Reading gives only values from the fixed lists, a kind of question and copied price words. Picking a clause gives a number from the list it was shown and copied words. Texts from residents and documents are marked as data. It has no tools, no access to records and cannot change anything. Each task has a time limit, so that an answer takes at most 30 seconds in total. A short outage gets one more try if time is left; a used-up limit or credit and a refused key do not; the committee head then gets one message a day with the cause.
    responsibilities:
      - "Instructions and allowed answers of each task"
      - "Time limits and failures of the models"
    depends_on: []
    dependents:
      - component: ConversationRouter
        interaction: "sort and read a new text"
      - component: QuestionDesk
        interaction: "pick the clause that answers a question"
      - component: Notices
        interaction: "draft a text"
      - component: CaseManager
        interaction: "suggest a payer"
      - component: RuleDrafting
        interaction: "draft a rule"
      - component: Experiment
        interaction: "ask the local model and the OpenAI model"
    external_dependencies:
      - name: "Gemini"
        kind: third-party-api
        purpose: "The way back: the same tasks as OpenAI, only if the setting says so"
      - name: "Ollama with gemma4:e4b"
        kind: other
        purpose: "The local model, in the experiment only"
      - name: "OpenAI API"
        kind: third-party-api
        purpose: "The everyday model: sorting and reading texts, picking clauses, suggesting a payer, drafting notices; also the OpenAI model of the experiment"
    entities: []
  - name: RuleDrafting
    summary: "Prepares rules as drafts for the committee head"
    behaviour: >
      Not designed further until the answers of about 5 January. Fixed already: a draft has place, fault, payer, the apartments that do not pay, and a clause that passed the quote check. The committee head sees the whole rule, and can make it active or reject it. A draft decides nothing.
    responsibilities:
      - "Rule drafts and their preview"
    depends_on:
      - component: Identity
        interaction: "check the committee head"
        style: sync
      - component: BuildingRecords
        interaction: "check the clause, save the draft and change its status"
        style: sync
      - component: AiAssistant
        interaction: "draft a rule"
        style: sync
      - component: Outbox
        interaction: "show the draft to the committee head"
        style: sync
    dependents:
      - component: ConversationRouter
        interaction: "later: carry out the committee head's actions on rule drafts"
    entities: []
  - name: Experiment
    summary: "Runs the 20 fault reports four times and scores the answers"
    behaviour: >
      A separate program that is started by hand and never by the bot. It runs in its own container and reaches Ollama as the bot does. It gets the building, documents and rules from the project's data files, loaded into memory. It opens neither NocoDB nor the private store, so it cannot reach a case, a resident or a message. It gets the OpenAI key, as the bot does. It reads the reports and the expected answers from files, refuses to run when an expected answer is missing, and notes their date and fingerprint, so a later change is visible. It searches once for each report and gives the same clauses to every model. Runs 2 and 3 ask the model for every report; run 4 asks it only when no active rule fits. An answer counts only with the right payer and clause. A failed quote check and an unreadable answer count as 'unclear', and are shown separately. A call that failed because of an outage is repeated and not scored. It stops when a spending limit is reached.
    responsibilities:
      - "Test reports, expected answers and results"
      - "Scoring"
    depends_on:
      - component: RecordStore
        interaction: "keep the building data in memory for one run, without the two stores"
        style: sync
      - component: BuildingRecords
        interaction: "look up rules and check quotes"
        style: sync
      - component: DocumentSearch
        interaction: "find the clauses for each report"
        style: sync
      - component: AiAssistant
        interaction: "ask the local model and the OpenAI model"
        style: sync
    dependents: []
    entities:
      - name: TestReport
        identifier: reportNumber
        attributes: [reportNumber, text, place, fault, group]
      - name: ExpectedAnswer
        identifier: reportNumber
        attributes: [reportNumber, payer, clauseId, decidedOn]
      - name: RunResult
        identifier: run and reportNumber
        attributes: [run, reportNumber, payer, clauseId, quoteCheck, correct, seconds]
        references:
          - entity: Clause
            owned_by: BuildingRecords
            relationship: "a result can cite one clause"
  - name: Outbox
    summary: "Writes every message and keeps it until it is delivered"
    behaviour: >
      As in the first release. New messages: answers, the two buttons, the limit text, previews, notices, delivery summaries, closing messages and the reminder. Buttons for residents are allowed only for Question and Fault. Each notice and closing message has a fixed key for its case or notice and resident, so it is prepared only once. A message whose delivery is uncertain is sent again, so it can rarely arrive twice. Failed notices are counted and do not cause a warning each. Answers are collected before notices, so a question does not wait behind ten notices. A text is checked against Telegram's length limit as a whole and never cut.
    responsibilities:
      - "Message texts and recipients"
      - "Delivery status, counts and resending"
      - "Sending the emails with sign-in codes"
    depends_on:
      - component: RecordStore
        interaction: "keep messages and their delivery status"
        style: sync
    dependents:
      - component: MessageFlows
        interaction: "collect waiting messages and confirm each delivery"
      - component: ConversationRouter
        interaction: "send the two buttons, or ask for a value or a place"
      - component: QuestionDesk
        interaction: "send the answer"
      - component: Notices
        interaction: "send previews and notices, and count deliveries"
      - component: DailyReminder
        interaction: "send the reminder"
      - component: Identity
        interaction: "send sign-in texts and codes"
      - component: CaseManager
        interaction: "send proposals, warnings, decisions and closing messages"
      - component: RuleDrafting
        interaction: "show the draft to the committee head"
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
      As in the first release. New private tables hold incoming texts, questions, notices, reminder days and closing notices. No existing table changes its columns, and a restore accepts a backup of the present version, which lacks the new tables, and starts them empty. A backup that lacks any other table is still refused. A test restores a backup of the present version. The search index and the experiment are not stored here.
    responsibilities:
      - "Access to both stores"
      - "One write at a time and repeatable writes"
      - "A version in memory only, for the experiment and tests"
      - "Backup and restore of both stores together"
    depends_on: []
    dependents:
      - component: ConversationRouter
        interaction: "keep incoming texts, awaited values and handled messages"
      - component: QuestionDesk
        interaction: "keep the question log"
      - component: Notices
        interaction: "keep notices"
      - component: DailyReminder
        interaction: "remember the finished days"
      - component: Identity
        interaction: "keep residents, links and codes"
      - component: CaseManager
        interaction: "keep reports, cases, splits and charges"
      - component: BuildingRecords
        interaction: "read and save the building, documents and rules"
      - component: Experiment
        interaction: "keep the building data in memory for one run, without the two stores"
      - component: Outbox
        interaction: "keep messages and their delivery status"
    external_dependencies:
      - name: "NocoDB"
        kind: database
        purpose: "Building, documents, rules, residents, reports, cases and charges"
      - name: "Private local store"
        kind: database
        purpose: "Telegram accounts, codes, texts, questions, notices and messages"
    entities: []
  - name: SetupTool
    summary: "Starts FairShare on a similar Windows computer"
    behaviour: >
      A PowerShell script. It checks for Docker, Ollama with its models, and the needed keys, and names what is missing without showing a key. It creates settings only where none exist, loads the building only into an empty store, and starts the services. A second run changes no data, key or setting. The written guides for installing and using FairShare belong to it.
    responsibilities:
      - "Setup that can be repeated"
      - "The guides"
    depends_on: []
    dependents: []
    external_dependencies:
      - name: "Docker"
        kind: other
        purpose: "Running the services"
      - name: "Ollama"
        kind: other
        purpose: "Running the local models"
    entities: []
```

## Component Diagram

```mermaid
graph TD
  MessageFlows[MessageFlows]
  ConversationRouter[ConversationRouter]
  QuestionDesk[QuestionDesk]
  DocumentSearch[DocumentSearch]
  Notices[Notices]
  DailyReminder[DailyReminder]
  PageData[PageData]
  CommitteePage[CommitteePage]
  Identity[Identity]
  CaseManager[CaseManager]
  BuildingRecords[BuildingRecords]
  CostSplitter[CostSplitter]
  AiAssistant[AiAssistant]
  RuleDrafting[RuleDrafting]
  Experiment[Experiment]
  Outbox[Outbox]
  RecordStore[RecordStore]
  SetupTool[SetupTool]
  MessageFlows -->|messages, buttons, timer| ConversationRouter
  MessageFlows -->|collect waiting messages| Outbox
  MessageFlows -->|fetch the open cases| PageData
  ConversationRouter -->|find out who is writing| Identity
  ConversationRouter -->|sort| AiAssistant
  ConversationRouter -->|save reports| CaseManager
  ConversationRouter -->|answer a question| QuestionDesk
  ConversationRouter -->|draft| Notices
  ConversationRouter -->|check on the timer if the reminder is due| DailyReminder
  ConversationRouter -->|later| RuleDrafting
  ConversationRouter -->|send the two buttons| Outbox
  ConversationRouter -->|keep incoming texts| RecordStore
  QuestionDesk -->|read the residents own cases| CaseManager
  QuestionDesk -->|look up rules| BuildingRecords
  QuestionDesk -->|find the clauses nearest to a question| DocumentSearch
  QuestionDesk -->|pick the clause that answers a question| AiAssistant
  QuestionDesk -->|calculate a possible share| CostSplitter
  QuestionDesk -->|send the answer| Outbox
  QuestionDesk -->|keep the question log| RecordStore
  DocumentSearch -->|read clauses| BuildingRecords
  Notices -->|check the committee head| Identity
  Notices -->|read a case| CaseManager
  Notices -->|draft a text| AiAssistant
  Notices -->|send previews| Outbox
  Notices -->|keep notices| RecordStore
  DailyReminder -->|get the committee heads chat| Identity
  DailyReminder -->|list open cases| CaseManager
  DailyReminder -->|send the reminder| Outbox
  DailyReminder -->|remember the finished days| RecordStore
  PageData -->|list open cases| CaseManager
  CommitteePage -->|fetch the data with the page key| MessageFlows
  Identity -->|check that the residents apartment exists| BuildingRecords
  Identity -->|send sign-in texts| Outbox
  Identity -->|keep residents| RecordStore
  CaseManager -->|check the committee head| Identity
  CaseManager -->|look up rules| BuildingRecords
  CaseManager -->|find clauses for a payer suggestion| DocumentSearch
  CaseManager -->|suggest a payer| AiAssistant
  CaseManager -->|calculate shares| CostSplitter
  CaseManager -->|send proposals| Outbox
  CaseManager -->|keep reports| RecordStore
  BuildingRecords -->|read| RecordStore
  RuleDrafting -->|check the committee head| Identity
  RuleDrafting -->|check the clause| BuildingRecords
  RuleDrafting -->|draft a rule| AiAssistant
  RuleDrafting -->|show the draft to the committee head| Outbox
  Experiment -->|keep the building data in memory for one run| RecordStore
  Experiment -->|look up rules| BuildingRecords
  Experiment -->|find the clauses for each report| DocumentSearch
  Experiment -->|ask the local model| AiAssistant
  Outbox -->|keep messages| RecordStore
```

In words: messages enter through MessageFlows and go to ConversationRouter, which passes each one to CaseManager, QuestionDesk or Notices. These three use BuildingRecords, AiAssistant and Outbox. CaseManager and QuestionDesk also use DocumentSearch and CostSplitter. CommitteePage reads through MessageFlows and PageData. All stored data goes through RecordStore. New parts may call CaseManager, but it never calls them, so there are no circles.

## Component Summary

| Component | In this version | Purpose | Depends On | Dependents | Entities Owned |
|---|---|---|---|---|---|
| MessageFlows | Extended | Receives and sends messages, spots emergencies, runs the timer and passes the page its data | ConversationRouter, Outbox, PageData | CommitteePage | None |
| ConversationRouter | Extended | Decides what each incoming message or button press means | Identity, AiAssistant, CaseManager, QuestionDesk, Notices, DailyReminder, RuleDrafting, Outbox, RecordStore | MessageFlows | IncomingText, AwaitedInput, HandledMessage |
| QuestionDesk | New | Answers residents' questions in fixed steps | CaseManager, BuildingRecords, DocumentSearch, AiAssistant, CostSplitter, Outbox, RecordStore | ConversationRouter | Question |
| DocumentSearch | New | Finds the clauses nearest to a text | BuildingRecords | QuestionDesk, CaseManager, Experiment | IndexEntry |
| Notices | New | Drafts, previews and sends notices to all signed-in residents | Identity, CaseManager, AiAssistant, Outbox, RecordStore | ConversationRouter | Notice |
| DailyReminder | New | Sends the committee head one message a day about waiting cases | Identity, CaseManager, Outbox, RecordStore | ConversationRouter | ReminderDay |
| PageData | New | Gives the committee page its data, read only | CaseManager | MessageFlows | None |
| CommitteePage | New | Shows open cases and costs to the admin in a browser | MessageFlows | None | None |
| Identity | Extended | Knows who is writing and what they may do | BuildingRecords, Outbox, RecordStore | ConversationRouter, Notices, DailyReminder, CaseManager, RuleDrafting | Resident, TelegramLink, SignInCode |
| CaseManager | Extended | Runs each case from report to closure and is the only writer of cases and charges | Identity, BuildingRecords, DocumentSearch, AiAssistant, CostSplitter, Outbox, RecordStore | ConversationRouter, QuestionDesk, Notices, DailyReminder, PageData | Report, Emergency, Case, Proposal, Split, Charge, CaseEvent, ClosingNotice |
| BuildingRecords | Extended | Holds the building, the documents and the rules, and answers questions about them | RecordStore | QuestionDesk, DocumentSearch, Identity, CaseManager, RuleDrafting, Experiment | Apartment, Document, Clause, Rule |
| CostSplitter | Unchanged | Divides a price exactly | None | QuestionDesk, CaseManager | None |
| AiAssistant | Extended | Makes every call to a language model | None | ConversationRouter, QuestionDesk, Notices, CaseManager, RuleDrafting, Experiment | None |
| RuleDrafting | Outline only | Prepares rules as drafts for the committee head | Identity, BuildingRecords, AiAssistant, Outbox | ConversationRouter | None |
| Experiment | New, outside the bot | Runs the 20 fault reports four times and scores the answers | RecordStore, BuildingRecords, DocumentSearch, AiAssistant | None | TestReport, ExpectedAnswer, RunResult |
| Outbox | Extended | Writes every message and keeps it until it is delivered | RecordStore | MessageFlows, ConversationRouter, QuestionDesk, Notices, DailyReminder, Identity, CaseManager, RuleDrafting | OutgoingMessage |
| RecordStore | Extended | The only code that reads and writes stored data | None | ConversationRouter, QuestionDesk, Notices, DailyReminder, Identity, CaseManager, BuildingRecords, Experiment, Outbox | None |
| SetupTool | New | Starts FairShare on a similar Windows computer | None | None | None |

## Entity Ownership

| Entity | Owning Component | Identifier | Attributes | References |
|---|---|---|---|---|
| IncomingText | ConversationRouter | messageKey | messageKey, residentId, text, reading, status, receivedAt, expiresAt | Resident |
| AwaitedInput | ConversationRouter | telegramAccount and kind | telegramAccount, kind, caseId, reportId, askedAt, expiresAt | Case, Report |
| HandledMessage | ConversationRouter | messageKey | messageKey, result, handledAt | None |
| Question | QuestionDesk | messageKey | messageKey, residentId, kind, result, askedAt | Resident |
| IndexEntry | DocumentSearch | clauseId | clauseId, vector, textFingerprint | Clause |
| Notice | Notices | noticeId and version | noticeId, version, caseId, source, text, status, recipients, createdAt, sentAt | Case |
| ReminderDay | DailyReminder | day | day, result, doneAt | None |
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
| ClosingNotice | CaseManager | caseId | caseId, dueAt, finishedAt | None |
| Apartment | BuildingRecords | apartmentNumber | apartmentNumber, floorArea, isGroundFloor | None |
| Document | BuildingRecords | documentId and version | documentId, version, title, validUntil, isLatest | None |
| Clause | BuildingRecords | clauseId | clauseId, documentId, documentVersion, clauseNumber, text | None |
| Rule | BuildingRecords | ruleId and version | ruleId, version, place, fault, payer, reason, clauseId, exemptApartments, status | None |
| TestReport | Experiment | reportNumber | reportNumber, text, place, fault, group | None |
| ExpectedAnswer | Experiment | reportNumber | reportNumber, payer, clauseId, decidedOn | None |
| RunResult | Experiment | run and reportNumber | run, reportNumber, payer, clauseId, quoteCheck, correct, seconds | Clause |
| OutgoingMessage | Outbox | messageId | messageId, kind, recipientChat, caseId, proposalId, text, buttons, status, createdAt, deliveredAt | None |

**Where the data is kept**

- **NocoDB:** the twelve tables of the first release, with unchanged columns.
- **Private store on this PC:** its five tables of the first release, and new IncomingText, Question, Notice, ReminderDay and ClosingNotice.
- **Memory only:** IndexEntry. It is rebuilt at every start.
- **Files in Git:** TestReport, ExpectedAnswer and RunResult. All their data is invented.
- **Emptied after use:** the text of an IncomingText once it is handled. A Question never holds its text.

## External Dependencies

| Component | Dependency | Kind | Purpose |
|---|---|---|---|
| MessageFlows | Telegram | third-party-api | Chat with residents and the committee head |
| DocumentSearch | Ollama with EmbeddingGemma | other | Turning clauses and texts into comparable numbers, on this PC |
| CommitteePage | Lovable | other | Hosting the page, its server and its sign-in |
| AiAssistant | Gemini | third-party-api | The way back, only if the setting says so |
| AiAssistant | Ollama with gemma4:e4b | other | The local model, in the experiment only |
| AiAssistant | OpenAI API | third-party-api | The everyday model, and the OpenAI model of the experiment |
| Outbox | Gmail | third-party-api | Sending sign-in codes |
| RecordStore | NocoDB | database | Building, documents, rules, residents, reports, cases and charges |
| RecordStore | Private local store | database | Telegram accounts, codes, texts, questions, notices and messages |
| SetupTool | Docker | other | Running the services |
| SetupTool | Ollama | other | Running the local models |

## When something fails

| What fails | What happens |
|---|---|
| Everyday model, before a text is sorted | The text is saved as a report, and the committee head chooses the place and the fault |
| Everyday model, while answering or drafting | The resident gets "I cannot answer this, ask the committee". The committee head can write the notice |
| Ollama on this PC | Questions about documents get the same refusal, and a fault without a rule is "unclear". Questions about own reports and shares, rules, approvals and splits still work |
| The AI picks a wrong clause with a real quote | The check cannot see this. The resident reads the whole clause and can judge it; known cases are tested |
| A crash after Send | The missing messages are prepared at the next start. Delivered ones are not sent again |
| Telegram took a message, but the answer was lost | It is sent again and can arrive twice |
| The PC is off at 09:00 | The reminder follows after the start on the same day |
| The committee page or Lovable | The bot is not affected |

## Rationale

| Component | Why it is separate |
|---|---|
| MessageFlows | Different tool, and it must handle emergencies when everything else is down |
| ConversationRouter | One place decides what a text means, because one account plays two roles |
| QuestionDesk | It may only read; keeping it apart from CaseManager makes that easy to check |
| DocumentSearch | It can fail or be rebuilt on its own without touching rules or cases |
| Notices | Own lifecycle, and CaseManager is already the largest part |
| DailyReminder | Runs by the clock and not by a message |
| PageData | The only part that is reached from outside; it must stay small |
| CommitteePage | Runs outside this PC, with its own sign-in |
| Identity | Security rules and private data, tested on their own |
| CaseManager | One owner for everything that must stay consistent when a case changes |
| BuildingRecords | Rules and documents change for other reasons than cases do |
| CostSplitter | Pure calculation, tested with thousands of prices |
| AiAssistant | Unpredictable and limited; everything else must work without it |
| RuleDrafting | First to be left out if time runs short, so nothing else may depend on it |
| Experiment | A test must not touch real cases |
| Outbox | One place knows what was sent to whom |
| RecordStore | Hides which product holds the data |
| SetupTool | Used before anything else runs |

**Alternatives Rejected**

- **Answers and notices inside CaseManager:** fewer parts, but the largest one would grow further, and it would be harder to show that answers only read.
- **One part for all outgoing extras (notices, closing message, reminder):** they start in different ways and fail differently. The closing message stays with CaseManager, because it must match the case exactly.

## How this design is built safely

- The new version runs in its own test copy under its own name, filled from a backup of the present one. The present test copy and the demo bot stay as they are. [Summary]
- The scripts of the demo bot rebuild it from the folder they are started in. Until Anton agrees to change the demo bot, they are run only from a separate copy of the version `demo-2026-12-30`, and the new version uses another image name.
- Invented clauses for the experiment go into a new document. The bylaws keep their version. [Summary]
- Tested early on 30 December: the service in Docker reaches Ollama while it listens only on this PC, and the right clause was among the first three for all 14 sample questions.
