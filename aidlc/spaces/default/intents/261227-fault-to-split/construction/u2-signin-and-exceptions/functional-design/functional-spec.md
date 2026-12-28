# Functional specification: U2, sign-in, corrections and exceptions

How piece 2 behaves, step by step. It covers the U2 scope in `unit-of-work.md` and the U2 rows of `unit-of-work-story-map.md`, with the parts named in `components.md` and the requirements in `requirements.md`. `[Q1]` to `[Q5]` are Anton's answers in `functional-design-questions.md`.

Everything in U1's `../../u1-report-to-split/functional-design/functional-spec.md` stays valid unless this file says otherwise. Workflow numbers continue those of U1. `entities.md` decides the data and `rules.md` the rules (`BRx.y`); the two views at the end only repeat them.

## In short

1. A resident sends an email address, gets a 6-digit code by email and types it in Telegram. From then on they can report faults.
2. A report of the same place and fault joins the open case. Similar cases are named in the proposal.
3. When no rule can be used, the larger AI model may suggest who pays, with a quote that FairShare checks.
4. With "Correct", the committee head chooses another place, fault or payer from lists, until the price is confirmed.
5. With "Change shares", they type other amounts for some apartments. The sum must match the price exactly.
6. Emergencies are saved, and "Open a case" on the alert turns one into a case.

## What the flows and the service exchange

The exchanges E1 to E7 stay. U2 adds one exchange, some fields and more buttons. An older flow keeps working with the new service, so the service is updated first and the flows after it.

| Exchange | What is new |
|---|---|
| E1 Submit | For the button "Open a case" also `alertText`: the text of the alert, as Telegram returns it with the press. Empty when Telegram returns none. A button press can now also be answered with `more_work` |
| E2 Continue | Also completes a correction and an AI suggestion |
| E3 Sender's apartment | Unchanged |
| E5 Collect | Up to 12 buttons in one message, in rows of up to 3 |
| **E8 Emergency** | New: saves one emergency. Changes data; safe to repeat |

| Exchange | Request fields | Answer fields |
|---|---|---|
| E8 | `messageKey`, `account`, `receivedAt`, `text`, `alertedAt` | `result` (`done`, `not_saved`) |

- E8 counts as failed after 8 seconds or with any answer but `done`. The service finds the apartment itself from the account.
- If MessageFlows cannot show all buttons of a message, it reports the delivery as failed, so that the message is not lost without a trace.
- **A button value** can now have a fourth part: `action:case:number:choice`. It is still at most 64 characters. `number` is that of the proposal, or of the split for shares.

| Button | Value | Shown with |
|---|---|---|
| Correct | `correct:12:1` | The proposal, and every message that offers Enter price |
| Place and fault; Who pays | `fixplace:12:1`, `fixpayer:12:1` | After Correct |
| A place, a fault, a payer, or Keep | `setplace:12:1:roof`, `setfault:12:1:leak`, `setpayer:12:1:shared`, `setplace:12:1:keep`, `setfault:12:1:keep` | Their list |
| An apartment | `setapt:12:1:6` | After "inside an apartment" or "private owner" |
| Cancel (a correction or a change of shares) | `canceldraft:12:1` | Every step of it |
| Change shares | `shares:12:2` | The shares |
| Open a case | `open:tg-<update number>` | The alert. The number is the message key of the emergency, not of a case |

## Workflows

### Changes to the workflows of U1

| Workflow of U1 | Change |
|---|---|
| 1, step 2 | A text that is only an email address is not checked for emergency words (BR5.9) |
| 1, step 5 | E2 is also called when a button press is answered with `more_work` |
| 2, step 4 | Continues with workflow 13 |
| 3, step 3 | The order of meanings is BR8.20 |
| 4 and 5 | Unchanged. What they send to workflow 6A now goes to workflow 15 |
| 6A | Replaced by workflow 15 |
| 6B, 6C, 7, 8 | Also check BR8.22. Reject also removes a draft that does not count yet |
| 6B step 4, 8 step 6 | The decision message goes to everyone in BR10.5, with the text of BR10.6 |
| 9 | More lines, listed after workflow 18 |

### Workflow 12: Signing in (ConversationRouter, Identity, Outbox)

**An email address**

