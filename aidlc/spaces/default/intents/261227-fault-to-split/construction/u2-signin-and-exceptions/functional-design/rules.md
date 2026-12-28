# Business rules: U2, sign-in, corrections and exceptions

The rules that U2 adds. The rules of U1 in `../../u1-report-to-split/functional-design/rules.md` stay valid, except where `replaces` names one. Numbers continue those of U1; group 6 is new. Sources are requirement numbers in `requirements.md`; `[Q1]` to `[Q5]` are Anton's answers in `functional-design-questions.md`.

```yaml
rules:
  # 3. Sign-in
  - id: BR3.4
    replaces: BR3.1
    statement: "An account that is not signed in reaches only the sign-in"
    category: authorization
    applies_to: [TelegramLink, SignInCode, Report]
    trigger: "A text from an account without a link"
    logic: "IF the text is only an email address THEN BR3.5. IF it is exactly 6 digits THEN BR3.7. Otherwise reply 'please send your email address'. Spaces around the text are ignored. Save no report and show no building, case or resident information"
    on_violation: "Fixed text"
    source: [FR3.1, FR3.4]
  - id: BR3.5
    statement: "The reply does not show whether an address is known"
    category: authorization
    applies_to: [SignInCode, Resident]
    trigger: "An email address from an account that is not signed in"
    logic: "Compare the address without spaces around it and in lower case; keep everything else, also a '+' part. Save a code record in both cases, without a resident when the address is unknown. Always reply 'if this address is registered, a code was sent'. IF it is known THEN send the email only after the reply is saved, so neither the text nor the time of the reply differs"
    on_violation: "None"
    source: [FR3.1, FR3.3, FR10.3]
  - id: BR3.6
    statement: "At most 3 codes for one account in an hour"
    category: constraint
    applies_to: [SignInCode]
    trigger: "An email address from an account that is not signed in"
    logic: "Count the code records of the account from the last 60 minutes, also those for unknown addresses. IF there are 3 THEN make no code and reply 'too many tries; please send your email address again later'"
    on_violation: "Fixed text"
    source: [FR3.5]
  - id: BR3.7
    statement: "A code is valid for 10 minutes, 3 attempts, one use and one account"
    category: validation
    applies_to: [SignInCode]
    trigger: "Six digits from an account that is not signed in"
    logic: "Take the newest code of this account. It is right IF it is valid, has a resident, the digits match, and Telegram received the text at most 10 minutes after the code was issued, that moment included. A new code cancels the earlier one. IF it is wrong THEN count the attempt before replying; after the third the code is blocked. Every failure gets the same text: 'This code is wrong or no longer valid. Send your email address to get a new one.'"
    on_violation: "Fixed text; no link"
    source: [FR3.2]
  - id: BR3.8
    statement: "The right code links the account to one resident"
    category: policy
    applies_to: [TelegramLink, SignInCode]
    trigger: "A right code"
    logic: "Save the link first; from then on the sign-in counts. Then mark the code as used and reply 'you are signed in'. A resident can have several accounts; messages go to the one that was linked last"
    on_violation: "None"
    source: [FR3.1, FR10.3]
  - id: BR3.9
    statement: "An address or a code from a signed-in account is not a report"
    category: policy
    applies_to: [Report]
    trigger: "A signed-in account sends only an email address or exactly 6 digits"
    logic: "Reply 'you are signed in' and save nothing, unless the text is an awaited price, reason or shares (BR8.20)"
    on_violation: "None"
    source: [FR3.1, NFR5, NFR6]
  - id: BR3.10
    replaces: BR3.3
    statement: "Residents' addresses are loaded from a private file"
    category: validation
    applies_to: [Resident]
    trigger: "Loading"
    logic: "Read resident and address, and save only the fingerprint. IF a resident does not exist, two residents have the same address, two residents have the same apartment, or an address has a form that the sign-in would not accept, THEN loading stops and names the resident, not the address. Loading a corrected address replaces the fingerprint; accounts that are linked stay linked"
    on_violation: "Nothing is loaded"
    source: [FR3.1, NFR4]

  # 5. Emergencies
  - id: BR5.6
    statement: "Every emergency message is saved after the alert"
    category: policy
    applies_to: [Emergency]
    trigger: "An emergency message, after the safety message and the alert were sent"
    logic: "Save the text, the time and the sender's apartment under the message key, and propose no payer. Try once more on a failure. IF it still fails THEN tell the committee head 'not saved yet; the button Open a case still works'. A repeat saves nothing new"
    on_violation: "Second message to the committee head"
    source: [FR5.6, NFR10]
  - id: BR5.7
    statement: "An emergency becomes a case only when the committee head says so"
    category: policy
    applies_to: [Emergency, Case, Report]
    trigger: "The button 'Open a case' on the alert"
    logic: "Open one case for the emergency: unclear, urgent, with place and fault unknown, so that the committee head chooses them with Correct. IF the sender was signed in THEN also save a report of the resident of that apartment, who then gets the decision message. Otherwise the case has no reporter. A second press names the existing case"
    on_violation: "None"
    source: [FR5.6]
  - id: BR5.8
    statement: "'Open a case' also works when the emergency was not saved"
    category: policy
    applies_to: [Emergency]
    trigger: "The button is pressed and no emergency with this key is stored"
    logic: "Save it from the alert text that Telegram returns with the press, without the heading and marked as shortened IF the alert had a second part. The apartment comes only from the fixed first lines. IF no text came back THEN ask the committee head to report the fault in their own words"
    on_violation: "Fixed text"
    source: [FR5.6, NFR10]
  - id: BR5.9
    replaces: BR5.4
    statement: "The alert offers 'Open a case'"
    category: policy
    applies_to: [Emergency]
    trigger: "An emergency message"
    logic: "As BR5.4 of U1, but the alert says that no case is open yet and has the button. A text that is only an email address is never an emergency"
    on_violation: "None"
    source: [FR5.4, FR5.6]

  # 6. Similar reports
  - id: BR6.1
    statement: "The same place and fault as an open case joins that case"
    category: policy
    applies_to: [Report, Case]
    trigger: "A report has a known place and fault"
    logic: "Open means waiting for a decision, waiting for a price, or decided. IF an open case has the same place, the same apartment for a place inside an apartment, and the same fault THEN link the report to it and open no new case. IF several match THEN take the lowest number"
    on_violation: "None"
    source: [FR6.1]
  - id: BR6.2
    statement: "Unknown never matches"
    category: constraint
    applies_to: [Report, Case]
    trigger: "Comparing with other cases"
    logic: "IF the place or the fault of either side is unknown THEN they do not match, are not related and give no warning"
    on_violation: "None"
    source: [FR6.7]
  - id: BR6.3
    statement: "A joined report changes neither the decision nor the money"
    category: constraint
    applies_to: [Report, Case, Split, Charge]
    trigger: "A report joins"
    logic: "Keep the proposal, the price, the split and the charges. IF the report is more urgent THEN raise the urgency of the case. IF the report joined before the decision THEN its resident gets the decision message; IF it joined after the decision THEN not"
    on_violation: "None"
    source: [FR6.1, FR6.5, FR10.1]
  - id: BR6.4
    statement: "The committee head hears of a joined report, the resident does not"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "A report joins"
    logic: "Send the committee head a note without buttons: the case, its state, the reporter's apartment and the report text [Q3]. Send the resident nothing"
    on_violation: "None"
    source: [FR10.4]
  - id: BR6.5
    statement: "A new case names the cases it may belong to"
    category: policy
    applies_to: [Proposal, Case]
    trigger: "A proposal is made for a known place and fault"
    logic: "Name each: (a) related: an open case with the same place, inside an apartment also the same apartment, and another fault; (b) closed recently: a case with the same place and fault that was closed or rejected at most 14 calendar days before the report; (c) possible duplicate: an open case with the same fault inside another apartment. The committee head can reject a duplicate"
    on_violation: "None"
    source: [FR6.2, FR6.3, FR6.4, FR8.1]
  - id: BR6.6
    statement: "A corrected case that matches another open case joins it"
    category: policy
    applies_to: [Case, Report, Emergency]
    trigger: "Correct changed the place or the fault"
    logic: "Compare as in BR6.1 with all other open cases. IF one matches THEN mark this case as joined to it, which ends it, and move its reports and emergencies there, including those it took over earlier. Its proposal, shown split and awaited values end. The committee head gets one message with both numbers"
    on_violation: "None"
    source: [FR6.6]
  - id: BR6.7
    statement: "Old buttons of a joined case lead to the other case"
    category: policy
    applies_to: [Case]
    trigger: "A button of a joined case is pressed"
    logic: "Change nothing and answer 'joined to case N', where N is the case that has the reports now"
    on_violation: "None"
    source: [FR6.6, FR8.7]

  # 7. Who pays
  - id: BR7.6
    statement: "The AI model may suggest a payer only when no rule can be used"
    category: policy
    applies_to: [Proposal]
    trigger: "The rule lookup gives noRule for a known place and fault"
    logic: "Ask the larger model. Do not ask when rules disagree, when a value is unknown, or for a leak inside an apartment, because its source is unknown. A payer chosen by the committee head is never sent for a suggestion"
    on_violation: "Unclear"
    source: [FR2.3, FR7.2]
  - id: BR7.7
    statement: "The model sees only the place, the fault and the current clauses"
    category: constraint
    applies_to: [Clause, Rule]
    trigger: "Asking for a suggestion"
    logic: "Send the names of the place and the fault, and the clauses of the latest document versions that are valid on the day of the report. Never send the report text, a typed reason, an apartment number, a name, a price or a rule, and never say that an unused rule exists [Q1]"
    on_violation: "Not sent"
    source: [FR1.4, FR4.7, FR7.2, NFR3, NFR6]
  - id: BR7.8
    statement: "A suggestion counts only with a quote that is really there"
    category: validation
    applies_to: [Proposal, Clause]
    trigger: "The model answered"
    logic: "Accept it only IF the payer is shared, privateOwner or covered, the clause is one of those sent, and the quote has at least 5 words and stands in that clause word for word, ignoring only differences in spacing. IF the payer is privateOwner and the place is not inside an apartment THEN it is not accepted. An amount in the answer is ignored"
    on_violation: "Unclear, without showing the suggestion"
    source: [FR7.2, FR7.3, FR9.7]
  - id: BR7.9
    statement: "Without a usable suggestion the payer is unclear"
    category: policy
    applies_to: [Proposal]
    trigger: "The model finds no clause, fails, is too slow, or BR7.8 fails"
    logic: "At most 12 seconds with one more try; none IF the free limit is used up. Then the payer is unclear, and the stored reason says which: noDocument (no document covers this fault), suggestionRejected (the suggestion could not be checked), or suggestionUnavailable (the model was not available)"
    on_violation: "Unclear"
    source: [FR7.3]
  - id: BR7.10
    replaces: BR7.3
    statement: "A proposal says where the payer comes from"
    category: policy
    applies_to: [Proposal]
    trigger: "Showing a proposal"
    logic: "Show 'Source: rule' with number and version; 'Source: AI suggestion, not a rule. Please check the clause'; 'Source: your choice'; or 'Source: none, no rule applies'"
    on_violation: "None"
    source: [FR7.4]
  - id: BR7.11
    statement: "An unused rule is mentioned, never used"
    category: policy
    applies_to: [Rule, Proposal]
    trigger: "No active rule fits, but the newest version of a rule for this place and fault waits for review or is a draft"
    logic: "Add 'A rule for this fault is waiting for review and was not used' or '... is only a draft and was not used' to the proposal, with or without an AI suggestion [Q1]. Do not show its payer"
    on_violation: "None"
    source: [FR2.2, FR7.4]
  - id: BR7.12
    statement: "Without a rule all ten apartments take part in a shared cost"
    category: calculation
    applies_to: [Proposal, Split]
    trigger: "The payer is shared by an AI suggestion or by the committee head's choice"
    logic: "No apartment is exempt, even if the clause names only some. The proposal says: 'All ten apartments take part. If the clause says otherwise, change the shares after entering the price.'"
    on_violation: "None"
    source: [FR9.2]

  # 8. Correct, reasons and order
  - id: BR8.13
    replaces: BR8.2
    statement: "A proposal offers Approve, Correct and Reject"
    category: authorization
    applies_to: [Proposal]
    trigger: "Showing a proposal"
    logic: "IF the payer is unclear THEN only Correct and Reject, and Approve is refused even if it is sent. While the case waits for a price, its messages offer Enter price, Correct and Reject"
    on_violation: "Approve is refused"
    source: [FR8.2, FR8.12]
  - id: BR8.14
    statement: "Correct changes the place and the fault, or the payer, from lists"
    category: policy
    applies_to: [Case, Draft]
    trigger: "Correct"
    logic: "First choose 'Place and fault' or 'Who pays'. Each list shows all values except unknown, and 'Keep' when the present value is known. A place inside an apartment and a private owner also need an apartment, 1 to 10. The last press on a list counts. IF nothing differs at the end THEN say so and change nothing"
    on_violation: "Nothing changes"
    source: [FR4.4, FR7.6, FR8.3]
  - id: BR8.15
    statement: "A correction is possible until the price is confirmed"
    category: constraint
    applies_to: [Case, Split]
    trigger: "Correct, or a step of it"
    logic: "IF the case waits for a decision or a price and no split is confirming THEN allowed. Otherwise the button is no longer active"
    on_violation: "Nothing changes"
    source: [FR8.3, FR8.12]
  - id: BR8.16
    statement: "A changed known value and a chosen payer need a reason"
    category: validation
    applies_to: [Draft, CaseEvent]
    trigger: "The choices of a correction are complete"
    logic: "IF a known place, apartment or fault changes, or the payer is chosen, THEN ask for a reason of 1 to 500 characters. IF only unknown values are filled in THEN ask for none [Q5]. The history keeps the old and the new values in both cases"
    on_violation: "Explain and keep waiting"
    source: [FR8.3, FR8.10, NFR14]
  - id: BR8.17
    statement: "A changed place or fault is decided afresh"
    category: policy
    applies_to: [Case, Proposal]
    trigger: "A correction of the place or the fault counts"
    logic: "Check open cases (BR6.6), then the rules, then the AI suggestion (BR7.6). A payer that was chosen by hand before no longer counts, and the question says so"
    on_violation: "None"
    source: [FR8.3]
  - id: BR8.18
    statement: "A chosen payer replaces the rule or the suggestion"
    category: policy
    applies_to: [Proposal]
    trigger: "A correction of the payer counts"
    logic: "The new proposal has the chosen payer, the typed reason, the source 'your choice', and no clause. IF a rule that fits under BR2.3 (active, latest version, document still valid, no disagreement) gives the same payer and the same responsible apartment THEN use the rule again. For a lift fault the question adds that the two ground-floor apartments are left out only when the fault is 'lift repair outside the contract'"
    on_violation: "None"
    source: [FR7.6, FR8.3]
  - id: BR8.19
    statement: "A correction gives a new proposal and ends the old one"
    category: policy
    applies_to: [Case, Proposal, Split]
    trigger: "A correction counts"
    logic: "The case waits for a decision again, with a new proposal under the next number. The old proposal is replaced, a shown split is cancelled and an awaited price ends. Buttons of the old proposal are no longer active (BR8.6)"
    on_violation: "None"
    source: [FR8.3, FR8.7]
  - id: BR8.20
    replaces: BR8.10
    statement: "Texts are understood in a fixed order"
    category: policy
    applies_to: [AwaitedInput, HandledMessage]
    trigger: "A text arrives"
    logic: "(1) Emergency words. (2) IF the account is not signed in and the text is its valid sign-in code THEN the sign-in. (3) A price, reason or shares the committee head was asked for. (4) IF not signed in THEN BR3.4. (5) IF only an address or 6 digits THEN BR3.9. (6) An awaited place. (7) A new report"
    on_violation: "None"
    source: [FR8.10, FR8.11]
  - id: BR8.21
    statement: "One value is awaited at a time"
    category: constraint
    applies_to: [AwaitedInput, Draft]
    trigger: "The bot asks the committee head for a price, a reason or shares"
    logic: "An earlier awaited value ends, also one of another case, with its draft. The other way round, IF a draft is replaced or ends for any reason THEN its awaited value ends with it. A typed reason or shares count only for a draft of the right kind that is complete up to that question. A waiting ends too after 30 minutes or with Cancel; the timer closes it 2 minutes late, as in BR4.4. A text that is not accepted leaves the waiting and its end unchanged"
    on_violation: "None"
    source: [FR8.10]
  - id: BR8.22
    statement: "A half-finished change cannot be passed over"
    category: constraint
    applies_to: [Draft, Case]
    trigger: "Another button of a case with a draft"
    logic: "IF a change is decided and still being applied THEN refuse every action and ask to try again in a moment. IF a reason or shares are awaited for this case THEN refuse Approve, Enter price, Change price and Confirm, and ask to finish or cancel the change first; Reject, Correct, and Cancel under the shares end the draft and are carried out. IF only lists were shown so far THEN any other action ends the draft and is carried out"
    on_violation: "Refused; nothing changes"
    source: [FR8.7, FR8.10]
  - id: BR8.23
    replaces: BR8.11
    statement: "A case moves only along the allowed steps"
    category: constraint
    applies_to: [Case]
    trigger: "Any change of state"
    logic: "U1's steps, and: waitingForPrice to waitingForDecision (Correct), and waitingForDecision or waitingForPrice to joined (BR6.6). Closed, rejected and joined are final"
    on_violation: "Refused"
    source: [FR8.12]
  - id: BR8.24
    statement: "The rules for buttons hold for every new button"
    category: authorization
    applies_to: [Case, Emergency]
    trigger: "Correct, every list, Change shares, Cancel, Open a case, a typed reason or shares"
    logic: "Check the committee head by account number each time (BR8.5), and the number of the proposal or split the button was made for (BR8.6)"
    on_violation: "Refused; nothing changes"
    source: [FR8.6, FR8.7, NFR2]

  # 9. Changed shares
  - id: BR9.8
    statement: "Changed shares are typed as apartment and amount"
    category: validation
    applies_to: [Draft, Split]
    trigger: "A text while shares are awaited"
    logic: "One line for each apartment that changes, such as '3: 500.00'. Amounts follow BR9.1, but 0 is allowed. The other apartments keep their shares. IF a line cannot be read, or an apartment does not exist or occurs twice, THEN explain it and keep waiting"
    on_violation: "Explain and keep waiting"
    source: [FR8.10, FR9.5]
  - id: BR9.9
    statement: "Changed shares must add up to the exact price"
    category: validation
    applies_to: [Split]
    trigger: "Changed shares were read"
    logic: "IF the ten shares do not add up to the price THEN show the sum and the exact difference, and keep waiting. IF nothing differs THEN say so and change nothing. The system never fills in a difference itself"
    on_violation: "Explain and keep waiting"
    source: [FR9.5]
  - id: BR9.10
    statement: "Changed shares always need a reason and are shown again"
    category: policy
    applies_to: [Split]
    trigger: "The changed shares add up"
    logic: "Ask for a reason of 1 to 500 characters. Then replace the shown split with a new one that has the same price, and show all ten shares again, with each changed one marked and the reason. Nothing is charged before Confirm"
    on_violation: "None"
    source: [FR9.4, FR9.5]
  - id: BR9.11
    statement: "A share for an exempt apartment is flagged"
    category: policy
    applies_to: [Split]
    trigger: "Showing shares"
    logic: "IF an exempt apartment has a share above 0 THEN show 'exempt by the rule, but pays' at that apartment. It can still be confirmed"
    on_violation: "None"
    source: [FR9.5]
  - id: BR9.12
    replaces: BR9.4
    statement: "All shares are shown before anything is charged"
    category: policy
    applies_to: [Split]
    trigger: "A split is made"
    logic: "As BR9.4 of U1, with Confirm, Change price, Change shares and Cancel. A new price calculates all shares afresh; IF shares were changed by hand THEN the question for the price says that these changes are dropped"
    on_violation: "None"
    source: [FR9.4]

  # 10. Messages to residents
  - id: BR10.5
    replaces: BR10.1
    statement: "Everyone who reported before the decision gets one decision message"
    category: policy
    applies_to: [OutgoingMessage, Report]
    trigger: "A case becomes decided"
    logic: "Send the decision, its clause and the resident's own share; for covered and private, that no share is charged. One message for each resident who has at least one report that was on the case before the decision, even with several reports or accounts. A report was there before IF the history has its event 'reported' or 'joined' on this case, also for a report moved from another case, earlier than the event 'approved' (covered, private) or 'confirmed' (shared). Joining first finishes open work on the case, so the order of these events is always known. The same test decides whether a missing message is prepared later"
    on_violation: "None"
    source: [FR10.1, FR10.4]
  - id: BR10.6
    statement: "A decision by hand is explained without the typed reason"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "A decision message for a payer or shares chosen by the committee head"
    logic: "Say 'The committee decided that the cost is shared', '... is paid by the owner of the apartment where the fault started', or '... is covered', without a clause. For changed shares add 'The committee set the shares.' and keep the clause of a rule or suggestion. Never include the typed reason [Q2]"
    on_violation: "Refused"
    source: [FR10.1, FR10.5]
  - id: BR10.7
    replaces: BR10.2
    statement: "Without approval, residents get only allowed texts"
    category: authorization
    applies_to: [OutgoingMessage]
    trigger: "Preparing a message for a resident"
    logic: "Allowed are askPlace, notRegistered, codeSent, tooManyCodes, wrongCode, signedIn and decision, all in English and all with the reader in the first line. MessageFlows adds only the safety message"
    on_violation: "Refused"
    source: [FR4.6, FR8.9, FR10.2, FR10.3]

  # 11. Secrets, repeats and crashes
  - id: BR11.13
    statement: "A sign-in code exists only in the email and in memory"
    category: constraint
    applies_to: [SignInCode, OutgoingMessage]
    trigger: "Making, sending or checking a code"
    logic: "Codes come from a secure random source. Store only a fingerprint. Never put a code or an address into a stored message, a log, an error text or a file name. After a restart an unsent code is lost, and the resident asks for a new one"
    on_violation: "Refused"
    source: [NFR4, NFR5]
  - id: BR11.14
    statement: "FairShare may only send email"
    category: authorization
    applies_to: [SignInCode]
    trigger: "Sending a code"
    logic: "Ask Google for the permission to send only, and refuse to start sending IF the saved sign-in has more or other permissions. The saved sign-in lies outside Git and can only be read by the service. Try once more on a short failure. A failed email never changes the chat; the log says only what kind of failure it was"
    on_violation: "No email is sent"
    source: [NFR7, NFR15]
  - id: BR11.15
    statement: "A change counts from one save, and is then always completed"
    category: policy
    applies_to: [Draft, Case, Report, TelegramLink, Split]
    trigger: "Correct, joining, changed shares, sign-in, 'Open a case'"
    logic: "Each has one save from which it counts (functional-spec.md, workflows 12 to 18). Before it, a stop leaves everything as it was. After it, the timer completes the rest without a second result"
    on_violation: "None"
    source: [NFR8, NFR9]
  - id: BR11.16
    statement: "Buttons from before a new start cannot reach new cases"
    category: constraint
    applies_to: [Case]
    trigger: "FairShare starts with empty tables"
    logic: "The number of the first case is a setting. It must be higher than every case number that this bot has used, because old buttons in the chat carry those numbers"
    on_violation: "The guide says how to choose it"
    source: [FR8.7]
```

## Summary

| Topic | Rules | In short |
|---|---|---|
| Sign-in | BR3.4 to BR3.10 | Address, code by email, link. The same reply for known and unknown addresses |
| Emergencies | BR5.6 to BR5.9 | Saved after the alert; a case only after "Open a case" |
| Similar reports | BR6.1 to BR6.7 | Same place and fault join; others are named |
| Who pays | BR7.6 to BR7.12 | AI suggestion only without a usable rule, only with a checked quote |
| Correct | BR8.13 to BR8.24 | From lists, until the price is confirmed; a reason for real changes |
| Changed shares | BR9.8 to BR9.12 | Exact sum, a reason, shown again before Confirm |
| Messages | BR10.5 to BR10.7 | One decision message each; the typed reason stays with the committee head |
| Secrets and repeats | BR11.13 to BR11.16 | Codes are never stored; every change counts from one save |

**Rules of U1 that are replaced:** BR3.1, BR3.3, BR5.4, BR7.3, BR8.2, BR8.10, BR8.11, BR9.4, BR10.1 and BR10.2. All others stay, and the rules above cite some of them.
