# Business rules: U4, notices and reminder

This file lists the rules that U4 adds. The rules of the first release (`261227-fault-to-split`, U1 and U2) and of U3 stay valid, except where `replaces` names one. Groups 17 to 20 are new: notices, the closing message, the reminder and backups. Sources are requirement numbers in `requirements.md`; `[Q1]` to `[Q3]` and `[Summary]` are Anton's answers in `functional-design-questions.md`. The scope is that of U4 in `unit-of-work.md` and `unit-of-work-story-map.md`, and the parts are those of `components.md`.

```yaml
rules:
  # 17. Notices
  - id: BR17.1
    statement: "Only the committee head can use a notice"
    category: authorization
    applies_to: [Notice]
    trigger: "Any press or text about a notice"
    logic: "Check the Telegram account each time (BR8.5). The account must be the one of the committee head"
    on_violation: "Refused without a message; the press is logged"
    source: [NFR26]
  - id: BR17.2
    statement: "Every open case offers 'Draft a notice'"
    category: policy
    applies_to: [Case, OutgoingMessage]
    trigger: "A message about a case is prepared"
    logic: "The button is on the proposal, on 'waits for a price', on 'is decided', and in the reminder (BR19.5). It works while the case waits for a decision or a price, or is decided. It names only the case, so an older button works too"
    on_violation: "Closed, rejected or joined: the committee head reads how the case is now, and nothing changes"
    source: [FR13.1]
  - id: BR17.3
    statement: "A case has at most one unsent notice"
    category: constraint
    applies_to: [Notice]
    trigger: "'Draft a notice' is pressed"
    logic: "IF a version is unsent or has no draft THEN show it again with its buttons. IF it is an AI draft, or a draft that could not be made, whose case has changed (BR17.10) THEN end it and begin a new one. IF one is being drafted THEN say so. Otherwise begin version 1 of a new notice. A notice that is being sent or finished does not count, so a case can have another one"
    on_violation: "None"
    source: [FR13.1]
  - id: BR17.4
    statement: "The AI gets only values from the lists"
    category: constraint
    applies_to: [Notice]
    trigger: "A draft is asked for"
    logic: "Give the model the plain name of the place, the plain name of the fault, and 'being handled' or 'decided'. Never give it a report, a clause, the payer, a price, a name, an apartment number or a case number. The plain names have none of the words that BR17.6 refuses: 'lift repair outside contract' is given as 'lift repair', and 'inside an apartment' as 'one of the apartments'. IF the place or the fault is unknown THEN do not ask the model (BR17.7)"
    on_violation: "Not possible: the request has no field for anything else"
    source: [FR13.2, NFR20, NFR25]
  - id: BR17.5
    statement: "The program writes who pays"
    category: policy
    applies_to: [Notice]
    trigger: "An AI draft is ready"
    logic: "IF the case was decided when the draft was begun THEN add one fixed line with the payer and the clause, in the words of BR13.8 but without a share and without an apartment. A decision without a clause reads 'Decided by the committee'. Otherwise add nothing"
    on_violation: "None"
    source: [FR13.2]
  - id: BR17.6
    statement: "The words of an AI draft are checked"
    category: validation
    applies_to: [Notice]
    trigger: "The model answers"
    logic: "Refuse the draft IF it is empty or longer than 1,000 characters, or has a digit, a currency word or sign, a link, an @ sign, the word apartment followed or preceded by a number word, or a resident's name as a whole word with the same capitals; or, as a whole word, one of: pay, pays, paid, payer, payment, cost, costs, price, share, shares, shared, charge, charges, charged, owner, owners, covered, contract, warranty, clause, bylaws, paying, bill, bills, billed, billing, fee, fees, money, fund, funds, funded, budget, expense, expenses, insurance, insured, insurer, tenant, tenants, landlord, landlords, reimburse, reimbursed, reimbursement, hundred, hundreds, thousand, thousands. The list is the same before and after the decision"
    on_violation: "The draft is dropped and never shown; status noDraft"
    source: [FR13.2, FR13.7, NFR20]
  - id: BR17.7
    statement: "Without a draft the committee head can still write"
    category: policy
    applies_to: [Notice]
    trigger: "The place or fault is unknown, the model is unavailable, the draft was refused, or drafting was tried 3 times"
    logic: "Save the status noDraft and say that there is no draft, with the buttons Write my own and Discard. IF the credit, the limit or the key is the cause THEN BR13.20 applies too. The model has 15 seconds for the first try and 30 for both"
    on_violation: "None"
    source: [FR13.4, FR13.7, NFR29, NFR30]
  - id: BR17.8
    statement: "The preview shows exactly what residents would get"
    category: policy
    applies_to: [Notice, OutgoingMessage]
    trigger: "A version is unsent and has a text"
    logic: "Show 'Draft, not sent', the number of residents who would get it now, for an AI draft 'Written by the AI. Please check it.', every warning, and then the saved text. Buttons: Send, Write my own, Discard. The buttons name the notice and its version"
    on_violation: "None"
    source: [FR13.3, FR13.5]
  - id: BR17.9
    statement: "An own text replaces the whole notice"
    category: policy
    applies_to: [Notice, AwaitedInput]
    trigger: "'Write my own' is pressed"
    logic: "The next text of the committee head within 30 minutes is the notice. It ends another awaited value (BR8.21), and another awaited value ends this one; the unsent version stays. The waiting goes on when the notice is sent or its case ends, so that a late text is not taken for a report; Discard ends it. The text gets the first lines of a notice and no other words. It becomes a new version, and the older one is replaced"
    on_violation: "IF the case has no unsent notice any more THEN the text changes nothing, the waiting ends, and the committee head reads that it was not used as a notice, and that a fault must be sent again or that the emergency was saved"
    source: [FR13.4, FR8.10]
  - id: BR17.10
    statement: "An AI draft is sent only while its case is unchanged"
    category: validation
    applies_to: [Notice]
    trigger: "Send is pressed for an AI draft"
    logic: "IF the case has another proposal than when the draft was begun, or was decided since THEN refuse with 'The case has changed, draft again', offer 'Draft a notice', and end the draft. A price or changed shares alone do not count. An own text is not checked"
    on_violation: "Nothing is sent"
    source: [FR13.2, FR13.5]
  - id: BR17.11
    statement: "Send counts once"
    category: constraint
    applies_to: [Notice]
    trigger: "Send is pressed"
    logic: "Check that the version is the newest and unsent, that the case is open (BR17.2), BR17.10, and that at least one resident is signed in. Then save the status sending, the time, the recipients and the key of the press in one step. From here on it counts and cannot be stopped. A press that was interrupted before this step never counts later. A repeat of the press that counted gets the same result again, not a refusal. The committee head reads once that the notice goes out, and to how many"
    on_violation: "An old button, a second press or a case that is not open: 'This notice can no longer be changed or sent.' No signed-in resident: the notice stays unsent, and the committee head reads why"
    source: [FR13.5, FR13.6, FR13.9]
  - id: BR17.12
    statement: "Every signed-in resident gets one copy"
    category: constraint
    applies_to: [Notice, OutgoingMessage]
    trigger: "A notice has the status sending"
    logic: "The recipients are all residents with a linked account when Send counts, also the committee head if linked. A resident with two accounts gets it on the one that also gets decisions. Prepare one message for each, under a key of notice, version and resident. Who signs in later gets nothing"
    on_violation: "A recipient without an account when the message is prepared counts as failed"
    source: [FR13.6, NFR28]
  - id: BR17.13
    statement: "The committee head gets one summary"
    category: policy
    applies_to: [Notice]
    trigger: "A delivery result arrives, or the timer runs"
    logic: "IF every copy is delivered or has failed THEN say how many of each, and finish. IF 30 minutes have passed since Send THEN also say how many are still being tried, and finish; those are still tried. A failed copy of a notice causes no warning of its own"
    on_violation: "None"
    source: [FR13.6]
  - id: BR17.14
    statement: "A notice has at most 3,000 characters"
    category: validation
    applies_to: [Notice]
    trigger: "An own text arrives"
    logic: "Count as Telegram counts, without the fixed first lines. A longer text is refused with its length and the limit, and the waiting goes on until its end"
    on_violation: "Nothing is cut and nothing is saved"
    source: [FR13.8]
  - id: BR17.15
    statement: "An own text can bring warnings"
    category: policy
    applies_to: [Notice]
    trigger: "An own text arrives"
    logic: "IF it has the word apartment with a number, in digits or as a word THEN warn that everyone will read about this apartment. IF it has an emergency word THEN warn that it does. Send still works"
    on_violation: "None"
    source: [FR13.7, FR13.10]
  - id: BR17.16
    statement: "An own text with an emergency word is kept"
    category: policy
    applies_to: [Notice, Emergency]
    trigger: "The flows save an emergency message (BR5.6) of the committee head while a notice text is awaited"
    logic: "Save the emergency first and then the new version of the notice; the safety message and the alert were sent already. If the service stops in between, the repeat from the flow adds the notice. The notice keeps the full text as typed, for example with a phone number, under the key of the message and with the warning emergencyWord. Only the emergency record hides addresses and long numbers, as before. A text that BR17.14 refuses is saved only as an emergency"
    on_violation: "IF the message never reaches the service, or the service stops between the two saves and no repeat comes, THEN there is no preview, and the text must be typed again"
    source: [FR13.10]
  - id: BR17.17
    statement: "Discard and the end of the case stop an unsent notice"
    category: policy
    applies_to: [Notice]
    trigger: "Discard is pressed, or the case is closed, rejected or joined"
    logic: "Discard: save the status discarded with the key of the press, end the waiting for a text, and confirm it once. End of the case: save the status ended, also for an own text. Nothing is sent, and the case stays as it is. A notice that is being sent goes on"
    on_violation: "None"
    source: [FR13.9]
  - id: BR17.18
    statement: "Answers go out before notices"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "The next message to send is chosen"
    logic: "First all other messages, the oldest first (BR11.5); then notices. A notice that waits for its next try holds back no other message to the same chat"
    on_violation: "None"
    source: [NFR30]
  - id: BR17.19
    statement: "Notices leave a trace without their text"
    category: policy
    applies_to: [CaseEvent]
    trigger: "A notice counts as sent, or is discarded"
    logic: "Add one line to the history with the committee head as the actor and, when sent, the number of recipients. Logs name the notice and the case only"
    on_violation: "None"
    source: [NFR31]

  # 18. Closing message
  - id: BR18.1
    statement: "Closing informs everyone who reported"
    category: policy
    applies_to: [Case, ClosingNotice]
    trigger: "Close is pressed and allowed (BR8.7)"
    logic: "Save the ClosingNotice, or keep the one that is there. Then save the state closed. From then on every resident with a report on this case gets the closing message, also late joiners and reports of cases that joined it"
    on_violation: "None"
    source: [FR14.1, FR14.4, FR8.8]
  - id: BR18.2
    statement: "One closing message for each case and resident"
    category: constraint
    applies_to: [OutgoingMessage]
    trigger: "A case is closed and its ClosingNotice is not finished"
    logic: "Prepare one message for each resident under a key of case and resident, also with several reports. It follows a decision message that is still due. A resident without a linked account is logged and left out. Then add one history line with the number of messages, and save finishedAt"
    on_violation: "None"
    source: [FR14.3, NFR28, NFR31]
  - id: BR18.3
    statement: "The closing message is a fixed text"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "A closing message is prepared"
    logic: "Say that the case is closed, its place and fault, the decision and its clause, and the own recorded share or that no share is charged. A decision without a clause reads 'Decided by the committee'. The words are those of BR13.8. It names no other apartment, person, report text or typed reason, and does not say that a repair is done"
    on_violation: "None"
    source: [FR14.1, FR14.2]
  - id: BR18.4
    statement: "Other endings stay silent"
    category: policy
    applies_to: [Case]
    trigger: "A case is rejected or joined, or was closed before U4"
    logic: "No ClosingNotice, so no message"
    on_violation: "None"
    source: [FR14.4]
  - id: BR18.5
    statement: "Closing changes no money"
    category: constraint
    applies_to: [Charge]
    trigger: "A case is closed"
    logic: "Read the shares only from the recorded charges. No charge is added or changed, also for a late joiner"
    on_violation: "None"
    source: [FR14.5]
  - id: BR18.6
    statement: "The committee head knows what Close does"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "A case is decided"
    logic: "The message 'is decided' says that Close informs everyone who reported the case. A closing message that cannot be delivered causes a warning, as a decision does"
    on_violation: "None"
    source: [FR14.1]
  - id: BR18.7
    replaces: BR13.15
    statement: "Residents get only allowed texts without approval"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "Any message to a resident"
    logic: "Allowed: the texts of BR13.15 and the closing message, which goes out with the press of Close. A notice needs Send"
    on_violation: "The message is not sent; a failure is logged"
    source: [FR10.2]

  # 19. Daily reminder
  - id: BR19.1
    statement: "The reminder is due once a day from 09:00"
    category: policy
    applies_to: [ReminderDay]
    trigger: "The timer runs"
    logic: "IF it is 09:00 or later in Israel, also in summer time, and this day has no ReminderDay THEN the reminder is due. A day that has passed is not made up for"
    on_violation: "None"
    source: [FR15.1, FR15.4]
  - id: BR19.2
    statement: "A case waits when its state is unchanged for more than 24 hours"
    category: calculation
    applies_to: [Case]
    trigger: "The reminder is due"
    logic: "Take the time of BR16.4 and count real hours. Full days waiting are full periods of 24 hours"
    on_violation: "A case that cannot be read is left out and logged; the others are still listed"
    source: [FR15.1, FR15.3]
  - id: BR19.3
    statement: "There are two groups"
    category: policy
    applies_to: [Case]
    trigger: "The reminder is due"
    logic: "First the cases that wait for a decision or a price, then the decided cases that are not closed. Each line has the case number, place, fault, state and full days. The longest waiting comes first, and more than 10 in a group end with 'and N more'. An empty group is left out"
    on_violation: "None"
    source: [FR15.2, FR15.3]
  - id: BR19.4
    statement: "The message is saved before the day is done"
    category: constraint
    applies_to: [ReminderDay, OutgoingMessage]
    trigger: "The reminder is due"
    logic: "Prepare the message under the key of the day, then save the ReminderDay. IF no case waits THEN save only the ReminderDay, so a case that becomes due later that day waits until the next. IF the chat of the committee head is not known THEN save nothing, and try again"
    on_violation: "None"
    source: [FR15.4, NFR28]
  - id: BR19.5
    statement: "The reminder offers notices"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "The reminder is prepared"
    logic: "One button 'Notice: case N' for each of the 10 listed cases that wait the longest, over both groups"
    on_violation: "None"
    source: [FR13.1]
  - id: BR19.6
    statement: "The reminder changes nothing"
    category: constraint
    applies_to: [Case]
    trigger: "The reminder is prepared"
    logic: "It only reads cases, and goes only to the committee head"
    on_violation: "None"
    source: [FR15.5]

  # 20. Backups
  - id: BR20.1
    replaces: BR16.3
    statement: "Tables that are newer than a backup start empty"
    category: validation
    applies_to: [IncomingText, Question, Notice, ClosingNotice, ReminderDay]
    trigger: "A backup is restored"
    logic: "These five tables may be missing and count as 0 records. Any other missing table, or a wrong number of records, is refused"
    on_violation: "Nothing is restored"
    source: [NFR28]
  - id: BR20.2
    statement: "The version of part 1 stays available"
    category: policy
    applies_to: [SetupTool]
    trigger: "The test copy gets part 2 for the first time"
    logic: "First keep the image of part 1 under its own name and make a backup. Part 2 is tried only in the test copy; the demo keeps the version of 30 December"
    on_violation: "Part 2 is not installed"
    source: [NFR33]
```