1. If the account has a link, prepare the "you are signed in" text and finish (BR3.9).
2. If a code record with the key of this message exists, continue with step 4. If the account already has 3 codes in the last hour, prepare the "too many tries" text and finish (BR3.6).
3. Make a code. Save its record, with its fingerprint and with the resident if the address is known, under a key made from the message key. The save also cancels the earlier valid code (BR3.7).
4. Prepare the fixed reply (BR3.5) and mark the message key as finished. The answer to MessageFlows is `done`.
5. Only now, and only for a known address, send the email in the background (BR11.14). Then forget the code and the address.

A repeat of the message finds the record and sends no second email. If the service stopped before step 5, no email arrives, and the resident sends the address again.

**Six digits**

1. If the account has a link, prepare the "you are signed in" text. This also completes a sign-in that was interrupted after step 3.
2. Compare with the newest code of the account (BR3.7). If it is wrong, save the attempt, and with the third the status `blocked`. Then prepare the fixed text and finish. After a crash one wrong attempt can be counted twice, never zero times.
3. If it is right, save the link. **From here on the sign-in counts.**
4. Mark the code as used, prepare the "you are signed in" text and finish.

**Anything else** from an account without a link gets "please send your email address".

If the service is down, the text goes to the committee head with addresses and 6-digit numbers hidden (BR11.6).

### Workflow 13: Saving an emergency (MessageFlows, CaseManager, E8)

1. The safety message and the alert were sent as in workflow 2. The alert now has the button "Open a case" (BR5.9).
2. Call E8. The service looks for the emergency by its key and saves it if it is missing, with addresses and 6-digit numbers hidden (BR5.6).
3. On a failure try once more. If it fails again, tell the committee head: "Not saved yet. The button Open a case still works."

### Workflow 14: "Open a case" (ConversationRouter and CaseManager)

1. Check the committee head (BR8.5).
2. Look for the emergency by the key in the button. If it is missing, save it from `alertText` (BR5.8). Without a text, prepare the message that asks them to report the fault themselves, and finish.
3. Look for a case that this emergency opened. If there is one, name it and finish; missing steps are completed first.
4. Create the case: waiting for a decision, place and fault unknown, urgent, with the emergency's key as its origin. **From here on it counts.**
5. Link the emergency to the case.
6. If the sender's apartment is known, save a report for its resident, already linked to the case.
7. Save the event "reported", then an unclear proposal (reason placeOrFaultUnknown), the event "proposed", and the proposal message with Correct and Reject. It shows the emergency text.

The committee head then chooses place and fault with Correct. Because both were unknown, no reason is needed [Q5].

### Workflow 15: Joining or opening a case (CaseManager; replaces workflow 6A)

1. If the report already has a case, or a case was opened from it, continue with the first missing step.
2. If place and fault are known, look for an open case that matches (BR6.1, BR6.2).

**15A. There is a match**

3. Finish open work on that case first (workflow 9). If it is being worked on at this moment, answer `later`; the timer completes this.
4. Link the report to the case. **From here on it has joined.**
5. Raise the urgency if the report is more urgent (BR6.3).
6. Save the event "joined" and prepare the note to the committee head (BR6.4). Finish.

**15B. There is none**

3. Create the case with the next free number, link the report, and save the event "reported". The first number comes from a setting (BR11.16).
4. Find the payer (workflow 18) without holding back other changes. The case is marked in memory as being worked on, so the timer leaves it alone.
5. Find the cases to be named (BR6.5).
6. Save the proposal, make it the current one, save the event "proposed", and prepare the proposal message. It shows what BR8.1 lists and, where they apply, these lines:

| Line | Rule |
|---|---|
| "Source: AI suggestion, not a rule. Please check the clause." | BR7.10 |
| "A rule for this fault is waiting for review and was not used." or "... is only a draft and was not used." | BR7.11 |
| "All ten apartments take part. If the clause says otherwise, change the shares after entering the price." | BR7.12 |
| "Related: case 9, same place, another fault." | BR6.5 |
| "Closed recently: case 7, same place and fault, closed on 20 December." | BR6.5 |
| "Possible duplicate: case 11, the same fault in apartment 7." | BR6.5 |

**15C. A corrected case matches another one** (BR6.6)

1. Finish open work on the other case, as in 15A.
2. Save this case with its new place and fault, the state `joined`, the number of the other case and the closing time. **From here on it has joined.**
3. Move every report and emergency of this case to the other one. Reports and emergencies it took over earlier move too, because they are linked to it.
4. Raise the urgency of the other case if needed.
5. Mark the proposal of this case as replaced, cancel a shown split, and end its awaited values and its draft.
6. Save the event "joined" on both cases, and prepare one message: "Case 14 joined case 12."

