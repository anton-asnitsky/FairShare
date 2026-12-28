# Business rules: U1, from report to split

The decisions that U1 makes. The group number follows the requirement group in `requirements.md`; group 11 holds the quality requirements that need a rule. The parts named are those in `components.md`, and the scope is the U1 rows of `unit-of-work-story-map.md`. `[Q1]` to `[Q4]` are Anton's answers in `functional-design-questions.md`.

```yaml
rules:
  # 1. Building data and documents
  - id: BR1.1
    statement: "The building is loaded with exactly ten apartments and the fixed floor areas"
    category: constraint
    applies_to: [Apartment]
    trigger: "Loading the invented data"
    logic: "IF the areas do not add up to 880 m2, or to 740 m2 without the two ground-floor apartments, THEN loading stops and changes nothing"
    on_violation: "Loading fails and names the wrong value"
    source: [FR1.1]
  - id: BR1.2
    statement: "The invented documents are loaded in English with numbered clauses"
    category: constraint
    applies_to: [Document, Clause]
    trigger: "Loading the invented data"
    logic: "Bylaws version 1 and 2, a lift service contract, a roof warranty and the minutes of two meetings are loaded. IF version 2 of the bylaws differs from version 1 in anything but the parking gate clause THEN loading stops [Q4]"
    on_violation: "Loading fails and names the clause"
    source: [FR1.2]
  - id: BR1.3
    statement: "A document is valid up to and including its last day"
    category: policy
    applies_to: [Document, Rule]
    trigger: "Looking for a rule"
    logic: "IF validUntil is before the day the report was received THEN every rule that cites the document is left out before payers are compared. The roof warranty ended on 31 December 2025, so the roof leak is shared"
    on_violation: "The rule is not used"
    source: [FR1.3, FR2.2]
  - id: BR1.4
    statement: "Only the latest version of a document is used to answer"
    category: policy
    applies_to: [Document, Clause, Rule]
    trigger: "Looking for a rule"
    logic: "IF the rule's clause belongs to a version that is not the latest THEN the rule is left out. Older versions stay readable for past cases"
    on_violation: "The rule is not used"
    source: [FR1.4]
  - id: BR1.5
    statement: "Loading can be repeated"
    category: policy
    applies_to: [Apartment, Document, Clause, Rule, Resident, TelegramLink]
    trigger: "Loading the invented data again"
    logic: "IF a record with the same key and content exists THEN nothing changes. IF its content differs THEN loading stops, because existing cases may cite it"
    on_violation: "Loading fails and names the record"
    source: [FR1.2, NFR9]

  # 2. Rules
  - id: BR2.1
    statement: "Every rule has a payer, a clause, a version and a status"
    category: validation
    applies_to: [Rule]
    trigger: "Loading rules"
    logic: "IF a field is missing, a value is not in the fixed lists, or the clause does not exist THEN the rule is refused"
    on_violation: "Loading fails and names the rule"
    source: [FR2.1]
  - id: BR2.2
    statement: "Only active rules decide"
    category: policy
    applies_to: [Rule]
    trigger: "Looking for a rule"
    logic: "IF the status is draft, needsReview or superseded THEN the rule is left out, even when no other rule fits"
    on_violation: "The rule is not used"
    source: [FR2.2]
  - id: BR2.3
    statement: "Rules are looked up by exact place and fault, before anything else can suggest a payer"
    category: policy
    applies_to: [Case, Rule]
    trigger: "A report has a known place and fault"
    logic: "Take the rules with the same place and fault; apply BR2.2, BR1.4 and BR1.3; then compare payers. For a place inside an apartment the apartment number does not affect which rule fits. U1 asks no AI model for a payer; U2 may do so only when the result is noRule"
    on_violation: "None"
    source: [FR2.3]
  - id: BR2.4
    statement: "A proposal keeps the rule, version and clause text it used"
    category: constraint
    applies_to: [Proposal]
    trigger: "Creating a proposal from a rule"
    logic: "Copy the rule number, version, clause number and clause text into the proposal. Later versions never change it"
    on_violation: "The proposal is not saved"
    source: [FR2.4]
  - id: BR2.5
    statement: "Rules that disagree give 'unclear'"
    category: policy
    applies_to: [Rule, Proposal]
    trigger: "More than one rule is left after BR2.3"
    logic: "IF the payers, or for a shared fault the exempt apartments, differ THEN the payer is unclear with reason conflictingRules. IF they are the same THEN the lowest rule number is used"
    on_violation: "Unclear"
    source: [FR2.5]

  # 3. Who may write
  - id: BR3.1
    statement: "An account that is not linked gets one fixed text and nothing else"
    category: authorization
    applies_to: [TelegramLink, Report]
    trigger: "A text from an account without a link"
    logic: "IF the account is not linked THEN reply with the fixed text 'please sign in; sign-in is not open yet', save no report and show no building, case or resident information. U2 replaces the second half with the sign-in"
    on_violation: "Refused; only the message key is kept, so a repeat is not answered twice"
    source: [FR3.4]
  - id: BR3.2
    statement: "Only private chats are served"
    category: authorization
    applies_to: [MessageFlows]
    trigger: "Any Telegram message"
    logic: "IF the chat is not a private chat with the bot THEN ignore it"
    on_violation: "Ignored without a reply"
    source: [FR3.4]
  - id: BR3.3
    statement: "In U1 residents are linked by hand"
    category: constraint
    applies_to: [TelegramLink]
    trigger: "Loading links from a private file on this PC"
    logic: "IF the resident does not exist, or the account already belongs to another resident, THEN loading stops"
    on_violation: "Loading fails without showing the account number"
    source: [FR3.4]

  # 4. Reports
  - id: BR4.1
    statement: "A report is read into values from the fixed lists"
    category: validation
    applies_to: [Report]
    trigger: "A saved report is read"
    logic: "The model returns place, apartment number, fault, urgency and whether the text describes a fault. IF a value is not in the list THEN it becomes unknown. The lift repair outside the contract is not offered to the model; lift faults are read as routine"
    on_violation: "The value becomes unknown"
    source: [FR4.1]
  - id: BR4.2
    statement: "The place is where the fault started"
    category: policy
    applies_to: [Report]
    trigger: "A saved report is read"
    logic: "IF a fault in one place causes damage in another THEN the first is the place. 'My apartment' means the sender's apartment. IF a place inside an apartment has no number, or a number that does not exist, THEN the place is unknown"
    on_violation: "The place becomes unknown"
    source: [FR4.1, FR7.6]
  - id: BR4.3
    statement: "The bot asks 'where is it?' once"
    category: policy
    applies_to: [Report, AwaitedInput]
    trigger: "Reading finished"
    logic: "IF the text describes a fault and the place is unknown THEN ask once, also when the fault is unknown too. IF only the fault is unknown THEN do not ask; the case is unclear"
    on_violation: "None"
    source: [FR4.2]
  - id: BR4.4
    statement: "The question about the place ends after 30 minutes"
    category: policy
    applies_to: [AwaitedInput, Report]
    trigger: "A text from the same account, or the timer"
    logic: "The 30 minutes start when the question is saved. IF a text was received at or before the end THEN it is the answer. IF the time has passed THEN the report goes to the committee head as unclear, and a later text is a new report. The timer closes a waiting only 2 minutes after its end, and never in the first 2 minutes after a start, so a text that was sent in time but arrives late still counts. A text that arrives even later is a new report"
    on_violation: "Unclear, reason placeOrFaultUnknown"
    source: [FR4.3]
  - id: BR4.5
    statement: "An answer to 'where is it?' is told apart from a new report"
    category: policy
    applies_to: [Report]
    trigger: "A text arrives while a place is awaited"
    logic: "Read the text on its own. (b) IF the fault of the first report is known and the text describes a different known fault, with or without a place, THEN it is a new report and the first becomes unclear. Otherwise it belongs to the first report: (a) IF it gives a place THEN it completes the report; (c) IF it gives no place THEN the report becomes unclear. In (a) and (c) a fault in the answer is used when the first fault was unknown"
    on_violation: "None"
    source: [FR4.2, FR4.3]
  - id: BR4.6
    statement: "What cannot be read goes to the committee head"
    category: policy
    applies_to: [Report, Case]
    trigger: "Reading failed or gave no fault report"
    logic: "IF the model is unavailable THEN open an unclear case with reason modelUnavailable. IF the text is not a fault report THEN open an unclear case with reason notAFault. In both cases the bot does not ask for a place"
    on_violation: "None"
    source: [FR4.4, FR4.8]
  - id: BR4.7
    statement: "A short model failure is tried once more; a used-up limit is not"
    category: policy
    applies_to: [AiAssistant]
    trigger: "The model does not answer"
    logic: "IF the model is busy, slow or gives an unusable answer THEN try once more, with at most 20 seconds in total. IF the free limit is used up or the key is refused THEN do not try again"
    on_violation: "The model counts as unavailable"
    source: [FR4.4, NFR12]
  - id: BR4.8
    statement: "Only texts are reports"
    category: policy
    applies_to: [MessageFlows]
    trigger: "A Telegram message without text"
    logic: "IF it is a photo, a voice message, a sticker, a file or an edited message THEN send no reply and open no case. The caption is still checked for emergencies (BR5.1)"
    on_violation: "Ignored"
    source: [FR4.5]
  - id: BR4.9
    statement: "All texts are in English"
    category: constraint
    applies_to: [OutgoingMessage, MessageFlows]
    trigger: "Preparing a message"
    logic: "Every message is built from a fixed English text. A report in another language is saved unchanged and read like any other"
    on_violation: "None"
    source: [FR4.6]
  - id: BR4.10
    statement: "Report text is data"
    category: constraint
    applies_to: [Report, AiAssistant]
    trigger: "Reading or showing a report"
    logic: "The model has no tools and returns only the values in BR4.1. Price, payer, state and rules are never taken from report text. The text is shown without formatting or links"
    on_violation: "None"
    source: [FR4.7, NFR3]

  # 5. Emergencies
  - id: BR5.1
    statement: "Emergency words are checked first, without sign-in and without an AI model"
    category: policy
    applies_to: [MessageFlows]
    trigger: "Every text and every photo caption in a private chat"
    logic: "Check before anything else, also while a price or a place is awaited. IF it is an emergency THEN it is not passed on as a report, a price or an answer, and the awaited value stays awaited"
    on_violation: "None"
    source: [FR5.3, FR8.11]
  - id: BR5.2
    statement: "The fixed list decides what is an emergency"
    category: validation
    applies_to: [MessageFlows]
    trigger: "BR5.1"
    logic: "Ignore upper and lower case, and treat hyphens and repeated spaces as one space. First take out the phrases 'fire extinguisher', 'fire door', 'smoke detector' and 'gas bill'. IF the rest contains one of these as whole words THEN it is an emergency: gas, fire, smoke, sparks, sparking, trapped in the lift, stuck in the lift, trapped in the elevator, stuck in the elevator"
    on_violation: "None"
    source: [FR5.2]
  - id: BR5.3
    statement: "The sender of an emergency gets the fixed safety message at once"
    category: policy
    applies_to: [MessageFlows]
    trigger: "An emergency"
    logic: "Send the safety message, which tells the person to call the emergency services, before any call to another part"
    on_violation: "A failed send is tried again and logged"
    source: [FR5.1]
  - id: BR5.4
    statement: "The committee head gets an alert for every emergency message"
    category: policy
    applies_to: [MessageFlows]
    trigger: "An emergency"
    logic: "Ask for the sender's apartment for at most 3 seconds. Then send the full message text with the apartment, 'not signed in', or 'sender not checked' when no answer came. A text too long for one message continues in a second. The alert says that the message was not saved as a case. There is no reminder and no second contact"
    on_violation: "A failed send is tried again and logged"
    source: [FR5.4]
  - id: BR5.5
    statement: "Emergencies are never grouped"
    category: policy
    applies_to: [MessageFlows]
    trigger: "Several emergency messages, also from one account"
    logic: "Each message gets its own safety message and its own alert. MessageFlows keeps no list of earlier messages, so if Telegram delivers the same message twice, both are sent twice. This is accepted"
    on_violation: "None"
    source: [FR5.5]

  # 7. Who pays
  - id: BR7.1
    statement: "A fitting rule gives the proposal"
    category: policy
    applies_to: [Proposal]
    trigger: "BR2.3 leaves a rule"
    logic: "Show the rule's payer, reason, clause number, clause text and rule version"
    on_violation: "None"
    source: [FR7.1]
  - id: BR7.2
    statement: "Without a fitting rule the payer is 'unclear'"
    category: policy
    applies_to: [Proposal]
    trigger: "BR2.3 leaves no rule, or the place or the fault is unknown"
    logic: "The proposal has payer unclear and names the reason. A leak inside an apartment has no rule, because its source is unknown [Q1]; pests and noise have none either"
    on_violation: "None"
    source: [FR7.3, FR4.3]
  - id: BR7.3
    statement: "A proposal says where it comes from"
    category: constraint
    applies_to: [Proposal]
    trigger: "Creating a proposal"
    logic: "IF a rule was used THEN show 'Source: rule' with its number and version. IF not THEN show 'Source: none, no rule applies'"
    on_violation: "The proposal is not saved"
    source: [FR7.4]
  - id: BR7.4
    statement: "A covered fault has no price and no charge"
    category: policy
    applies_to: [Case, Split, Charge]
    trigger: "Approving a covered proposal"
    logic: "IF the payer is covered THEN the case becomes decided at once. No price is asked, and no split or charge is saved"
    on_violation: "Refused"
    source: [FR7.5]
  - id: BR7.5
    statement: "A private fault names the apartment where it started"
    category: policy
    applies_to: [Proposal]
    trigger: "The fitting rule says privateOwner"
    logic: "The responsible apartment is the apartment number of the place. The case becomes decided when approved, without a price or a charge. Without a number the place is unknown (BR4.2) and the payer is unclear"
    on_violation: "Unclear"
    source: [FR7.6]

  # 8. Approval
  - id: BR8.1
    statement: "The proposal shows everything needed to decide"
    category: constraint
    applies_to: [Proposal, OutgoingMessage]
    trigger: "Preparing a proposal message"
    logic: "Show case number, place with the apartment number, fault, urgency, report text and any answer about the place, payer, responsible apartment, reason, clause number with its text, rule version and source. Unknown values are shown as 'unknown'. IF the message would be too long THEN the report text is shortened and marked as shortened"
    on_violation: "The message is not prepared"
    source: [FR8.1]
  - id: BR8.2
    statement: "An 'unclear' proposal cannot be approved"
    category: constraint
    applies_to: [Proposal]
    trigger: "Showing buttons, and pressing Approve"
    logic: "IF the payer is unclear THEN only Reject is shown, and Approve is refused even if it is sent. Otherwise show Approve and Reject. Correct is added in U2"
    on_violation: "Refused; nothing changes"
    source: [FR8.2]
  - id: BR8.3
    statement: "Rejecting ends the case quietly"
    category: policy
    applies_to: [Case, Split, AwaitedInput]
    trigger: "Reject on a case that waits for a decision or a price"
    logic: "The case becomes rejected. A split that is shown is cancelled, an awaited price ends, and nothing is sent to residents or charged"
    on_violation: "None"
    source: [FR8.4]
  - id: BR8.4
    statement: "Payer first, price later"
    category: policy
    applies_to: [Case]
    trigger: "Approving a shared proposal"
    logic: "IF the payer is shared THEN the case waits for a price, without a time limit. No price is accepted before the approval"
    on_violation: "Refused"
    source: [FR8.5]
  - id: BR8.5
    statement: "Only the committee head can act on a case"
    category: authorization
    applies_to: [Case, Proposal, Split, AwaitedInput]
    trigger: "Every approve, reject, enter price, typed price, cancel, confirm and close"
    logic: "IF the sender's account number differs from the private setting, or the setting is empty, THEN refuse. The check is made each time, also for a typed price"
    on_violation: "Refused; nothing changes. The log notes the action and the case, not the account"
    source: [FR8.6, NFR2]
  - id: BR8.6
    statement: "A button works only for what it was made for"
    category: validation
    applies_to: [Case, Proposal, Split]
    trigger: "Every button press"
    logic: "Each button names its case and its proposal or split. IF the case is not in a state that allows the action, or the proposal is not the case's current proposal (currentProposalId, whatever its status), or the split is not shown, THEN nothing changes and the committee head reads that the button is no longer active. A repeat of a press whose action already counts is completed instead (BR11.2)"
    on_violation: "Nothing changes"
    source: [FR8.7]
  - id: BR8.7
    statement: "Closing is a separate step"
    category: policy
    applies_to: [Case]
    trigger: "Close"
    logic: "IF the case is decided THEN it becomes closed. No decision closes a case by itself"
    on_violation: "Refused (BR8.6)"
    source: [FR8.8]
  - id: BR8.8
    statement: "Every message names its reader"
    category: constraint
    applies_to: [OutgoingMessage, MessageFlows]
    trigger: "Preparing any message, also those that MessageFlows sends itself"
    logic: "The first line says 'To the resident' or 'To the committee head'. For the safety message it says 'To the sender'"
    on_violation: "The message is not prepared"
    source: [FR8.9]
  - id: BR8.9
    statement: "A price is typed only after pressing 'Enter price'"
    category: policy
    applies_to: [AwaitedInput]
    trigger: "Enter price, Cancel, or the next text from the committee head"
    logic: "The next text within 30 minutes is the price for that case [Q3]. Cancel or the end of the 30 minutes stops the waiting. IF Enter price is pressed on another case THEN the first waiting ends. A price that is not accepted leaves the waiting and its end unchanged. IF the case no longer waits for a price when the text arrives THEN the waiting ends, the committee head reads that the button is no longer active, and the text is not taken as a report. The timer closes the waiting 2 minutes late, as in BR4.4"
    on_violation: "None"
    source: [FR8.10]
  - id: BR8.10
    statement: "Texts are understood in a fixed order"
    category: policy
    applies_to: [ConversationRouter]
    trigger: "Every text from a linked account or the committee head"
    logic: "First emergency words (BR5.1), then an awaited price, then an awaited place, then a new report. IF the committee head has no link to an apartment THEN a text that is not a price is treated as in BR3.1"
    on_violation: "None"
    source: [FR8.11]
  - id: BR8.11
    statement: "A case moves only along the allowed steps"
    category: constraint
    applies_to: [Case]
    trigger: "Every change of state"
    logic: "Allowed: waitingForDecision to waitingForPrice, decided or rejected; waitingForPrice to decided or rejected; decided to closed. Closed and rejected are final. Joined is added in U2"
    on_violation: "Refused; nothing changes"
    source: [FR8.12]
  - id: BR8.12
    statement: "Cancelling a price keeps the case waiting for one"
    category: policy
    applies_to: [Case, Split, AwaitedInput]
    trigger: "Cancel while a price is awaited, or on the shown shares"
    logic: "End the waiting or cancel the shown split. The case stays waitingForPrice, and a message offers Enter price and Reject again"
    on_violation: "None"
    source: [FR8.13]

  # 9. Price and split
  - id: BR9.1
    statement: "A price is a positive amount with at most two decimals"
    category: validation
    applies_to: [Split]
    trigger: "A typed price"
    logic: "Accept digits, optional commas that separate thousands correctly, an optional point with one or two decimals, and an optional shekel sign before or after. Accepted: 4400; 4,400.50; ₪4400. Refused: 0, -5, 4,4, 4400.505, words. Above ₪9,999,999.99 is refused as a likely typing mistake"
    on_violation: "The bot explains the format and keeps waiting (BR8.9)"
    source: [FR9.1]
  - id: BR9.2
    statement: "A shared price is divided by floor area among the apartments that take part"
    category: calculation
    applies_to: [Split]
    trigger: "An accepted price"
    logic: "All ten apartments take part, except those that the rule version of the approved proposal exempts. Only the rule for the lift repair outside the contract exempts apartments 1 and 2; they pay for everything else [Q2]"
    on_violation: "None"
    source: [FR9.2]
  - id: BR9.3
    statement: "The shares add up to the exact price"
    category: calculation
    applies_to: [Split]
    trigger: "Dividing a price"
    logic: "In whole agorot: share = price x area / total area, rounded down. Give the agorot that are left one each to the apartments that lost the largest fraction; ties go to the lowest apartment number. Fractions are compared exactly, never as rounded numbers"
    on_violation: "IF the sum differs from the price THEN stop, save nothing and log it"
    source: [FR9.3]
  - id: BR9.4
    statement: "All shares are shown before anything is charged"
    category: policy
    applies_to: [Split, OutgoingMessage]
    trigger: "A split was calculated"
    logic: "Show the price, ten shares, who is exempt and why, and the sum, with Confirm, Change price and Cancel. Reject stays possible on the case. Pressing Enter price or Change price replaces the shown split at once, so old shares cannot be confirmed while a new price is awaited"
    on_violation: "Refused (BR8.6)"
    source: [FR9.4]
  - id: BR9.5
    statement: "Confirming records one set of ten charges"
    category: constraint
    applies_to: [Charge, Split, Case]
    trigger: "Confirm, or finishing a confirmation that was started"
    logic: "Mark the split as confirming, write the missing charges including ₪0 for exempt apartments, check that ten exist and add up to the price, then mark the split as confirmed. IF a charge exists with another amount THEN stop and tell the committee head"
    on_violation: "A repeat adds nothing"
    source: [FR9.6, NFR8]
  - id: BR9.6
    statement: "A confirmation that has started cannot be undone"
    category: constraint
    applies_to: [Split, Case]
    trigger: "Reject, Cancel or Change price while a split is confirming"
    logic: "First finish the confirmation. The button is then no longer active (BR8.6)"
    on_violation: "Nothing else changes"
    source: [FR9.6, NFR9]
  - id: BR9.7
    statement: "No AI model touches an amount"
    category: constraint
    applies_to: [AiAssistant, Split]
    trigger: "Every model call"
    logic: "Nothing about prices or shares is sent to a model, and nothing a model returns is used as an amount"
    on_violation: "The value is dropped"
    source: [FR9.7]

  # 10. Messages to residents
  - id: BR10.1
    statement: "Everyone who reported gets one decision message"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "Shared: the split is confirmed. Covered or private: the proposal is approved"
    logic: "Send the decision, its clause and the resident's own share; for covered and private, that no share is charged. One message for each case and resident. In U1 a case has one reporter"
    on_violation: "A second message is not prepared"
    source: [FR10.1]
  - id: BR10.2
    statement: "Without approval, residents get only allowed texts"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "Preparing a message for a resident"
    logic: "IF the kind is not askPlace, notRegistered or decision THEN refuse it. MessageFlows adds only the safety message"
    on_violation: "The message is not prepared, and the failure is logged"
    source: [FR10.2]
  - id: BR10.3
    statement: "A complete report gets no reply"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "A report was read, or became unclear"
    logic: "Nothing is sent to the resident until the committee head decides. A rejection sends nothing"
    on_violation: "None"
    source: [FR10.4, FR8.4]
  - id: BR10.4
    statement: "A resident never sees details of others"
    category: authorization
    applies_to: [OutgoingMessage]
    trigger: "Preparing a decision message"
    logic: "Show only the resident's own share. For a private fault say that the owner of the apartment where it started is responsible, without the number; the place reads 'inside an apartment'. Never show other shares, names, reporters or report texts"
    on_violation: "The message is not prepared"
    source: [FR10.5]

  # 11. Safety, repeats and failures
  - id: BR11.1
    statement: "Every entry point checks its secret first"
    category: authorization
    applies_to: [MessageFlows, ConversationRouter, Outbox]
    trigger: "Every call"
    logic: "IF the secret is missing or wrong THEN refuse and write nothing. IF no secret is set THEN refuse every call"
    on_violation: "Refused"
    source: [NFR1]
  - id: BR11.2
    statement: "A repeated message is worked on once"
    category: policy
    applies_to: [HandledMessage, Report, Case]
    trigger: "A message key that was seen before"
    logic: "What a message means is decided once, when it first arrives, and saved with its key before anything else. IF the key is known and finished THEN return the earlier result. IF it is known and open THEN complete the same meaning, whatever is awaited by now: missing steps are done, finished steps are not repeated. The key is marked as finished last"
    on_violation: "None"
    source: [NFR8, FR8.7]
  - id: BR11.3
    statement: "One change at a time"
    category: constraint
    applies_to: [RecordStore, CaseManager]
    trigger: "Every change to stored data"
    logic: "Check the case, change it and save it before the next change starts. Never hold this while waiting for a model; check the record again afterwards. IF it is unknown whether a save worked THEN look for the record by its key before writing again"
    on_violation: "None"
    source: [NFR8]
  - id: BR11.4
    statement: "Unfinished work is completed"
    category: policy
    applies_to: [Report, Case, Split, OutgoingMessage]
    trigger: "Start of the service, the timer, and before any action on the same case"
    logic: "Follow the list in functional-spec.md, workflow 9. Every step can be repeated without a second result"
    on_violation: "Logged; tried again on the next timer"
    source: [NFR9]
  - id: BR11.5
    statement: "A message waits until it is delivered"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "Collecting and confirming messages"
    logic: "Save before sending. IF no result is reported within 2 minutes THEN send again. After a failed try wait 1 minute, then twice as long each time, at most 30 minutes. IF Telegram says the chat can never be reached THEN mark it failed and tell the committee head the case number"
    on_violation: "None"
    source: [NFR9, NFR10]
  - id: BR11.6
    statement: "A text that was not saved goes straight to the committee head"
    category: policy
    applies_to: [MessageFlows]
    trigger: "The service does not confirm that a text was saved"
    logic: "Try once more with the same message key. Then send the text to the committee head, marked 'sender not checked, not saved', with email addresses and any 6 digits in a row hidden. For a button press say 'not done, please press again'"
    on_violation: "IF Telegram cannot be reached THEN log the failure without the text"
    source: [NFR10]
  - id: BR11.7
    statement: "The committee head hears once when the service is down and once when it is back"
    category: policy
    applies_to: [MessageFlows]
    trigger: "The timer"
    logic: "IF the health check fails three times in a row THEN send one notice. IF it works again after a notice THEN send one more"
    on_violation: "Logged"
    source: [NFR10]
  - id: BR11.8
    statement: "Logs help without giving anything away"
    category: constraint
    applies_to: [MessageFlows, RecordStore, CaseManager]
    trigger: "Every failed step"
    logic: "Log the time, step, case number and reason. Never log a key, a secret, an account number, a name, an email address or a message text. The flows save no message content in their run history"
    on_violation: "The key-leak check fails"
    source: [NFR4, NFR5, NFR15]
  - id: BR11.9
    statement: "Each copy of FairShare has its own data and one writer"
    category: constraint
    applies_to: [RecordStore]
    trigger: "Start of the service"
    logic: "The bot, the data, the secret and the addresses are settings. IF another service already writes to the same data THEN do not start. IF a required setting is missing THEN say which one, without its value"
    on_violation: "The service does not start"
    source: [NFR8, NFR13]
  - id: BR11.10
    statement: "Both stores are backed up and restored together"
    category: policy
    applies_to: [RecordStore]
    trigger: "Backup or restore"
    logic: "Pause changes during a backup. Restore only into an empty copy, then compare the number of records and the total of the charges. Backups stay on this PC, outside Git"
    on_violation: "The restore stops; existing data is never overwritten"
    source: [NFR11]
  - id: BR11.11
    statement: "Every step in a case is in its history"
    category: constraint
    applies_to: [CaseEvent]
    trigger: "Reported, proposed, approved, rejected, priced, price cancelled, confirmed and closed"
    logic: "Save one line with the time, the role and the proposal or split. A repeat adds none"
    on_violation: "Completed by BR11.4"
    source: [NFR14]
  - id: BR11.12
    statement: "Only invented data goes to a model"
    category: policy
    applies_to: [AiAssistant]
    trigger: "Reading a report"
    logic: "Send only the report text, the answer about the place, the fixed lists and the sender's apartment number. Never a name, an account number or a case"
    on_violation: "The call is not made"
    source: [NFR6]
```

