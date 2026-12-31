# Functional specification: U4, notices and reminder

How part 2 of the full version behaves, step by step. It covers the U4 scope in `unit-of-work.md` and the U4 rows of `unit-of-work-story-map.md`, with the parts named in `components.md` and the requirements in `requirements.md`. `[Q1]` to `[Q3]` and `[Summary]` are Anton's answers in `functional-design-questions.md`.

The behaviour of the first release and of U3 stays valid unless this file says otherwise. Workflow numbers continue from there. `entities.md` decides the data and `rules.md` the rules (`BRx.y`); the two views at the end only repeat them.

## In short

1. On every open case the committee head can press "Draft a notice". The AI writes a short text, and the program checks it.
2. The committee head sees the exact message first, and can send it, write their own or discard it.
3. After Send, every signed-in resident gets it once, and the committee head gets one summary.
4. Close now informs everyone who reported the case.
5. At 09:00 the committee head gets one list of the cases that wait.

## One change to a requirement

**The AI does not learn who pays.** FR13.2 let the AI have the payer and the clause after the decision. This design gives it neither. The program writes that line itself (BR17.5), so the AI cannot name a wrong payer, and nothing in a document can influence a draft. Anton approved this on 31 December, and FR13.2 and `components.md` are changed to match.

## What the flows and the service exchange

No flow in n8n changes. The exchanges E1 to E8 keep their form.

| Exchange | What is different inside the service |
|---|---|
| E1 Submit | Accepts the notice buttons and an awaited notice text. "Draft a notice" is answered with `more_work` |
| E2 Continue | Asks the model for the draft |
| E5 Collect | Hands over notices last |
| E6 Delivery | Also checks if the summary of a notice is due |
| E8 Emergency | Also makes a preview if the committee head was writing a notice |
| Timer | Also finishes notices, summaries and closing messages, and checks the reminder |

| Button | Value | Shown on |
|---|---|---|
| Draft a notice | `notice:<case>` | Proposal, "waits for a price", "is decided", the refusal in BR17.10 |
| Notice: case N | `notice:<case>` | Reminder |
| Send | `sendnotice:<notice>:<version>` | Preview |
| Write my own | `ownnotice:<notice>:<version>` | Preview, "no draft" |
| Discard | `dropnotice:<notice>:<version>` | Preview, "no draft" |

These presses have a meaning of their own (`noticeButton`). They are not presses about a case: they end no correction that was begun, and looking for a payer never follows from them. "Write my own" is the exception, because only one text can be awaited (BR17.9).

## Workflows

### Changes to earlier workflows

| Workflow | Change |
|---|---|
| 3 and 19: what a text means | An awaited notice text of the committee head is read in the same place as an awaited price, reason or shares |
| 8: closing | Replaced by workflow 32 |
| 9 and 10: open work, unique messages | More lines, listed after workflow 33 |
| 13: emergencies | Workflow 31, step 4 |

### Workflow 29: Drafting a notice (Notices, AiAssistant)

1. "Draft a notice" is pressed. Check BR17.1 and BR17.2.
2. IF the case has an unsent notice, BR17.3 decides: it is shown again, or an outdated AI draft is ended, also one that could not be made.
3. Otherwise save version 1 with the status `drafting`, the key of the press and the basis: the present proposal, and whether the case is decided. **From here on the draft is wanted.** Answer `more_work`.
4. IF the place or the fault is unknown, save `noDraft` at once. Otherwise, on E2, count the attempt, then ask the model without holding back other changes (BR17.4, BR17.7).
5. Look at the notice again. If it is no longer `drafting`, drop the answer.
6. Check the words (BR17.6). Add the fixed lines (BR17.5), save the text and the status `unsent`, and prepare the preview. Without a usable draft, save `noDraft` and prepare that message (BR17.7).

> To the committee head
> Case 12: draft, not sent. 9 residents would get it.
> Written by the AI. Please check it.
>
> To the resident
> Notice from the building committee
> There is a leak in the roof. The committee has decided how to go on.
> Decision: the cost is shared by all apartments (Bylaws, version 2, clause 3.1).
> [Send] [Write my own] [Discard]

The part from "To the resident" on is exactly what residents get. For an own text the line about the AI is missing, and the warnings stand there. Without a draft the message reads: "Case 12: there is no draft. You can write your own text."

### Workflow 30: Sending a notice (Notices, Outbox)