If the other case is already decided, the reporters who moved get no decision message (BR6.3). A button of the joined case is answered with the case that has the reports now; if that one joined another case later, the answer follows the chain (BR6.7).

### Workflow 16: Correct (CaseManager)

**Choosing**

1. **Correct:** check BR8.5, BR8.6 and BR8.15. End an earlier draft of this case together with its awaited value (BR8.21), then save a new draft for this proposal. Offer "Place and fault", "Who pays" and Cancel.
2. **Place and fault:** show the places. For "inside an apartment", show the ten apartments. Then show the faults. "Keep" leaves the present value, and is shown only if that value is known.
3. **Who pays:** show shared, private owner and covered. For "private owner", show the ten apartments. Choosing here drops a place or fault chosen in this draft, and the other way round.
4. Each press is checked as in step 1, saved in the draft, and starts its 30 minutes again. A press on an older list changes that choice, ends a question for the reason, and shows the steps after it again.
5. When all choices are made, compare them with the case. If nothing differs, say so and remove the draft (BR8.14).
6. If a reason is needed (BR8.16), save the awaited reason and ask for it. The question repeats the change, for example "Place: roof, now lobby", and says when a hand-chosen payer will be dropped (BR8.17). Continue when the text arrives.
7. If none is needed, mark the draft as decided. **From here on the correction counts.** Answer `more_work`.

**The reason arrives**

8. Check that the case still allows a correction (BR8.15), that its draft is a correction of the current proposal with all choices made, and that the text has 1 to 500 characters. If the case or the draft no longer allows it, end the draft with its awaited value and say so. If the text is empty or too long, explain it and keep waiting.
9. Save the reason and mark the draft as decided in one save. **From here on the correction counts.** Remove the awaited reason and answer `more_work`.

**Applying it (E2 or the timer)**

What to do is always read from the draft, never from what differs on the case: a draft with a payer is a chosen payer, any other correction is a changed place or fault. The draft holds the final place, apartment and fault, also the kept ones. The new proposal has the number after the one the draft is based on. Changes to this case are refused meanwhile (BR8.22).

10. If the case is already joined, continue with 15C, step 3. If the new proposal is already saved, continue with step 14. Otherwise, for a changed place or fault, look for another open case that matches the values in the draft. If there is none, or for a chosen payer, find the payer: workflow 18 with the values in the draft, or BR8.18.
11. Save the event "corrected" with the old and the new values and the reason, if it is missing.
12. For a changed place or fault, look for a match once more, because step 10 can take some seconds. This second search decides: if there is a match, drop the payer that was found and continue with 15C. If a match from step 10 is gone, go back to step 10.
13. Mark the old proposal as replaced. Then save the case once: place, apartment, fault, waiting for a decision, and the number of the new proposal as the current one. Then save the new proposal. Buttons of the old proposal stop working with the first of these saves.
14. Cancel a shown split, and end an awaited price. Save the event "proposed", and prepare the message as in 15B step 6. Remove the draft last.

After a stop anywhere in steps 10 to 14, the same steps run again from step 10. A step whose result is already saved changes nothing.

**Cancel** ends the draft and the awaited reason, and says that nothing changed. The buttons of the proposal still work.

A payer can also be chosen while the place or the fault is unknown. The proposal can then be approved.

### Workflow 17: Changing shares (ConversationRouter, CostSplitter, CaseManager)

1. **Change shares:** check BR8.5, BR8.6 and that this split is shown. End an earlier draft of this case. Save a draft for this split and the awaited shares, which ends another awaited value (BR8.21). Ask for the shares, with an example line and Cancel.
2. **A text arrives:** check that the draft is a change of shares and that its split is still shown. If not, end the draft with its awaited value and say so. This check is repeated in step 4. Then read the lines (BR9.8) and check the sum (BR9.9). If something is wrong, explain it and keep waiting.
3. Save the ten new shares in the draft, replace the awaited shares by an awaited reason, and ask for the reason.
4. **The reason arrives:** check it as in workflow 16, step 8. Save it and mark the draft as decided. **From here on the change counts.**
5. Mark the old split as replaced. Save a new split under the next number, with the same price and exemptions, the new shares, the reason, and the key of the reason message.
6. Save the event "priced" with the reason, show all shares again (BR9.10, BR9.11), and remove the draft.
7. **Cancel** under the question ends the draft. The split that was shown is still valid and can be confirmed. The older **Cancel** under the shares cancels that split, as in U1, and ends the draft with its awaited value first.