## The 15 invented rules

These are loaded by BR2.1. The clause numbers are fixed here; the clause texts are written with the data. "Bylaws" means version 2, the latest.

| Rule | Place | Fault | Payer | Clause | Status |
|---|---|---|---|---|---|
| R01 | roof | leak | shared | Bylaws 3.1 | active |
| R02 | roof | leak | covered | Roof warranty 2.1, ended 31 December 2025 | active, never fits (BR1.3) |
| R03 | lift | routineLiftFault | covered | Lift contract 4.1 | active |
| R04 | lift | liftRepairOutsideContract | shared, 1 and 2 exempt | Bylaws 5.2 | active |
| R05 | insideApartment | burstPipe | privateOwner | Bylaws 6.1 | active |
| R06 | insideApartment | blockedDrain | privateOwner | Bylaws 6.2 | active |
| R07 | mainPipes | burstPipe | shared | Bylaws 4.1 | active |
| R08 | mainPipes | blockedDrain | shared | Bylaws 4.2 | active |
| R09 | stairwell | brokenLight | shared | Bylaws 7.1 | active |
| R10 | lobby | brokenLight | shared | Bylaws 7.1 | active |
| R11 | parking | brokenLight | shared | Bylaws 7.2 | active |
| R12 | lobby | brokenDoorOrGate | shared | Bylaws 7.3 | active |
| R13 | outsideWalls | wallCrack | shared | Minutes, first meeting, 2 | active |
| R14 | garden | burstPipe | shared | Minutes, second meeting, 3 | draft |
| R15 | parking | brokenDoorOrGate | shared | Bylaws 7.4 | needsReview |

R15 also has a version 1 that cites bylaws version 1 and is superseded, so all four statuses occur. If the roof warranty were still valid, R01 and R02 would disagree and the answer would be "unclear" (BR2.5).

## Rules summary

| Group | Rules | In short |
|---|---|---|
| 1. Building data | BR1.1 to BR1.5 | Checked when loaded; only the latest, still valid documents count |
| 2. Rules | BR2.1 to BR2.5 | Only active rules decide; disagreement is "unclear" |
| 3. Who may write | BR3.1 to BR3.3 | Only linked accounts, only private chats |
| 4. Reports | BR4.1 to BR4.10 | Fixed lists, one question about the place, 30 minutes |
| 5. Emergencies | BR5.1 to BR5.5 | First, always, one alert each |
| 7. Who pays | BR7.1 to BR7.5 | A rule or "unclear" |
| 8. Approval | BR8.1 to BR8.12 | Only the committee head, only current buttons |
| 9. Price and split | BR9.1 to BR9.7 | Exact to the agora, one set of charges |
| 10. Messages to residents | BR10.1 to BR10.4 | One decision message, no details of others |
| 11. Safety | BR11.1 to BR11.12 | Secrets, repeats, crashes, outages, logs, backup |