## Summary

| Rule | Statement | Source |
|---|---|---|
| BR17.1 | Only the committee head can use a notice | NFR26 |
| BR17.2 | Every open case offers "Draft a notice" | FR13.1, [Q2] |
| BR17.3 | A case has at most one unsent notice | FR13.1, [Q3] |
| BR17.4 | The AI gets only values from the lists | FR13.2, NFR20, NFR25 |
| BR17.5 | The program writes who pays | FR13.2, [Summary] |
| BR17.6 | The words of an AI draft are checked | FR13.2, FR13.7, NFR20 |
| BR17.7 | Without a draft the committee head can still write | FR13.4, FR13.7, NFR29, NFR30 |
| BR17.8 | The preview shows exactly what residents would get | FR13.3, FR13.5 |
| BR17.9 | An own text replaces the whole notice | FR13.4, FR8.10 |
| BR17.10 | An AI draft is sent only while its case is unchanged | FR13.2, FR13.5, [Q1] |
| BR17.11 | Send counts once | FR13.5, FR13.6, FR13.9 |
| BR17.12 | Every signed-in resident gets one copy | FR13.6, NFR28 |
| BR17.13 | The committee head gets one summary | FR13.6 |
| BR17.14 | A notice has at most 3,000 characters | FR13.8 |
| BR17.15 | An own text can bring warnings | FR13.7, FR13.10 |
| BR17.16 | An own text with an emergency word is kept | FR13.10 |
| BR17.17 | Discard and the end of the case stop an unsent notice | FR13.9 |
| BR17.18 | Answers go out before notices | NFR30 |
| BR17.19 | Notices leave a trace without their text | NFR31 |
| BR18.1 | Closing informs everyone who reported | FR14.1, FR14.4, FR8.8 |
| BR18.2 | One closing message for each case and resident | FR14.3, NFR28, NFR31 |
| BR18.3 | The closing message is a fixed text | FR14.1, FR14.2 |
| BR18.4 | Other endings stay silent | FR14.4 |
| BR18.5 | Closing changes no money | FR14.5 |
| BR18.6 | The committee head knows what Close does | FR14.1, [Summary] |
| BR18.7 | Residents get only allowed texts without approval | FR10.2 |
| BR19.1 | The reminder is due once a day from 09:00 | FR15.1, FR15.4 |
| BR19.2 | A case waits when its state is unchanged for more than 24 hours | FR15.1, FR15.3 |
| BR19.3 | There are two groups | FR15.2, FR15.3 |
| BR19.4 | The message is saved before the day is done | FR15.4, NFR28 |
| BR19.5 | The reminder offers notices | FR13.1, [Q2] |
| BR19.6 | The reminder changes nothing | FR15.5 |
| BR20.1 | Tables that are newer than a backup start empty | NFR28 |
| BR20.2 | The version of part 1 stays available | NFR33 |