Example: the roof leak at ₪4,400 with `3: 500.00` and `4: 400.00`. Apartments 3 and 4 had ₪450.00 each, so the sum still matches. With `3: 500.00` alone, the bot answers "The shares add up to ₪4,450.00. That is ₪50.00 more than the price."

"Change price" on hand-changed shares calculates all shares afresh; its question says so (BR9.12).

### Workflow 18: Finding the payer (CaseManager, BuildingRecords, AiAssistant)

1. If the place or the fault is unknown, or the report could not be read, the payer is unclear (BR7.2).
2. Look up the rule as in U1. If one fits, use it. If rules disagree, the payer is unclear.
3. If no rule can be used, see whether an unused rule must be mentioned (BR7.11).
4. A leak inside an apartment ends here as unclear, because its source is unknown (BR7.6).
5. Ask the larger model with the place, the fault and the valid clauses (BR7.7), for at most 12 seconds (BR7.9).
6. Check the answer (BR7.8). If it passes, the proposal has the suggested payer, the reason of the model shortened to 300 characters and without links, the clause number and the checked quote as it stands in the clause.
7. If it does not pass, or no answer came, the payer is unclear, and the message says which of the three reasons applies (BR7.9).
8. Look at the case again before saving. If it is no longer open for this proposal, save nothing.

"The day of the report" (BR1.3, BR6.5, BR7.7) is the day of the report or emergency that opened the case.

The reason written by the model is shown only to the committee head. A resident reads the payer and the clause.

### Added to workflow 9: finishing open work

Three lines of U1's table change:

| Line in U1 | In U2 |
|---|---|
| "Approved proposal, case still `waitingForDecision`" | Only IF the proposal is the case's current one and the case has no decided draft. Otherwise the correction is completed instead |
| "Case without a linked report, a proposal, an event or its proposal message" | A missing report counts only for a case that a report opened. A case opened from an emergency follows workflow 14, and a joined case follows 15C |
| "Event or message that belongs to a finished step but is missing" | A decision message is prepared only for the residents in BR10.5, so not for those who joined later |

New lines:

| Found | Completed by |
|---|---|
| Report linked to a case, without its event "reported" or "joined" | Workflow 15A from step 5, or 15B from step 3 |
| Case without a proposal, not being worked on | Workflow 15B from step 4. IF it was opened more than 10 minutes ago THEN without asking the model: unclear |
| Case opened from an emergency, with a step missing | Workflow 14 from step 5 |
| Draft marked as decided, not being worked on | Workflow 16 from step 10, or workflow 17 from step 5. IF it was decided more than 10 minutes ago THEN without asking the model |
| Draft not decided, ended more than 2 minutes ago, or whose case no longer allows it | Removing it with its awaited value, without a message |
| Awaited reason or shares without a draft | Removing it |
| Case `joined` that still has a report, an emergency, a current proposal, a shown split, a draft or an awaited value, or lacks its message | Workflow 15C from step 3 |
| Message key open for more than 1 minute: `signInEmail` | IF the code record exists THEN the fixed reply, otherwise finished as `notSaved` |
| ... `signInCode` | Finished as `notSaved`, because a saved message does not hold the account. A link that was saved stays valid. IF the resident sends the code again THEN they read "you are signed in" |
| ... `reason`, `shares`, `openEmergency`, `alreadySignedIn` | Finished once the lines in this table have been done; as `notSaved` if nothing of it was saved |

"Report without a case" in U1's table now leads to workflow 15. A case in the state `joined` is final, like closed and rejected.

### Added to workflow 10: what makes a message unique

| Kind | Key made from the kind and |
|---|---|
| `codeSent`, `tooManyCodes`, `wrongCode`, `signedIn`, `inputRefused` | the message key of the text |
| `correctStep`, `nothingChanged`, `askShares`, `draftCancelled` | the message key of the press |
| `askReason` | the message key of the press or text before it |
| `reportJoined` | the report |
| `caseJoined` | the case that joined |

The other kinds keep their keys. A proposal message is unique for the case and its proposal, so every new proposal gets its own.

## States

### Case

U1's steps stay. U2 adds:

