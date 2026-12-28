# Entities: U2, sign-in, corrections and exceptions

What U2 adds to the data of U1. U1 created every table with its final columns, so `../../u1-report-to-split/functional-design/entities.md` still describes the 17 entities. This file lists one new entity and, for each changed one, only the attributes that U2 fills or uses in a new way. It follows `components.md`, `requirements.md`, and the scope in `unit-of-work.md` and `unit-of-work-story-map.md`. `[Q1]` to `[Q5]` are Anton's answers in `functional-design-questions.md`.

No column is added to an existing table. U2 starts with new, empty tables [Q4].

```yaml
entities:
  - name: Draft
    owner: CaseManager
    store: private
    new_in: U2
    description: "A correction or a change of shares that the committee head has begun. It counts from the moment decidedAt is saved"
    attributes:
      - {name: caseId, type: integer, required: true, unique: true, references: Case}
      - {name: kind, type: choice, required: true, allowed: [correction, shares]}
      - {name: basedOn, type: integer, required: true, min: 1, description: "Number of the proposal (correction) or of the split (shares) that it changes"}
      - {name: place, type: choice, required: false, allowed: Place, constraints: "never unknown"}
      - {name: placeApartment, type: integer, required: false, references: Apartment, constraints: "required only for insideApartment"}
      - {name: fault, type: choice, required: false, allowed: Fault, constraints: "never unknown"}
      - {name: payer, type: choice, required: false, allowed: [shared, privateOwner, covered], constraints: "never together with place or fault"}
      - {name: responsibleApartment, type: integer, required: false, references: Apartment, constraints: "required only for privateOwner"}
      - {name: shares, type: list of apartment and agorot, required: false, constraints: "required for kind shares before a reason is asked"}
      - {name: reason, type: text, required: false, constraints: "1 to 500 characters; empty only when nothing known was changed"}
      - {name: lastKey, type: text, required: true, description: "Key of the last press or text that changed the draft"}
      - {name: expiresAt, type: datetime, required: true, description: "30 minutes after the last press or question"}
      - {name: decidedAt, type: datetime, required: false, description: "From here on the change counts and is always completed"}
    constraints:
      - "Place, placeApartment and fault hold the final values, also those that were kept"
      - "At most one for a case"
      - "Removed when it is applied, cancelled or expired, or when another action on the case ends it"

  - name: Resident
    owner: Identity
    changed_in: U2
    attributes:
      - {name: emailFingerprint, type: text, required: false, unique: true, description: "Made from the address and a private key; the address cannot be read back. A resident without one cannot sign in"}
    constraints:
      - "Exactly one resident for each apartment"

  - name: TelegramLink
    owner: Identity
    changed_in: U2
    description: "Now created by a successful sign-in. The private file for links made by hand still works, but stays empty"

  - name: SignInCode
    owner: Identity
    changed_in: U2
    attributes:
      - {name: codeId, type: text, required: true, unique: true, description: "Key made from the message that asked for the code"}
      - {name: residentId, type: text, required: false, references: Resident, description: "Empty when the address is not known. Such a code never signs anyone in"}
      - {name: codeFingerprint, type: text, required: true, description: "Made from the code, the account and a private key"}
    constraints:
      - "At most one valid code for one account"
      - "The code itself is never stored"

  - name: AwaitedInput
    owner: ConversationRouter
    changed_in: U2
    attributes:
      - {name: kind, type: choice, required: true, allowed: [place, price, reason, shares]}
      - {name: caseId, type: integer, required: false, references: Case, constraints: "required for price, reason and shares"}
    constraints:
      - "At most one of price, reason and shares at a time"

  - name: HandledMessage
    owner: ConversationRouter
    changed_in: U2
    attributes:
      - {name: meaning, type: choice, required: true, allowed: [report, placeAnswer, price, button, notLinked, signInEmail, signInCode, alreadySignedIn, reason, shares, openEmergency]}
      - {name: caseId, type: integer, required: false, references: Case, constraints: "required for price, button, reason and shares"}

  - name: Report
    owner: CaseManager
    changed_in: U2
    description: "Can also be made from an emergency of a signed-in resident. Its key is then that of the emergency message, and it is saved as read, with place and fault unknown and urgency urgent"

  - name: Emergency
    owner: CaseManager
    changed_in: U2
    attributes:
      - {name: emergencyId, type: text, required: true, unique: true, description: "Key made from messageKey"}
      - {name: messageKey, type: text, required: true, unique: true}
      - {name: text, type: text, required: true, constraints: "email addresses and any 6 digits in a row are hidden"}
      - {name: senderApartment, type: integer, required: false, references: Apartment, description: "Empty when the sender is not signed in or was not checked"}
      - {name: receivedAt, type: datetime, required: true}
      - {name: alertedAt, type: datetime, required: false}
      - {name: caseId, type: integer, required: false, references: Case, description: "Set by 'Open a case'"}

  - name: Case
    owner: CaseManager
    changed_in: U2
    attributes:
      - {name: originKey, type: text, required: true, unique: true, description: "Key of the report or the emergency that opened it"}
      - {name: joinedToCaseId, type: integer, required: false, references: Case, constraints: "required exactly when the state is joined; never the case itself"}
      - {name: currentProposalId, type: text, required: false, references: Proposal, description: "May name a proposal that is still being made; no button works until it exists"}

  - name: Proposal
    owner: CaseManager
    changed_in: U2
    attributes:
      - {name: source, type: choice, required: true, allowed: [rule, aiSuggestion, none], description: "none with a payer means that the committee head chose the payer"}
      - {name: unclearReason, type: choice, required: false, allowed: [noRule, conflictingRules, placeOrFaultUnknown, notAFault, modelUnavailable, noDocument, suggestionRejected, suggestionUnavailable], description: "The last three are new; see BR7.9"}
      - {name: quote, type: text, required: false, description: "For a rule the clause text, as in U1. For an AI suggestion only the checked quote, as it stands in the clause"}
      - {name: relatedCaseIds, type: list of integers, required: false, references: Case}
      - {name: status, type: choice, required: true, allowed: [current, approved, rejected, replaced]}
    constraints:
      - "source is aiSuggestion exactly when clauseId and quote are filled and ruleId is empty"
      - "The proposal that counts is always the case's currentProposalId"

  - name: Split
    owner: CaseManager
    changed_in: U2
    attributes:
      - {name: priceKey, type: text, required: true, unique: true, description: "Key of the message that gave the price or, for changed shares, the reason"}
      - {name: changeReason, type: text, required: false, constraints: "required when shares were changed by hand"}

  - name: CaseEvent
    owner: CaseManager
    changed_in: U2
    attributes:
      - {name: eventId, type: text, required: true, unique: true, description: "As in U1. For joined it also contains the report or emergency that moved"}
      - {name: reason, type: text, required: false, description: "For corrected: old and new values, then the typed reason. For joined: the other case. For priced: the reason for changed shares"}
    constraints:
      - "corrected and joined are now used"

  - name: OutgoingMessage
    owner: Outbox
    changed_in: U2
    attributes:
      - {name: kind, type: choice, required: true, description: "U1's kinds, plus codeSent, tooManyCodes, wrongCode, signedIn, correctStep, askReason, askShares, inputRefused, nothingChanged, draftCancelled, reportJoined, caseJoined"}
      - {name: buttons, type: list of action and target, required: true, constraints: "at most 12, in rows"}
    constraints:
      - "Never holds a sign-in code or an email address"

relationships:
  - {from: Case, to: Draft, cardinality: "1 to 0..1", meaning: "is being changed by"}
  - {from: Case, to: Report, cardinality: "1 to many", meaning: "is about; none for an emergency from someone who is not signed in"}
  - {from: Case, to: Emergency, cardinality: "1 to many", meaning: "was opened from, or took over by joining"}
  - {from: Case, to: Case, cardinality: "0..1 to many", meaning: "took over the joined cases"}
  - {from: Case, to: Proposal, cardinality: "1 to many", meaning: "is decided by; the last one counts"}
```

## Summary

| Entity | What U2 does with it |
|---|---|
| Draft | New. Keeps an unfinished correction or change of shares, so a crash neither loses nor half-applies it |
| Resident, SignInCode, TelegramLink | Filled by the email sign-in |
| AwaitedInput, HandledMessage, OutgoingMessage | New kinds; no new columns |
| Emergency | Saved, and linked to a case after "Open a case" |
| Case, Proposal, Split, CaseEvent | Corrected, joined and changed records, in the columns that U1 already has |

Draft is the only addition to the entities in `components.md`. It is private because it holds typed text that does not count yet. The entities of U1 that are not listed here do not change.