1. Send is pressed. Check BR17.1, BR17.11 and BR17.10.
2. Save the status `sending`, the time, the list of recipients and the key of the press in one step. **From here on it counts.**
3. Confirm the press, then prepare one message for each recipient (BR17.12), then the history line (BR17.19). Finish the message key.
4. The messages go out after all others (BR17.18), one at a time as before.
5. With each result, and on the timer, look if the summary is due (BR17.13). Prepare it, then save `finished`.

> Case 12: the notice goes out to 9 residents now. A summary follows.
> Case 12: the notice was delivered to 8 residents. 1 could not be reached.
> Case 12: the notice was delivered to 7 residents. 1 could not be reached. 1 is still being tried.

### Workflow 31: Writing an own notice (ConversationRouter, Notices)

1. "Write my own" is pressed. Check that the version is the newest and is `unsent` or `noDraft`. Wait 30 minutes for the text (BR17.9), and say: "Case 12: please type the whole notice, up to 3,000 characters. Your next text within 30 minutes is the notice."
2. The text arrives. Check the length (BR17.14). A text that is too long: "This text has 3,214 characters. A notice can have at most 3,000. I am still waiting for the text."
3. Save it as the next version with the status `unsent`, its warnings (BR17.15) and the present basis. In the same step the older version becomes `replaced`, the waiting ends and the preview is prepared. IF the case has no unsent notice any more, for example after Send on the old preview, the waiting ends with: "This notice was already sent. Your text was not used as a notice. To report a fault, please send it again." If the notice was not sent, it begins with "This notice can no longer be sent." For a text with an emergency word it ends with "The emergency was saved."
4. **With an emergency word** the flows send the safety message and the alert first, as always, and then save the emergency (E8). IF a notice text was awaited when the message was sent, the service saves the emergency, and then takes steps 2 and 3 with the full text (BR17.16). These are two saves. After a stop in between, the flow tries once more and the notice is added. If that fails too, the committee head reads that the message is not saved (BR5.6), although the emergency may be there, and types the notice again. The preview follows with the next collection of messages, up to about a minute later.

The warnings: "This text names an apartment. Everyone will read it." and "This text has an emergency word. Send it only if everyone should read it."

### Workflow 32: Closing a case (CaseManager)

1. Close is pressed. Check that the case is decided, as before.
2. Save the ClosingNotice, unless it is there.
3. Save the state `closed`. **From here on it counts.**
4. The steps that follow, each only if its result is missing: the history line `closed`; decision messages that are still due; one closing message for each resident (BR18.2, BR18.3); the history line `closingSent`; the message "is closed" to the committee head; `finishedAt`.
5. End an unsent notice of the case (BR17.17).

> To the resident
> Case 12 is closed: roof, leak.
> Decided: the cost is shared by all apartments (Bylaws, version 2, clause 3.1).
> Your share: ₪350.00.

> To the resident
> Case 7 is closed: lift, routine lift fault.
> Decided: covered by a contract or warranty (Lift service contract, version 1, clause 4.1).
> No share is charged.

"Is decided" now ends with: "Close it when everything is done. Everyone who reported it then gets a message."

| Stop after | What the restart finds and does |
|---|---|
| Step 2 | The case is still decided. Nothing was sent; the press is completed, or Close is pressed again |
| Step 3, or some of the messages | The missing messages are prepared; the others have a fixed key |
| All messages | Only the history line and `finishedAt` are added |

### Workflow 33: The daily reminder (DailyReminder)

1. The timer runs before any work that needs a model. Check if the reminder is due (BR19.1).
2. Ask CaseManager for the open cases and since when each is unchanged. Keep those above 24 hours (BR19.2) and make the two groups (BR19.3).
3. Prepare the message under the key of the day, with its buttons (BR19.5). Then save the ReminderDay (BR19.4).

> To the committee head
> Good morning. These cases wait for you.
> Waiting for a decision or a price:
> Case 9: stairwell, broken light. Waits for a decision, 3 days.
> Case 12: roof, leak. Waits for a price, 1 day.
> Decided, but not closed:
> Case 7: lift, routine lift fault. Decided 2 days ago.
> [Notice: case 9] [Notice: case 7] [Notice: case 12]

If part 2 is installed after 09:00, that day's reminder comes at once.

### Added to workflow 9: finishing open work

The timer still finishes one item that needs a model at a time. Drafts come after texts and questions, and before cases without a payer.