| From | Action | Condition | To |
|---|---|---|---|
| waitingForDecision | Correct | No other open case matches | waitingForDecision, with a new proposal |
| waitingForPrice | Correct | No split is confirming; no other open case matches | waitingForDecision, with a new proposal |
| waitingForDecision, waitingForPrice | Correct | Another open case matches | joined |

```mermaid
stateDiagram-v2
  [*] --> waitingForDecision
  waitingForDecision --> waitingForDecision: correct
  waitingForDecision --> waitingForPrice: approve, shared
  waitingForDecision --> decided: approve, covered or private
  waitingForDecision --> rejected: reject
  waitingForDecision --> joined: correct, matches another case
  waitingForPrice --> waitingForDecision: correct
  waitingForPrice --> decided: confirm
  waitingForPrice --> rejected: reject
  waitingForPrice --> joined: correct, matches another case
  decided --> closed: close
  closed --> [*]
  rejected --> [*]
  joined --> [*]
```

In words: as in U1, a case waits for a decision, perhaps for a price, and is then decided and closed, or rejected. Until the price is confirmed, Correct brings it back to waiting for a decision with a new proposal, or ends it by joining it to another open case.

### Other states

| Record | Steps |
|---|---|
| Sign-in code | valid → used, cancelled (a newer code) or blocked (third wrong attempt). A code older than 10 minutes keeps the status valid and is refused by its time |
| Draft | being chosen → waiting for shares or a reason → decided → removed. Cancel, Reject, another action or 30 minutes remove it before it is decided |
| Proposal | current → approved, rejected or replaced; approved → replaced |
| Split | as in U1; changed shares and Correct use replaced and cancelled |

## When something goes wrong

| Situation | What people see | What happens |
|---|---|---|
| Gmail fails, or Google's sign-in has ended | "If this address is registered, a code was sent", but no email | The log names the kind of failure. The resident tries again; at most 3 an hour |
| The larger model is slow, busy or over its free limit | A proposal "unclear: the model was not available" | Correct and Reject still work |
| The model invents a quote | "Unclear: the suggestion could not be checked" | The suggestion is not shown |
| The service stops while a correction is applied | Nothing at first, then the new proposal | The timer completes it. If the model still gives no answer after 10 minutes, the payer is unclear |
| A button is pressed while a correction is applied | "This case is being changed. Please try again in a moment" | Nothing changes |
| Two cases are corrected to match each other | The first joins the second; the second correction finds no open match | One change at a time |
| Tables are down during an emergency | Safety message, alert, then "not saved yet" | "Open a case" works later |
| A resident signs in with a second phone | Both phones can report | Messages go to the phone linked last |

## Test scenarios

U2 repeats every scenario of U1. A test that starts with a linked account may use a prepared link.

| Scenario | Expected | Criterion |
|---|---|---|
| Lift repair chosen with Correct on a real report, 3700 | Apartments 1 and 2 pay 0; the sum is exact | AC2 |
| Two residents report the roof leak | One case, a note to the committee head, one split, two decision messages, each with its own share | AC7 |
| A third report after the confirmation | Joins; no charge, no message to its sender | FR6.5 |
| Burst pipes in apartments 2 and 7 | Two cases; the second proposal warns about the first | AC8 |
| Pests in the lobby; the model finds no clause, invents a quote, changes one word, or is down | Unclear each time, with Correct and Reject | AC9 |
| Broken parking gate, with a valid AI suggestion | "AI suggestion", the note about the rule that waits for review, and all ten apartments take part | AC10, FR7.2 |
| Burst garden pipe | The draft rule is not used and is mentioned as only a draft | AC10 |
| What was sent to the model in the two scenarios above | No report text, no rule, no hint of one | BR7.7 |
| A new account writes, sends an unknown address, then a known one | Only fixed texts; the two replies are the same; one email | AC11, FR3.3 |
| Three wrong codes, then the right one; a code after 10 minutes and 1 second; exactly 10 minutes; a used code; the code of another account; an older code | All refused except the one at exactly 10 minutes | AC12 |
| A fourth address within an hour | Refused, and accepted again after the hour | FR3.5 |
| "I smell gas" while a reason or shares are awaited | Alert and saved emergency; the value is still awaited | AC13, FR8.11 |
| "Open a case", pressed twice; also when the emergency was not saved | One case; after Correct with place and fault, a proposal | FR5.6 |
| An emergency from someone not signed in, opened, decided | No report and no decision message | FR5.6 |
| Correct with each list, with and without a reason, and Keep for everything | New proposal; old buttons refused; "nothing changed" | FR8.3 |
| Correct makes case 14 match case 12 | 14 is joined, its report moves, its buttons name case 12 | FR6.6 |
| Correct after the price was entered; after Confirm | Back to a decision; refused | FR8.12 |
| Correct an approved covered case that a stop interrupts at every save | The old payer never comes back, and no old decision is sent | NFR9 |
| Correct pressed again while a reason or shares are awaited, then a text; Cancel under the shares while a reason is awaited, then a text | The text changes nothing on the case; the cancelled split stays cancelled | FR8.10 |
| "Covered" chosen by hand for the roof leak | "Source: your choice"; the ended warranty is not cited | FR1.3 |
| Payer chosen by hand, confirmed | The resident reads "The committee decided", not the reason | FR10.1 |
| Shares `3: 500.00`; then a second line that makes the sum match; `1: 0`; the same apartment twice; a share for an exempt apartment | Difference shown; accepted; accepted if the sum matches; explained; flagged | FR9.5 |
| Repeat every text and button, and stop after every saved step of workflows 12 to 18 | The same end result as without a stop | NFR8, NFR9 |
| Another account presses every new button | Refused; nothing changes | NFR2 |
| Search the stores, logs, backups and saved flow runs after a sign-in | No code and no email address | NFR5 |
| Five attempts with the real larger model, by 5 January | The quote check decides; results are written down | NFR16 |
| Back up both stores of U2 and restore them into an empty copy | Same records and the same total of charges | NFR11 |

