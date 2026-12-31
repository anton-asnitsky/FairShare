# Entities: U4, notices and reminder

What U4 adds to the data of the first release and of U3. It follows `components.md`, `requirements.md`, and the scope in `unit-of-work.md` and `unit-of-work-story-map.md`. `[Q1]` to `[Q3]` and `[Summary]` are Anton's answers in `functional-design-questions.md`.

Three private tables are new: Notice, ClosingNotice and ReminderDay. No existing table gets a new column.

```yaml
entities:
  - name: Notice
    owner: Notices
    store: private
    new_in: U4
    description: "One version of a message to all signed-in residents about one case"
    attributes:
      - {name: noticeId, type: integer, required: true, min: 1, description: "Counts up; the same for all versions of a notice"}
      - {name: version, type: integer, required: true, min: 1}
      - {name: caseId, type: integer, required: true, references: Case}
      - {name: source, type: choice, required: true, allowed: [ai, own]}
      - {name: originKey, type: text, required: true, unique: true, description: "Key of the button press or text that made this version"}
      - {name: text, type: long text, required: false, description: "The whole message as residents get it, with its fixed lines. Empty while it is being drafted and when there is no draft"}
      - {name: basis, type: text, required: true, description: "The proposal of the case, and whether the case was decided, when this version was begun"}
      - {name: status, type: choice, required: true, allowed: [drafting, noDraft, unsent, sending, finished, replaced, discarded, ended], default: drafting}
      - {name: warnings, type: list of choice, required: false, allowed: [apartmentNumber, emergencyWord], description: "Only for an own text"}
      - {name: attempts, type: integer, required: true, min: 0, max: 3, default: 0}
      - {name: recipients, type: list of Resident, required: false, description: "Fixed when Send counts"}
      - {name: createdAt, type: datetime, required: true}
      - {name: endKey, type: text, required: false, unique: true, description: "Key of the press of Send or Discard that counted"}
      - {name: sentAt, type: datetime, required: false}
      - {name: summaryAt, type: datetime, required: false, description: "When the summary of the delivery was prepared"}
    constraints:
      - "noticeId and version together are unique"
      - "At most one version of a case is drafting, noDraft or unsent"
      - "Text, recipients and sentAt never change once the status is sending"
      - "No text appears in a log"
    relationships:
      - "Case 1 to many Notice"
      - "Notice many to many Resident, as recipients"

  - name: ClosingNotice
    owner: CaseManager
    store: private
    new_in: U4
    description: "That the closing message of a case is due. A case without one was closed before U4 and stays silent"
    attributes:
      - {name: caseId, type: integer, required: true, unique: true, references: Case}
      - {name: dueAt, type: datetime, required: true, description: "The first press of Close that was allowed"}
      - {name: finishedAt, type: datetime, required: false, description: "When a message was prepared for everyone who can get one"}
    constraints:
      - "Counts only when the case is closed"
      - "Holds no text and no resident"
    relationships:
      - "Case 1 to 0..1 ClosingNotice"

  - name: ReminderDay
    owner: DailyReminder
    store: private
    new_in: U4
    description: "That the reminder of one day is done"
    attributes:
      - {name: day, type: date, required: true, unique: true, description: "The date in Israel"}
      - {name: result, type: choice, required: true, allowed: [sent, nothingDue]}
      - {name: doneAt, type: datetime, required: true}
    constraints:
      - "One for each day"

  - name: AwaitedInput
    owner: ConversationRouter
    store: private
    changed_in: U4
    description: "Its columns stay the same. New kind: noticeText, with the case"
    constraints:
      - "Counts as an awaited value of the committee head, so only one is open at a time (BR8.21)"

  - name: OutgoingMessage
    owner: Outbox
    store: private
    changed_in: U4
    description: "Its columns stay the same. New kinds for residents: notice, closing. New kinds for the committee head: noticePreview, noticeReply, noticeSummary, reminder"
    constraints:
      - "The kinds notice and closing have no buttons"

  - name: HandledMessage
    owner: ConversationRouter
    store: private
    changed_in: U4
    description: "Its columns stay the same. New meanings: noticeButton and noticeText. Which notice a press ended or began is read from the Notice (originKey, endKey), so no column for the version is needed"

  - name: CaseEvent
    owner: CaseManager
    store: NocoDB
    changed_in: U4
    description: "Its columns stay the same. New actions: noticeSent, noticeDiscarded, closingSent"
    constraints:
      - "None of them is a new state, so the waiting time of a case does not change (BR16.4)"
      - "The line names the number of recipients, never the text"
```

## Summary

| Entity | Kept in | Why |
|---|---|---|
| Notice | Private store | Nothing is sent without Send, and a stop in between neither loses nor repeats a copy |
| ClosingNotice | Private store | Everyone who reported hears about the closing once; older cases stay silent |
| ReminderDay | Private store | One reminder a day, also after a late start |

**Backups:** the three tables may be missing in a backup and then start empty (BR20.1).

**Difference from `components.md`:** the Notice also has `originKey`, `endKey`, `basis`, `warnings`, `attempts` and `summaryAt`. They are needed for Q1, the warnings, and to recognise a press after a stop.