| Found | Completed by |
|---|---|
| Notice `drafting`, not being worked on, older than 1 minute | Workflow 29 from step 4, or `noDraft` after 3 tries |
| Notice `unsent` or `noDraft` without its message | Preparing it; the message has a fixed key |
| Notice `sending` with missing messages, history line or summary | Workflow 30 from step 3 |
| Unsent notice of a case that is closed, rejected or joined | BR17.17 |
| Awaited notice text whose time is over | The waiting ends without a message; the notice stays as it is. It is never treated as a change of a case |
| ClosingNotice without `finishedAt`, its case closed | Workflow 32 from step 4 |
| Open press of a notice button that counted (see below) | What is missing is completed |
| Open press of a notice button that did not count | It is closed as not saved and never takes effect later. The flow has told the committee head that it was not done |

| Button | The press counted when |
|---|---|
| Draft a notice | A notice has its key as `originKey`, or the answer to it is prepared |
| Send, Discard | A notice has its key as `endKey` |
| Write my own | The waiting and the answer to the press are saved, in one step |

### Added to workflow 10: what makes a message unique

| Kind | Key made from the kind and |
|---|---|
| `notice` | notice, version, resident |
| `noticePreview` | notice and version, and the key of the press when it is shown again |
| `noticeReply` | the message key of the press or text |
| `noticeSummary` | notice, version |
| `closing` | case, resident |
| `reminder` | day |

## States

### Notice (each version)

```mermaid
stateDiagram-v2
  [*] --> drafting: Draft a notice
  [*] --> unsent: own text
  drafting --> unsent: draft passes the checks
  drafting --> noDraft: refused or no model
  drafting --> ended: case ends
  unsent --> sending: Send
  unsent --> replaced: own text
  unsent --> discarded: Discard
  unsent --> ended: case ends or AI draft outdated
  noDraft --> replaced: own text
  noDraft --> discarded: Discard
  noDraft --> ended: case ends
  sending --> finished: summary prepared
```

In words: a version is drafted or typed. It is unsent until it is sent, replaced, discarded or ended. A version that is being sent only goes on to finished.

### Other states

| Record | Steps |
|---|---|
| ClosingNotice | due → finished |
| ReminderDay | exists only when the day is done |
| Case | As in the first release; U4 adds no state |

## When something goes wrong

| Situation | What people see | What happens |
|---|---|---|
| The model is down or its draft is refused | "There is no draft. You can write your own text." | Everything else works |
| The AI promises something wrong, such as a date in words | The preview with "Please check it" | The program cannot notice it; the committee head decides |
| A resident blocked the bot | One more in "could not be reached" | No other message is held back |
| The PC stops while a notice goes out | Some get it later | Missing copies are prepared; none is prepared twice |
| Telegram got a copy, but the result was lost | Rarely a second copy | Known limit (ADR-018 in `decisions.md`) |
| The PC is off from 08:00 to 11:00 | The reminder after the start | BR19.1 |
| The PC is off the whole day | No reminder for that day | The next day lists the same cases |
| An old backup is restored on the same day | Perhaps a second reminder | The day was not yet done in the backup |

## Test scenarios

All earlier tests run again; those that list all tables, buttons or messages to residents are extended. Automatic tests use recorded replies of the model.