## Replacing U1

1. U2 is built and tested with the second bot and its own data.
2. Before the change: a backup of U1, all U1 tests again, and a tag.
3. U2 starts with new, empty tables [Q4], loads the building and the residents' addresses, and gets a first case number above all numbers of U1 (BR11.16). First the service is updated, then the flows.
4. **Going back** means the tagged version of U1 with the backup of U1 in an empty copy. A backup made by one piece is not restored into the other.

## Design choices

| Choice | Why | Not chosen |
|---|---|---|
| One private Draft record for a change that has begun | The lists, the typed value and the reason arrive as separate messages. One save makes the change count, and a crash cannot apply half of it | Keeping it in memory: simpler, but lost at every restart. New columns on the case: they would change tables that are already in use |
| Correct makes a new proposal | Old buttons stop working by themselves, and the history shows both | Changing the old proposal: an old Approve button could approve something else |
| The AI model runs after the correction is saved | A slow model cannot look like an outage | Asking the model first: the reason could be lost |
| Only changed shares are typed | Ten amounts on a phone are easy to get wrong | Typing all ten |
| Shares that do not add up are refused | Anton decides who gets the difference | Spreading the difference automatically |

## Limits of U2

- FairShare does not know who has a parking space. Anton changes the shares by hand.
- A decision cannot be changed after the price was confirmed, or after a covered or private case was approved.
- A joined report cannot be separated again.
- Whether Telegram returns the alert text with a press is proven only with the real bot. If it does not, "Open a case" works only for emergencies that were saved.
- While Google's project is in "Testing", its sign-in ends after 7 days and must be renewed.

## Derived view: data

From `entities.md`, which decides. Only what U2 adds or changes; the rest is in U1.

```mermaid
erDiagram
  Resident ||--o{ TelegramLink : "writes from"
  Resident |o--o{ SignInCode : receives
  Case ||--o| Draft : "is being changed by"
  Case ||--o{ Report : "is about"
  Case |o--o{ Emergency : "opened from or took over"
  Case |o--o{ Case : "took over"
  Case ||--o{ Proposal : "decided by"
  Case ||--o{ Split : "priced by"
  Case |o--o| AwaitedInput : "waits for a value"
```

In words: a resident can write from several accounts and receives codes. A case can have one unfinished change, any number of reports, emergencies, proposals and splits, and can take over other cases.

## Derived view: rules

From `rules.md`, which decides.

| Topic | Rules |
|---|---|
| Sign-in | BR3.4 to BR3.10 |
| Emergencies | BR5.6 to BR5.9 |
| Similar reports | BR6.1 to BR6.7 |
| Who pays, AI suggestion | BR7.6 to BR7.12 |
| Correct, reasons and the order of texts | BR8.13 to BR8.24 |
| Changed shares | BR9.8 to BR9.12 |
| Messages to residents | BR10.5 to BR10.7 |
| Codes, email, repeats and a new start | BR11.13 to BR11.16 |
