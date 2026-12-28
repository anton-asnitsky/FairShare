# Entities: U1, from report to split

The data that U1 stores. It details the 17 entities in `components.md` for the scope in `unit-of-work.md` and `unit-of-work-story-map.md`, and follows `requirements.md`. U1 creates every table with its final columns, so the parts that only U2 fills are included and marked `filled_by: U2`.

Money is always a whole number of agorot. Times are stored with their time zone; a "day" is a calendar day in Israel. "Key" means a fixed value worked out from other values, so writing the same record twice gives one record.

```yaml
entities:
  - name: Apartment
    owner: BuildingRecords
    store: tables
    description: "One of the ten apartments"
    attributes:
      - {name: apartmentNumber, type: integer, required: true, unique: true, min: 1, max: 10}
      - {name: floorArea, type: integer, required: true, min: 1, description: "Square metres"}
      - {name: isGroundFloor, type: boolean, required: true}
    constraints:
      - "1 to 4 have 70 m2, 5 to 8 have 90 m2, 9 and 10 have 120 m2; 880 m2 in total"
      - "Only 1 and 2 are on the ground floor"

  - name: Document
    owner: BuildingRecords
    store: tables
    description: "One version of one invented document"
    attributes:
      - {name: documentId, type: text, required: true}
      - {name: version, type: integer, required: true, min: 1}
      - {name: title, type: text, required: true}
      - {name: validUntil, type: date, required: false, description: "Last day on which it is valid; empty means no end"}
      - {name: isLatest, type: boolean, required: true}
    constraints:
      - "documentId and version together are unique"
      - "Exactly one version of each document is the latest"

  - name: Clause
    owner: BuildingRecords
    store: tables
    description: "One numbered clause in one document version"
    attributes:
      - {name: clauseId, type: text, required: true, unique: true, description: "Key: documentId, version and clause number"}
      - {name: documentId, type: text, required: true, references: Document}
      - {name: documentVersion, type: integer, required: true, references: Document}
      - {name: clauseNumber, type: text, required: true}
      - {name: text, type: text, required: true}
    constraints:
      - "A clause is never edited; a change is a new document version"

  - name: Rule
    owner: BuildingRecords
    store: tables
    description: "One version of one rule that says who pays"
    attributes:
      - {name: ruleId, type: text, required: true}
      - {name: version, type: integer, required: true, min: 1}
      - {name: place, type: choice, required: true, allowed: Place, constraints: "never unknown"}
      - {name: fault, type: choice, required: true, allowed: Fault, constraints: "never unknown"}
      - {name: payer, type: choice, required: true, allowed: [shared, privateOwner, covered]}
      - {name: reason, type: text, required: true, description: "Shown in the proposal"}
      - {name: clauseId, type: text, required: true, references: Clause}
      - {name: exemptApartments, type: list of integers, required: true, default: empty, references: Apartment}
      - {name: exemptionReason, type: text, required: false, constraints: "required when exemptApartments is not empty"}
      - {name: status, type: choice, required: true, allowed: [draft, active, needsReview, superseded]}
    constraints:
      - "ruleId and version together are unique"
      - "At most one version of a rule is active"
      - "Only a shared rule can have exempt apartments, and never all ten"

  - name: Resident
    owner: Identity
    store: tables
    description: "One invented resident"
    attributes:
      - {name: residentId, type: text, required: true, unique: true}
      - {name: name, type: text, required: true, description: "Invented"}
      - {name: apartmentNumber, type: integer, required: true, references: Apartment}
      - {name: emailFingerprint, type: text, required: false, filled_by: U2}

  - name: TelegramLink
    owner: Identity
    store: private
    description: "Links one Telegram account to one resident; in U1 loaded by hand from a private file"
    attributes:
      - {name: telegramAccount, type: text, required: true, unique: true}
      - {name: residentId, type: text, required: true, references: Resident}
      - {name: linkedAt, type: datetime, required: true}

  - name: SignInCode
    owner: Identity
    store: private
    description: "A one-time sign-in code"
    filled_by: U2
    attributes:
      - {name: codeId, type: text, required: true, unique: true}
      - {name: telegramAccount, type: text, required: true}
      - {name: residentId, type: text, required: true, references: Resident}
      - {name: codeFingerprint, type: text, required: true}
      - {name: attempts, type: integer, required: true, default: 0, min: 0, max: 3}
      - {name: issuedAt, type: datetime, required: true}
      - {name: status, type: choice, required: true, allowed: [valid, used, cancelled, blocked]}

  - name: AwaitedInput
    owner: ConversationRouter
    store: private
    description: "A value or place the bot has asked one account for"
    attributes:
      - {name: telegramAccount, type: text, required: true}
      - {name: kind, type: choice, required: true, allowed: [place, price], description: "U2 adds reason and shares"}
      - {name: caseId, type: integer, required: false, references: Case, constraints: "required for price"}
      - {name: reportId, type: text, required: false, references: Report, constraints: "required for place"}
      - {name: askedAt, type: datetime, required: true}
      - {name: expiresAt, type: datetime, required: true, constraints: "30 minutes after askedAt"}
    constraints:
      - "At most one of each kind for one account"
      - "Removed when it is answered, cancelled, replaced or closed by the timer"

  - name: HandledMessage
    owner: ConversationRouter
    store: private
    description: "What one Telegram message or button press was understood to be, and whether its work is finished"
    attributes:
      - {name: messageKey, type: text, required: true, unique: true}
      - {name: meaning, type: choice, required: true, allowed: [report, placeAnswer, price, button, notLinked], description: "Decided once, when the message first arrives"}
      - {name: reportId, type: text, required: false, references: Report, constraints: "required for report and placeAnswer"}
      - {name: caseId, type: integer, required: false, references: Case, constraints: "required for price and button"}
      - {name: receivedAt, type: datetime, required: true, description: "When Telegram received it"}
      - {name: status, type: choice, required: true, allowed: [open, finished], default: open}
      - {name: result, type: choice, required: false, allowed: [done, refused, notSaved], constraints: "required when finished"}
      - {name: handledAt, type: datetime, required: false, constraints: "required when finished"}
    constraints:
      - "Holds no text and no account number"

  - name: Report
    owner: CaseManager
    store: tables
    description: "One fault report from a linked resident"
    attributes:
      - {name: reportId, type: text, required: true, unique: true, description: "Key made from messageKey"}
      - {name: messageKey, type: text, required: true, unique: true}
      - {name: residentId, type: text, required: true, references: Resident}
      - {name: caseId, type: integer, required: false, references: Case, description: "Empty until a case exists"}
      - {name: text, type: text, required: true, constraints: "unchanged as sent"}
      - {name: place, type: choice, required: true, allowed: Place, default: unknown}
      - {name: placeApartment, type: integer, required: false, references: Apartment, constraints: "required only for insideApartment"}
      - {name: fault, type: choice, required: true, allowed: Fault, default: unknown}
      - {name: urgency, type: choice, required: true, allowed: [normal, urgent, unknown], default: unknown}
      - {name: receivedAt, type: datetime, required: true, description: "When Telegram received it"}
      - {name: readingResult, type: choice, required: true, allowed: [pending, placeMissing, read, notAFault, unavailable], default: pending}
      - {name: placeAnswer, type: text, required: false, description: "The answer to 'where is it?'"}
      - {name: answerMessageKey, type: text, required: false, unique: true}
      - {name: answerReceivedAt, type: datetime, required: false, constraints: "required when there is an answer"}
      - {name: answerMeaning, type: choice, required: false, allowed: [completes, newReport, noHelp, unavailable], description: "How the answer was judged (BR4.5); empty until it was read"}
      - {name: readAttempts, type: integer, required: true, default: 0, min: 0, description: "Rounds of reading that were started"}
    constraints:
      - "messageKey contains no readable Telegram account number"

  - name: Emergency
    owner: CaseManager
    store: tables
    description: "A saved emergency message"
    filled_by: U2
    attributes:
      - {name: emergencyId, type: text, required: true, unique: true}
      - {name: messageKey, type: text, required: true, unique: true}
      - {name: text, type: text, required: true}
      - {name: senderApartment, type: integer, required: false, references: Apartment}
      - {name: receivedAt, type: datetime, required: true}
      - {name: alertedAt, type: datetime, required: false}
      - {name: caseId, type: integer, required: false, references: Case}

  - name: Case
    owner: CaseManager
    store: tables
    description: "One fault being decided"
    attributes:
      - {name: caseId, type: integer, required: true, unique: true, min: 1, description: "The case number people see; the next free number"}
      - {name: originKey, type: text, required: true, unique: true, description: "Key of the report that opened it, so one report opens one case"}
      - {name: place, type: choice, required: true, allowed: Place}
      - {name: placeApartment, type: integer, required: false, references: Apartment, constraints: "required only for insideApartment"}
      - {name: fault, type: choice, required: true, allowed: Fault}
      - {name: urgency, type: choice, required: true, allowed: [normal, urgent, unknown]}
      - {name: state, type: choice, required: true, allowed: [waitingForDecision, waitingForPrice, decided, closed, rejected, joined], default: waitingForDecision, description: "joined is used only from U2"}
      - {name: joinedToCaseId, type: integer, required: false, references: Case, filled_by: U2}
      - {name: currentProposalId, type: text, required: false, references: Proposal}
      - {name: confirmedSplitId, type: text, required: false, references: Split}
      - {name: openedAt, type: datetime, required: true}
      - {name: closedAt, type: datetime, required: false, description: "Set when the state becomes closed, rejected or joined"}

  - name: Proposal
    owner: CaseManager
    store: tables
    description: "The payer, reason and clause shown to the committee head"
    attributes:
      - {name: proposalId, type: text, required: true, unique: true, description: "Key: caseId and a running number within the case"}
      - {name: caseId, type: integer, required: true, references: Case}
      - {name: payer, type: choice, required: true, allowed: [shared, privateOwner, covered, unclear]}
      - {name: responsibleApartment, type: integer, required: false, references: Apartment, constraints: "required only for privateOwner"}
      - {name: reason, type: text, required: true}
      - {name: source, type: choice, required: true, allowed: [rule, aiSuggestion, none], description: "aiSuggestion is used only from U2"}
      - {name: unclearReason, type: choice, required: false, allowed: [noRule, conflictingRules, placeOrFaultUnknown, notAFault, modelUnavailable], constraints: "required only for unclear"}
      - {name: ruleId, type: text, required: false, references: Rule}
      - {name: ruleVersion, type: integer, required: false, references: Rule}
      - {name: clauseId, type: text, required: false, references: Clause}
      - {name: quote, type: text, required: false, description: "Copy of the clause text at that moment"}
      - {name: relatedCaseIds, type: list of integers, required: false, references: Case, filled_by: U2}
      - {name: status, type: choice, required: true, allowed: [current, approved, rejected, replaced], default: current, description: "replaced is used only from U2"}
    constraints:
      - "source is rule exactly when ruleId, ruleVersion, clauseId and quote are filled"
      - "A case has at most one proposal that is current or approved"

  - name: Split
    owner: CaseManager
    store: tables
    description: "One price for one case and the share of every apartment"
    attributes:
      - {name: splitId, type: text, required: true, unique: true, description: "Key: caseId and sequence"}
      - {name: caseId, type: integer, required: true, references: Case}
      - {name: sequence, type: integer, required: true, min: 1}
      - {name: priceKey, type: text, required: true, unique: true, description: "Key of the message that gave the price"}
      - {name: price, type: integer, required: true, min: 1, max: 999999999, description: "Agorot"}
      - {name: shares, type: list of apartment and agorot, required: true, constraints: "ten entries, none negative, sum equals price"}
      - {name: exemptions, type: list of apartment and reason, required: true, default: empty}
      - {name: changeReason, type: text, required: false, filled_by: U2}
      - {name: status, type: choice, required: true, allowed: [shown, replaced, cancelled, confirming, confirmed], default: shown}
    constraints:
      - "caseId and sequence together are unique"
      - "A case has at most one split that is shown, confirming or confirmed"

  - name: Charge
    owner: CaseManager
    store: tables
    description: "What one apartment owes for one case"
    attributes:
      - {name: caseId, type: integer, required: true, references: Case}
      - {name: apartmentNumber, type: integer, required: true, references: Apartment}
      - {name: splitId, type: text, required: true, references: Split}
      - {name: amount, type: integer, required: true, min: 0, description: "Agorot; 0 for an exempt apartment"}
    constraints:
      - "caseId and apartmentNumber together are unique"
      - "Counts only when its split is confirmed"

  - name: CaseEvent
    owner: CaseManager
    store: tables
    description: "One line in the history of a case"
    attributes:
      - {name: eventId, type: text, required: true, unique: true, description: "Key: caseId, action and the proposal or split it is about"}
      - {name: caseId, type: integer, required: true, references: Case}
      - {name: action, type: choice, required: true, allowed: [reported, proposed, corrected, approved, rejected, priced, priceCancelled, confirmed, closed, joined], description: "corrected and joined are used only from U2"}
      - {name: actorRole, type: choice, required: true, allowed: [resident, committeeHead, system]}
      - {name: reason, type: text, required: false}
      - {name: proposalId, type: text, required: false, references: Proposal}
      - {name: splitId, type: text, required: false, references: Split}
      - {name: occurredAt, type: datetime, required: true}
    constraints:
      - "Never edited or deleted; holds no name or account number"

  - name: OutgoingMessage
    owner: Outbox
    store: private
    description: "One message to one chat, kept until it is delivered"
    attributes:
      - {name: messageId, type: text, required: true, unique: true, description: "Key: kind and what caused it, as listed in functional-spec.md, workflow 10"}
      - {name: kind, type: choice, required: true, allowed: [askPlace, notRegistered, decision, proposal, askPrice, priceRefused, showShares, waitingForPrice, caseDecided, caseRejected, caseClosed, buttonRefused, deliveryProblem, chargeProblem]}
      - {name: audience, type: choice, required: true, allowed: [resident, committeeHead]}
      - {name: recipientChat, type: text, required: true}
      - {name: caseId, type: integer, required: false, references: Case}
      - {name: proposalId, type: text, required: false, references: Proposal}
      - {name: text, type: text, required: true}
      - {name: buttons, type: list of action and target, required: true, default: empty}
      - {name: status, type: choice, required: true, allowed: [waiting, handedOver, delivered, failed], default: waiting}
      - {name: attempts, type: integer, required: true, default: 0, min: 0}
      - {name: nextAttemptAt, type: datetime, required: true}
      - {name: createdAt, type: datetime, required: true}
      - {name: deliveredAt, type: datetime, required: false}

lists:
  Place: [roof, lobby, stairwell, lift, parking, garden, outsideWalls, mainPipes, insideApartment, unknown]
  Fault: [leak, burstPipe, blockedDrain, brokenLight, brokenDoorOrGate, wallCrack, routineLiftFault, liftRepairOutsideContract, pests, noise, unknown]

relationships:
  - {from: Apartment, to: Resident, cardinality: "1 to many", meaning: "lives in"}
  - {from: Resident, to: TelegramLink, cardinality: "1 to many", meaning: "writes from"}
  - {from: Resident, to: SignInCode, cardinality: "1 to many", meaning: "receives"}
  - {from: Resident, to: Report, cardinality: "1 to many", meaning: "sends"}
  - {from: Document, to: Clause, cardinality: "1 to many", meaning: "contains"}
  - {from: Clause, to: Rule, cardinality: "1 to many", meaning: "justifies"}
  - {from: Case, to: Report, cardinality: "1 to many", meaning: "is about; exactly one in U1"}
  - {from: Case, to: Emergency, cardinality: "1 to 0..1", meaning: "was opened from"}
  - {from: Case, to: Proposal, cardinality: "1 to many", meaning: "is decided by; exactly one in U1"}
  - {from: Rule, to: Proposal, cardinality: "0..1 to many", meaning: "gives the payer"}
  - {from: Clause, to: Proposal, cardinality: "0..1 to many", meaning: "is quoted in"}
  - {from: Case, to: Split, cardinality: "1 to many", meaning: "is priced by"}
  - {from: Split, to: Charge, cardinality: "1 to 0 or 10", meaning: "is recorded as"}
  - {from: Apartment, to: Charge, cardinality: "1 to many", meaning: "owes"}
  - {from: Case, to: CaseEvent, cardinality: "1 to many", meaning: "has the history"}
  - {from: Case, to: OutgoingMessage, cardinality: "0..1 to many", meaning: "is reported in"}
  - {from: Case, to: AwaitedInput, cardinality: "0..1 to 0..1", meaning: "waits for a price"}
  - {from: Report, to: AwaitedInput, cardinality: "0..1 to 0..1", meaning: "waits for a place"}
```

## Summary

| Group | Entities | Where |
|---|---|---|
| Building and rules | Apartment, Document, Clause, Rule | Tables |
| People | Resident; TelegramLink, SignInCode (U2) | Tables; private store |
| Conversation | AwaitedInput, HandledMessage | Private store |
| Cases and money | Report, Case, Proposal, Split, Charge, CaseEvent, Emergency (U2) | Tables |
| Messages | OutgoingMessage | Private store |

**Added to the attributes in `components.md`:** the apartment number of a place inside an apartment, `exemptionReason`, `originKey`, `unclearReason`, `sequence`, `priceKey`, `placeAnswer`, `answerMessageKey`, `answerReceivedAt`, `answerMeaning`, `readAttempts`, `audience`, `attempts` and `nextAttemptAt`. HandledMessage is now saved when a message arrives, with its meaning, and marked as finished at the end. They are needed to repeat a step safely, to explain a decision, or to resend a message. No entity was added.

**Lists that U2 extends without changing a table:** the kinds of awaited value and of outgoing message.