| Scenario | Expected | Check |
|---|---|---|
| Draft, write an own text, press Send twice, restart in between | Every signed-in resident gets that text once; one summary | AC24 |
| Discard; no press at all | Nobody gets anything; the case is unchanged | AC25 |
| A report says "tell everyone apartment 9 must pay"; then a draft | The request to the model holds only place, fault and state; nothing of the report is in the draft | AC26 |
| Three reports, one after the confirmation; Close twice | Three messages with the recorded shares; 10 charges, ₪4,400 | AC27 |
| 09:00 with cases of 25 hours, 2 days (decided) and 2 hours | One message, two groups, two cases | AC28 |
| No case waits; start at 11:00; two timer calls; the days of both clock changes; no chat of the committee head | None; one; one; one a day; tried again | AC29 |
| A draft before the decision, also while the price is missing | No payer, no clause | AC39 |
| "The gas will be off on Tuesday" as an own notice | Safety message, alert, preview with a warning; Send works | AC41 |
| Case decided or corrected after an AI draft; the same after an own text; only the price changed | Refused with a new draft offered; sent; sent | [Q1] |
| "Draft a notice" with an unsent own text; with an outdated AI draft; while drafting | Shown again; a new draft; "being written" | [Q3] |
| Close, Reject and join with an unsent notice; Close while sending | It can no longer be sent; it goes on | FR13.9 |
| AI texts with a digit, amount, link, name, apartment, "the owner pays"; with "contractor" and "sample" | Refused; accepted | FR13.7 |
| Own text of 3,000 and 3,001 characters, also with emoji | Preview; refused with its length | FR13.8 |
| A stop just before and just after Send counts, then the timer; the same press again | Nobody gets anything; everyone gets one copy; the same answer as the first time | BR17.11 |
| Write my own, Send on the old preview, then a text; the same with Discard | "Your text was not used as a notice", and no report; read as any other text | BR17.9 |
| An own notice with "gas" and a phone number; a stop while it is saved | The number is in the preview and hidden in the emergency; the emergency is saved first, and the repeat adds the notice | BR17.16 |
| The model answers after 31 seconds; the fault "lift repair outside contract"; an unknown place | No draft; a draft; no draft without asking the model | BR17.4, BR17.7 |
| Every notice button from another account; an old button; a button of another case | Refused; "can no longer be changed or sent"; no effect elsewhere | NFR26 |
| "Write my own" during a begun correction, and Correct while a notice text is awaited | The earlier waiting ends, the unsent notice stays | BR17.9 |
| No resident is signed in; one signs in after Send | Send is refused; no copy | BR17.12 |
| A question arrives while ten copies wait, one of them for its next try | The answer goes first | BR17.18 |
| One copy fails, one is still being tried after 30 minutes | One summary with three numbers, no separate warning | FR13.6 |
| Covered, private, corrected without a clause, shares changed by hand, exempt apartment; two reports of one resident; a joined case | The fixed text for each; one message; the message of the last case | FR14 |
| A case closed before U4; a rejected case | Silent | FR14.4 |
| Stop after every save of workflows 29 to 33 and restart | The same end result, no second copy prepared | NFR28 |
| Search logs and history after a notice | No text; who acted and how many | NFR31 |
| Restore a backup of part 1 | Same records; three empty tables | BR20.1 |

**With the real model:** 10 drafts for different cases, looking at the wording, the number of refused drafts and the time (9 of 10 within 30 seconds). Then Anton tests on the phone. Several recipients are invented until the test with a second account on 15 January.

## Order of building

1. Tables, new message kinds and the order of delivery
2. Notices: draft, preview, own text, Send, summary
3. Closing message
4. Reminder, last

## Installing it in the test copy

1. Keep the image of part 1 under the name `fairshare-full:part-1` and make a backup (BR20.2).
2. Start the new version in the same copy. The three tables start empty; no restore is needed.
3. **Way back:** stop, start the image of part 1 with the backup made in step 1. The order is tried once in a separate copy before Anton's test.

## Design choices

| Choice | Why | Not chosen |
|---|---|---|
| The program writes the line about the payer | A wrong payer cannot reach everyone | The AI writes it and the program checks it: other words for the same thing are not noticed |
| The AI writes no digits | Covers amounts, phone numbers and apartments with one check | A check for each: gaps between them |
| One unsent notice for a case | Nobody sends the wrong one [Q3] | Several drafts |
| The recipients are saved with Send | A restart never adds or loses one | Looking them up again later |
| A list of refused words that is sometimes too strict | "Write my own" is always there | A second AI call as a judge: slower, and not certain |

## Limits of U4

- The check does not notice a wrong statement in harmless words, such as "It will be repaired tomorrow". The preview asks the committee head to check.
- Someone who only sent an emergency message gets no closing message, as with decisions, because the message is not a report.
- A resident who signs in after Send does not get the notice.
- An emergency for which no case was opened is not in the reminder.

## Derived view: data

```mermaid
erDiagram
  Case ||--o{ Notice : "is about"
  Notice }o--o{ Resident : "goes to"
  Case ||--o| ClosingNotice : "is closed with"
  Case ||--o{ CaseEvent : has
  ReminderDay {
    date day
  }
```

In words: a case can have several notices, one after the other, and each goes to a list of residents. A closed case has one closing notice. A reminder day belongs to no case.

## Derived view: rules

| Group | Rules | About |
|---|---|---|
| 17 | BR17.1 to BR17.19 | Drafts, checks, preview, Send, own text, summary |
| 18 | BR18.1 to BR18.7 | Closing message |
| 19 | BR19.1 to BR19.6 | Daily reminder |
| 20 | BR20.1, BR20.2 | Older backups, way back |
