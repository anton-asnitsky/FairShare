# Entities: U3, questions and experiment

What U3 adds to the data of the first release. It follows `components.md`, `requirements.md`, and the scope in `unit-of-work.md` and `unit-of-work-story-map.md`. `[Q1]`, `[Q2]` and `[Summary]` are Anton's answers in `functional-design-questions.md`. The other entities stay as described in the first release (`261227-fault-to-split`, U1 and U2).

No existing table gets a new column. The lists `Place`, `Fault` and `Urgency` are those of the first release.

```yaml
entities:
  - name: IncomingText
    owner: ConversationRouter
    store: private
    new_in: U3
    description: "A new text of a signed-in resident, saved before any AI model sees it"
    attributes:
      - {name: messageKey, type: text, required: true, unique: true}
      - {name: residentId, type: text, required: true, references: Resident}
      - {name: telegramAccount, type: text, required: true, description: "The account that wrote it. The answer goes there, also when the resident has two accounts"}
      - {name: text, type: long text, required: false, description: "Empty once the text is done"}
      - {name: awaitedReportId, type: text, required: false, references: Report, description: "The report that waited for a place when this text arrived"}
      - {name: status, type: choice, required: true, allowed: [new, asked, decided, done], default: new}
      - {name: route, type: choice, required: false, allowed: [fault, question, unclear, unread, placeAnswer], description: "What the text is; saved together with the reading"}
      - {name: questionKind, type: choice, required: false, allowed: [document, ownReports, possibleShare, other]}
      - {name: place, type: choice, required: false, allowed: Place, default: unknown}
      - {name: placeApartment, type: integer, required: false, references: Apartment}
      - {name: fault, type: choice, required: false, allowed: Fault, default: unknown}
      - {name: urgency, type: choice, required: false, allowed: Urgency}
      - {name: liftRepair, type: choice, required: false, allowed: [routine, outsideContract, unclear, none], description: "Used only for a possible share"}
      - {name: priceWords, type: text, required: false, description: "The copied price; emptied together with the text"}
      - {name: pressKey, type: text, required: false, description: "Key of the button press that decided it"}
      - {name: sortAttempts, type: integer, required: true, min: 0, max: 3, default: 0}
      - {name: answerAttempts, type: integer, required: true, min: 0, max: 3, default: 0}
      - {name: receivedAt, type: datetime, required: true}
      - {name: expiresAt, type: datetime, required: false, description: "30 minutes after the two buttons were prepared"}
    constraints:
      - "Status moves only forward: new, asked, decided, done; asked can be left out"
      - "The text and the price words are empty when the status is done"
      - "No price words, text or question kind appear in a log"
    relationships:
      - "Resident 1 to many IncomingText"
      - "Report 0..1 to many IncomingText, as the report that waited for a place"

  - name: Question
    owner: QuestionDesk
    store: private
    new_in: U3
    description: "That a resident asked something. It counts for the limits and holds no text"
    attributes:
      - {name: messageKey, type: text, required: true, unique: true, references: IncomingText}
      - {name: residentId, type: text, required: true, references: Resident}
      - {name: kind, type: choice, required: true, allowed: [document, ownReports, possibleShare, other]}
      - {name: result, type: choice, required: false, allowed: [answered, refused, overLimit], description: "Empty while the answer is being prepared"}
      - {name: askedAt, type: datetime, required: true}
    constraints:
      - "One for each message, also when the message is repeated"
      - "Never holds the text, the answer or a price"
    relationships:
      - "Resident 1 to many Question"

  - name: IndexEntry
    owner: DocumentSearch
    store: memory only
    new_in: U3
    description: "One clause of a latest document version, in a form that can be compared with a text"
    attributes:
      - {name: clauseId, type: text, required: true, unique: true, references: Clause}
      - {name: vector, type: list of 768 numbers, required: true}
      - {name: textFingerprint, type: text, required: true, description: "Shows whether the clause text changed"}
    constraints:
      - "Only clauses of latest versions"
      - "Exactly one entry for each clause"
      - "Never saved, backed up or logged"
    relationships:
      - "Clause 1 to 0..1 IndexEntry"

  - name: Report
    owner: CaseManager
    store: NocoDB
    changed_in: U3
    description: "Its columns stay the same. It now arrives together with its reading, or without one when the model is unavailable"
    constraints:
      - "A question never becomes a Report"
      - "Reports from an older backup that were never read go to the committee head without a reading"

  - name: Clause
    owner: BuildingRecords
    store: NocoDB
    changed_in: U3
    description: "Its columns stay the same. The data files add the document 'House rules', version 1, with five clauses, and name the clauses that were only proposed. The proposed clauses are read from the file, because no column may be added"
    constraints:
      - "A clause whose text contains 'proposed' must be named in the file; a test checks it"
      - "Now this is only clause 3 of the minutes of the second meeting"

  - name: OutgoingMessage
    owner: Outbox
    store: private
    changed_in: U3
    description: "Its columns stay the same. New kinds: chooseKind, answer, questionRefused, questionLimit, and aiProblem for the committee head (BR13.20)"
    constraints:
      - "A message to a resident can have buttons only for the kind chooseKind"
      - "These five kinds have no case number"

  - name: HandledMessage
    owner: ConversationRouter
    store: private
    changed_in: U3
    description: "Its columns stay the same. New meanings: text (a new text) and choice (Question or Fault was pressed)"
    constraints:
      - "The meanings report and placeAnswer stay readable for older data, but are no longer written"

  - name: TestReport
    owner: Experiment
    store: file in Git
    new_in: U3
    description: "One of the 20 invented fault reports"
    attributes:
      - {name: reportNumber, type: integer, required: true, unique: true, min: 1, max: 20}
      - {name: text, type: text, required: true, description: "For people; the models get the place and the fault"}
      - {name: place, type: choice, required: true, allowed: Place}
      - {name: fault, type: choice, required: true, allowed: Fault}
      - {name: group, type: choice, required: true, allowed: [rule, clause, none]}
    constraints:
      - "12 of group rule, 5 of group clause, 3 of group none"
      - "No place and fault appear twice"
      - "The text names no person"

  - name: ExpectedAnswer
    owner: Experiment
    store: file in Git
    new_in: U3
    description: "What Anton decided for one report"
    attributes:
      - {name: reportNumber, type: integer, required: true, unique: true, references: TestReport}
      - {name: payer, type: choice, required: true, allowed: [shared, privateOwner, covered, unclear]}
      - {name: clauseId, type: text, required: false, references: Clause, constraints: "required unless the payer is unclear"}
      - {name: decidedOn, type: date, required: true}
    constraints:
      - "All 20 exist before the first run"
      - "Not changed after the first run"
    relationships:
      - "TestReport 1 to 1 ExpectedAnswer"

  - name: RunResult
    owner: Experiment
    store: file in Git
    new_in: U3
    description: "One answer in one run"
    attributes:
      - {name: run, type: choice, required: true, allowed: [rulesOnly, localModel, openAiModel, rulesThenOpenAi]}
      - {name: reportNumber, type: integer, required: true, references: TestReport}
      - {name: model, type: text, required: false, description: "Exact name; empty for an answer from a rule"}
      - {name: payer, type: choice, required: true, allowed: [shared, privateOwner, covered, unclear]}
      - {name: clauseId, type: text, required: false, references: Clause}
      - {name: quoteCheck, type: choice, required: true, allowed: [passed, failed, notNeeded]}
      - {name: unclearBecause, type: choice, required: false, allowed: [noRule, chosen, failedCheck, unreadable]}
      - {name: expectedClauseFound, type: boolean, required: false, description: "Whether the search returned the right clause"}
      - {name: correct, type: boolean, required: true}
      - {name: seconds, type: decimal, required: true, min: 0}
      - {name: inputTokens, type: integer, required: false}
      - {name: outputTokens, type: integer, required: false}
    constraints:
      - "One for each run and report, so 80 in a finished experiment"
    relationships:
      - "TestReport 1 to 4 RunResult"
```

## Summary

| Entity | Kept in | Why |
|---|---|---|
| IncomingText | Private store | No fault is lost while the AI decides what a text is |
| Question | Private store | Limits and a count of answered and refused questions, without text |
| IndexEntry | Memory | Built again at every start |
| TestReport, ExpectedAnswer, RunResult | Files in Git | Only invented data; the dates show that the answers came first |

**Backups:** IncomingText and Question may be missing in a backup. They then start empty (BR16.3). U4 adds its tables in the same way.
