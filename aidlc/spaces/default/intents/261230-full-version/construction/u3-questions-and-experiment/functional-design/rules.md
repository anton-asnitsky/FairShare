# Business rules: U3, questions and experiment

This file lists the rules that U3 adds. The rules of the first release (`261227-fault-to-split`, U1 and U2) stay valid, except where `replaces` names one. Groups 12 to 16 are new. Sources are requirement numbers in `requirements.md`; `[Q1]` and `[Q2]` are Anton's answers in `functional-design-questions.md`. The scope is that of U3 in `unit-of-work.md` and `unit-of-work-story-map.md`, and the parts are those of `components.md`.

```yaml
rules:
  # 12. Sorting a text
  - id: BR12.1
    replaces: BR8.20
    statement: "Texts are understood in a fixed order"
    category: policy
    applies_to: [IncomingText, HandledMessage]
    trigger: "A text that is no emergency"
    logic: "Emergency words are checked first, by the flows, for every text. Then: a sign-in code or address of an account that is not signed in; a price, reason or shares that the committee head is asked for; any other text of an account that is not signed in, which gets the fixed sign-in text and is not saved (BR3.4); an address or code of a signed-in account; otherwise a new text, also from the committee head. If a place is awaited for this account, note its report with the text"
    on_violation: "None"
    source: [FR12.2, FR8.11]
  - id: BR12.2
    statement: "A new text is saved before an AI model sees it"
    category: constraint
    applies_to: [IncomingText]
    trigger: "A new text"
    logic: "Save the message key, then the IncomingText with the status new. Only then answer that more work is needed"
    on_violation: "Not saved: the flow sends the text to the committee head, as in the first release"
    source: [FR12.15]
  - id: BR12.3
    replaces: BR4.1
    statement: "One reading decides what a text is"
    category: policy
    applies_to: [IncomingText]
    trigger: "A text with the status new"
    logic: "The model says for \"reports a fault\" and \"asks a question\" yes, no or unsure. Fault yes and question no: fault. Fault no and question yes, with a known kind: question. Both no: unclear. Anything else, also both yes: unsure. A request to repair something is a fault and not a question"
    on_violation: "An answer that cannot be read counts as unavailable"
    source: [FR12.2, FR4.8]
  - id: BR12.4
    statement: "A reading counts only with values from the lists and words from the text"
    category: validation
    applies_to: [IncomingText]
    trigger: "An answer of the model"
    logic: "Place, fault, urgency, kind of question and kind of lift repair must be in their lists; otherwise unknown or none. \"Not in the list\" means that a fault or work is named that no fault in the list fits: it is saved as unknown, and a possible share becomes a question of the kind other, except for a lift repair that is routine or outside the contract. The words copied for a place or a price must be in the text; otherwise they are dropped. Instructions in the text change nothing. \"Repair outside the lift contract\" is used only for a possible share; a fault report never gets it from the model, as before"
    on_violation: "The value is dropped"
    source: [FR12.2]
  - id: BR12.5
    statement: "An unsure text gets two buttons"
    category: policy
    applies_to: [IncomingText, OutgoingMessage]
    trigger: "The result is unsure"
    logic: "Prepare one message with the resident's own text and the buttons Question and Fault. Until a press nothing is answered and no case is opened. A long text is shortened in this message only"
    on_violation: "None"
    source: [FR12.3]
  - id: BR12.6
    statement: "Only the writer can press, and the first press counts"
    category: authorization
    applies_to: [IncomingText]
    trigger: "A press of Question or Fault"
    logic: "The pressing account must be the one that wrote the text, the status must be asked, and at most 30 minutes may have passed. Save the choice and the key of the press first; from then on it counts. Question without a known kind becomes a document question. The saved reading is used again"
    on_violation: "Refused without a message; a press by another account is logged"
    source: [FR12.3]
  - id: BR12.7
    statement: "After 30 minutes the text goes to the committee head"
    category: policy
    applies_to: [IncomingText]
    trigger: "The timer finds an asked text that ended more than 2 minutes ago"
    logic: "Treat it as unclear (BR12.8). The 2 minutes let a press arrive that was made in time"
    on_violation: "None"
    source: [FR12.3]
  - id: BR12.8
    replaces: BR4.8
    statement: "A text that is neither becomes an unclear report"
    category: policy
    applies_to: [Report, Case]
    trigger: "The route is unclear"
    logic: "Save a report and open a case with the payer unclear and the reason notAFault. The committee head can correct or reject it"
    on_violation: "None"
    source: [FR12.3, FR4.8]
  - id: BR12.9
    replaces: BR4.6
    statement: "Without the model no text is lost"
    category: policy
    applies_to: [IncomingText, Report]
    trigger: "No usable answer in the time, or the limit, the credit or the key no longer works"
    logic: "Save the text as a report without a reading. The committee head gets the case with the reason modelUnavailable and chooses place and fault"
    on_violation: "None"
    source: [FR12.15]
  - id: BR12.10
    statement: "A text that arrives while a place is awaited is read like any other"
    category: policy
    applies_to: [IncomingText, Report]
    trigger: "A text with an awaited report"
    logic: "Question: answer it; the place stays awaited until its old end time. No model: the committee head chooses the place. Everything else, also unsure: it is the answer about the place and is judged as in BR4.5; a different fault becomes a new report. Until such a text is done, the time limit for the place does not end, and a second text waits for the first. All waiting texts go on one after the other; none is begun after 25 seconds, and the timer does the rest. A text that failed 3 times holds neither the place nor the texts behind it, but is still tried. If the report no longer waits, also when this shows only after the route was saved, the text is handled as a new one by its saved reading: fault, question or unclear. Only then is it emptied"
    on_violation: "None"
    source: [FR12.2, FR4.8]
  - id: BR12.11
    statement: "Work on a text is tried at most three times"
    category: policy
    applies_to: [IncomingText]
    trigger: "Sorting or answering starts"
    logic: "Count the attempt before asking the model. One finished round without an answer ends the tries at once. If three rounds were cut off by a stop, a text becomes a report without a reading and a question gets the refusal"
    on_violation: "None"
    source: [FR12.15]
  - id: BR12.12
    statement: "A finished text is emptied"
    category: constraint
    applies_to: [IncomingText]
    trigger: "The report, the answer or the refusal is saved"
    logic: "Set the status done and empty the text and the price words in the same save. A fault keeps its text in its report. The message with the two buttons is emptied too, once it was delivered or has failed and its text is done"
    on_violation: "None"
    source: [FR12.13]
  # 13. Questions and answers
  - id: BR13.1
    statement: "The resident comes from the sign-in only"
    category: authorization
    applies_to: [Question, Resident]
    trigger: "Any question"
    logic: "Take the resident and the apartment from the account. No apartment, name, role or account from the text or from the model is accepted. The committee head is answered as the resident of their own apartment"
    on_violation: "None"
    source: [FR12.1, FR12.12]
  - id: BR13.2
    statement: "10 questions in 60 minutes and 30 in 24 hours"
    category: constraint
    applies_to: [Question]
    trigger: "A text is a question"
    logic: "In one locked step count the questions of this resident with the result answered, refused or still empty. Below both limits: save the new Question. Otherwise save it with the result overLimit and send the limit text, without search and without another model call. Questions over the limit do not count. Fault reports and emergencies are never limited"
    on_violation: "The limit text"
    source: [FR12.14]
  - id: BR13.3
    statement: "There are three kinds of answer"
    category: policy
    applies_to: [Question]
    trigger: "A question within the limits"
    logic: "Document: BR13.4. Own reports: BR13.8. Possible share: BR13.10. Other: the refusal"
    on_violation: "The refusal (BR13.7)"
    source: [FR12.1]
  - id: BR13.4
    statement: "A document answer needs a clause that was offered and words that are in it"
    category: validation
    applies_to: [Clause]
    trigger: "DocumentSearch returned clauses"
    logic: "The model gets the question and the clauses with list numbers, and each clause's marks \"ended\" and \"only proposed\". It returns one number or none, and copied words. Accept it only if the number was offered, the words are at least 5 and stand in this clause (the quote check of the first release), and the clause still belongs to the latest version"
    on_violation: "The refusal"
    source: [FR12.4, FR12.5, FR11.4]
  - id: BR13.5
    statement: "A document answer shows the whole stored clause and fixed words"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "An accepted clause"
    logic: "Document title, version and clause number, the whole clause, the lines of BR13.6, then: \"This is what the document says. It is not legal advice. To report a fault, write what is broken and where.\" No word of the model is sent"
    on_violation: "None"
    source: [FR12.4, FR12.7]
  - id: BR13.6
    statement: "Ended and only proposed clauses say so"
    category: policy
    applies_to: [Document, Clause]
    trigger: "An accepted clause"
    logic: "If the last day of the document is before today in Israel: \"This document ended on [day].\" If the clause is named as only proposed: \"This was only proposed. It was not decided.\""
    on_violation: "None"
    source: [FR12.6]
  - id: BR13.7
    statement: "The refusal is always the same"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "No answer can be given, for any reason"
    logic: "Send exactly \"I cannot answer this, ask the committee\". Do not say why and show nothing of the failed answer"
    on_violation: "None"
    source: [FR12.5]
  - id: BR13.8
    statement: "Own reports are answered from saved data"
    category: policy
    applies_to: [Case, Report]
    trigger: "A question about own reports"
    logic: "Take the cases of this resident's reports; follow a joined case to the last one; each case once. The newest 5 first, then \"and N more\". Show number, place, fault and state. Before the decision, and while the price is missing, show no payer and no clause; the state is then \"waiting for a decision\" or \"waiting for the price\" [Q1]. After it: the payer, the clause or \"Decided by the committee\", and the own share if there is one. A rejected case is shown as \"closed without a decision\". A report without a case is shown as \"being handled\", or \"waiting for your answer: where is it?\". Without reports: \"You have no reports.\" No apartment number but the resident's own is ever shown: otherwise the place is \"inside an apartment\" and the payer \"the owner of the apartment where the fault started\""
    on_violation: "None"
    source: [FR12.8]
  - id: BR13.9
    statement: "A share of a confirmed case is the recorded one"
    category: calculation
    applies_to: [Charge]
    trigger: "A share question without a typed price"
    logic: "If a decided or closed shared case of this resident fits the place, and the fault if one is named, show the recorded charge of their apartment, also when it was changed by hand. One line for each such case, at most 5"
    on_violation: "Continue with BR13.10"
    source: [FR12.10]
  - id: BR13.10
    statement: "A possible share needs exactly one rule in force"
    category: policy
    applies_to: [Rule]
    trigger: "A share question that BR13.9 does not answer"
    logic: "With place and fault: look up the rule for today as for a report. With a place only, and no fault or work named: use the rule only if exactly one active rule in force exists for the place. For the lift: routine means the routine rule; outside the contract means the rule for such repairs, and the answer adds \"if the contract does not cover the repair\"; unclear is refused. Rules that disagree, a draft and a rule in review are never used"
    on_violation: "The refusal"
    source: [FR12.9]
  - id: BR13.11
    statement: "The program reads the price"
    category: calculation
    applies_to: [Question]
    trigger: "A share question"
    logic: "The model only copies the price. The copied words must stand in the text as whole numbers. Without \"₪\", \"NIS\", \"ILS\", \"shekel\" or \"shekels\" the rest must be a price as in BR9.1: 4400, 4,400 or 4400.50. Numbers after \"apartment\" (up to 2 digits), \"case\" (up to 9), \"clause\" or \"version\" are not prices. If the number after \"case\" could be an amount and another amount is there, refuse. A number together with words for a part, a period or a change, such as per, each, every, a month, VAT, plus or half: refuse. Any other number the model did not copy, two different prices, 4k, 4.400, zero, a minus or another currency: refuse"
    on_violation: "The refusal"
    source: [FR12.9]
  - id: BR13.12
    statement: "A possible share is calculated like a real one"
    category: calculation
    applies_to: [Question]
    trigger: "A rule and a price"
    logic: "Shared: divide as in BR9.2 and BR9.3, show only the own apartment's share, the clause and \"not decided\". Exempt: ₪0 and the reason of the rule. Covered: no share is charged. Private: the owner of the apartment where the fault started pays, and no share is charged to the others. Without a price: the own floor area and the total of the apartments that take part, for example \"70 of 880 m²\". No other apartment's number is shown. Every answer names the place and the fault of the rule that was used"
    on_violation: "None"
    source: [FR12.9, FR12.11]
  - id: BR13.13
    statement: "A question about another apartment is refused"
    category: authorization
    applies_to: [Question]
    trigger: "A question about own reports or a share"
    logic: "If the text names another apartment's number, refuse, unless it is the place of the fault. A document question may name one, because the answer holds only the clause"
    on_violation: "The refusal"
    source: [FR12.12]
  - id: BR13.14
    statement: "A question changes no case, rule, price or charge"
    category: constraint
    applies_to: [Question]
    trigger: "Any question"
    logic: "QuestionDesk only reads cases, rules and charges. It writes only its Question and the message to the writer"
    on_violation: "None"
    source: [FR12.13]
  - id: BR13.15
    replaces: BR10.7
    statement: "Residents get only allowed texts without approval"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "Any message to a resident"
    logic: "Allowed: the texts of BR10.7, the two-button text, answers, the refusal and the limit text. Everything else needs an approval"
    on_violation: "The message is not sent; a failure is logged"
    source: [FR10.2]
  - id: BR13.16
    statement: "Each question gets one reply, to the account that asked"
    category: constraint
    applies_to: [OutgoingMessage]
    trigger: "An answer is ready"
    logic: "The key of the reply is made from the message key. A repeat or a restart finds it and prepares no second one. Before it is saved, check that the account is still signed in. If not, prepare no message, give the Question the result refused, and set the text to done and empty it"
    on_violation: "None"
    source: [FR12.12]
  - id: BR13.17
    statement: "An answer has a time limit"
    category: policy
    applies_to: [Question]
    trigger: "A question"
    logic: "Sorting: 9 seconds for the first try, 14 for both. Search: 3 seconds. Picking a clause: 7 seconds for the first try, 10 for both. A used-up credit, a refused key and Gemini's used-up limit are not tried again; OpenAI's limit is tried once more, because it can be over in seconds"
    on_violation: "The refusal, or BR12.9 while sorting"
    source: [FR12.5]
  - id: BR13.18
    statement: "Each question is logged without its text"
    category: policy
    applies_to: [Question]
    trigger: "A question has its result"
    logic: "One log line with the kind and the result. No text, price, answer, name, account or apartment"
    on_violation: "None"
    source: [NFR31]
  # 14. Document search
  - id: BR13.19
    statement: "The provider of the everyday model is a setting"
    category: policy
    applies_to: [IncomingText, Question]
    trigger: "The service starts, and every task for the model"
    logic: "OpenAI with `gpt-6-luna` is the default; Gemini is the way back. Only the key of the chosen provider is needed. Instructions, lists of values, time limits and checks are the same for both. OpenAI is asked not to store the request. The program never changes the provider by itself"
    on_violation: "An unknown provider or a missing key stops the start and names the setting"
    source: [FR16.10, NFR25]
  - id: BR13.20
    statement: "The committee head hears why the model cannot be used"
    category: policy
    applies_to: [OutgoingMessage]
    trigger: "The provider refuses a call because of the credit, the limit or the key"
    logic: "One message with the cause, at most once in 24 hours for the same cause while it lasts, and again if it worked in between. A message that was not delivered yet still arrives, and until then no new one is made. OpenAI's limit counts only if the second try is refused too. A slow or unreachable model gives no message. The texts are handled as in BR12.9 and BR13.7"
    on_violation: "None"
    source: [FR12.15]
  - id: BR14.1
    statement: "The index holds clauses and nothing else"
    category: constraint
    applies_to: [IndexEntry]
    trigger: "The index is built"
    logic: "One entry for each clause of a latest document version, from its document title and text. The model for it runs on this PC. No report, name, address or case is put in"
    on_violation: "None"
    source: [FR11.1]
  - id: BR14.2
    statement: "A search never returns an old clause"
    category: validation
    applies_to: [IndexEntry, Clause]
    trigger: "Every hit"
    logic: "Ask BuildingRecords whether the clause is still in the latest version and its text is unchanged. If not, leave it out and build the index again"
    on_violation: "The hit is left out"
    source: [FR11.2]
  - id: BR14.3
    statement: "The index is built whole and then exchanged"
    category: policy
    applies_to: [IndexEntry]
    trigger: "The start, or a clause was added, changed or removed"
    logic: "Build a new list and put it in place of the old one in one step. The same documents give the same entries. If it fails, the timer tries again; an old list may be used only for clauses that pass BR14.2"
    on_violation: "None"
    source: [FR11.3]
  - id: BR14.4
    replaces: BR7.7
    statement: "A search returns the 8 nearest clauses"
    category: policy
    applies_to: [IndexEntry]
    trigger: "A search"
    logic: "Compare the text with every entry and return the 8 nearest, or fewer if there are fewer. There is no lowest score, because nearness alone proves nothing. For a payer the search text is made from the names of place and fault, never from the resident's words"
    on_violation: "None"
    source: [FR11.4]
  - id: BR14.5
    statement: "Ended and only proposed clauses never suggest who pays"
    category: policy
    applies_to: [Clause]
    trigger: "A search for a payer"
    logic: "Remove clauses of documents that ended before the day of the report, and clauses named as only proposed, before taking the nearest 8"
    on_violation: "None"
    source: [FR11.5]
  - id: BR14.6
    statement: "Without the search, only document answers and suggestions stop"
    category: policy
    applies_to: [IndexEntry]
    trigger: "Ollama does not answer in 3 seconds, or there is no index"
    logic: "A document question gets the refusal, and a fault without a rule is unclear. Reports, rules, approvals, splits, own reports and shares go on. FairShare also starts without Ollama"
    on_violation: "The refusal, or unclear"
    source: [FR11.6]
  # 15. Experiment
  - id: BR15.1
    statement: "The 20 reports have three groups"
    category: constraint
    applies_to: [TestReport]
    trigger: "The files are loaded"
    logic: "12 have an active rule; 5 have a clause that decides but no active rule; 3 have neither. The program checks the groups against the rules. Place and fault are fixed in the file"
    on_violation: "The experiment does not start"
    source: [FR16.1, FR16.7]
  - id: BR15.2
    statement: "The invented clauses change no earlier result"
    category: constraint
    applies_to: [Clause]
    trigger: "The document \"House rules\" is added"
    logic: "It is a new document with five clauses: garden lights, cracks in the stairwell walls, an apartment's own front door, pests inside an apartment, and a blocked garden drain. None has a rule. All tests of the first release still pass"
    on_violation: "A failing test stops the change"
    source: [FR16.2]
  - id: BR15.3
    statement: "Anton decides the answers before any model sees the reports"
    category: policy
    applies_to: [ExpectedAnswer]
    trigger: "Every start of the experiment"
    logic: "All 20 answers must exist. The first start saves the day, the model names and a fingerprint of the reports, clauses, answers, rules, instructions and search settings. If any of them differs later, do not start; this also counts for the first starts with other OpenAI models. The answer sheet shows Anton the reports and the clauses, but no proposal for the answer"
    on_violation: "The experiment does not start"
    source: [FR16.3]
  - id: BR15.4
    statement: "There are four runs"
    category: policy
    applies_to: [RunResult]
    trigger: "The experiment"
    logic: "1: rules only. 2: the local model for all 20. 3: the OpenAI model for all 20. 4: rules first, and the OpenAI model only for the 8 without an active rule"
    on_violation: "None"
    source: [FR16.4, FR16.5]
  - id: BR15.5
    statement: "Every model gets the same input"
    category: policy
    applies_to: [RunResult]
    trigger: "A model is asked"
    logic: "Search once for each report, save the found clauses in a file, and use them in every run, also after a restart. Send place, fault and these clauses with the instructions the bot uses for its payer suggestions. No model gets the report text, the group, the rules or the right answer"
    on_violation: "None"
    source: [FR16.5, FR16.7]
  - id: BR15.6
    statement: "Payer and clause must both be right"
    category: calculation
    applies_to: [RunResult]
    trigger: "An answer"
    logic: "Correct if payer and clause are the expected ones. For \"unclear\" no clause is needed. A quote that fails the check and an answer that cannot be read count as \"unclear\"; both are also shown separately"
    on_violation: "None"
    source: [FR16.6]
  - id: BR15.7
    statement: "An outage is repeated, not scored"
    category: policy
    applies_to: [RunResult]
    trigger: "A call fails"
    logic: "Try up to 3 times. If it still fails, end the run without a score; the runs that finished stay valid. Only a run without a score can be started again, from its beginning; a finished run is never repeated. An experiment with another model is a new one with its own files, and both are reported. The 20 texts are not used in any trial before"
    on_violation: "The run gets no score"
    source: [FR16.8]
  - id: BR15.8
    statement: "The experiment stops at $2"
    category: constraint
    applies_to: [RunResult]
    trigger: "Before each OpenAI call"
    logic: "Add the cost from the used tokens and the prices in the settings, over all starts. Stop if the next call could pass $2. The account itself is prepaid with $5"
    on_violation: "The experiment stops"
    source: [FR16.10]
  - id: BR15.9
    statement: "The results show the real score"
    category: policy
    applies_to: [RunResult]
    trigger: "The runs are finished"
    logic: "A table with all 80 answers: run, report, group, exact model, expected and given payer and clause, quote check, reason for unclear, whether the search found the right clause, correct, seconds and tokens. Then the four scores, also by group, and the target of 16 for run 4, reached or not. State that the score is for this OpenAI model, which the bot also uses every day, and for no other model. Name the page that says how the right answers were made"
    on_violation: "None"
    source: [FR16.8, FR16.9]
  - id: BR15.10
    statement: "Only the service and the experiment get the OpenAI key"
    category: authorization
    applies_to: [RunResult]
    trigger: "The programs start"
    logic: "The key is given only to the service of the bot and to the container of the experiment. It appears in no log, result, health answer or error text. The model name is a setting; now `gpt-6-luna` [Q2]"
    on_violation: "A program that needs the key does not start without it"
    source: [FR16.10]
  - id: BR15.11
    statement: "The experiment cannot reach the building's data"
    category: authorization
    applies_to: [RunResult]
    trigger: "The experiment starts"
    logic: "It loads documents, rules and apartments from the project files into memory. It gets no access to NocoDB, the private store, Telegram or n8n"
    on_violation: "None"
    source: [FR16.10]
  # 16. Copies and data
  - id: BR16.1
    statement: "The main folder cannot change the demo copy"
    category: constraint
    applies_to: []
    trigger: "Any script or start in the main folder"
    logic: "The copy \"demo\" is refused with a text that names the way to the demo's own folder. Without a named copy a script uses the test copy. New images and containers have names of their own. A direct `docker compose` call with the demo's project name cannot be blocked; the guide forbids it. This is built and tested before any other code of U3"
    on_violation: "The script stops and changes nothing"
    source: [NFR33]
  - id: BR16.2
    statement: "The new test copy takes over from the present one"
    category: policy
    applies_to: []
    trigger: "U3 is ready for the first test"
    logic: "Back up the present test copy with its own version of the program, without building or restarting it; stop it and keep its data (workflow 28). Restore the backup into the new, empty copy, and load the new document. Both use the same bot and address, so they never run together"
    on_violation: "If the restore fails, start the present copy again"
    source: [NFR33]
  - id: BR16.3
    statement: "Tables that are newer than a backup start empty"
    category: validation
    applies_to: [IncomingText, Question]
    trigger: "A backup is restored"
    logic: "IncomingText and Question may be missing and count as 0 records. Any other missing table, or a wrong number of records, is refused"
    on_violation: "Nothing is restored"
    source: [NFR28]
  - id: BR16.4
    statement: "\"Unchanged since\" counts only new states"
    category: calculation
    applies_to: [Case, CaseEvent]
    trigger: "Another part asks since when a case waits"
    logic: "The time of the last history line that set a state: reported for the first report, corrected, approved, confirmed, closed, rejected, joined for the case that joined. A shown, cancelled or changed price, a new proposal in the same state, and a report that joins do not count"
    on_violation: "None"
    source: [FR15.1]
```

## Summary

| Rule | Statement | Source |
|---|---|---|
| BR12.1 | Texts are understood in a fixed order | FR12.2, FR8.11 |
| BR12.2 | A new text is saved before an AI model sees it | FR12.15 |
| BR12.3 | One reading decides what a text is | FR12.2, FR4.8 |
| BR12.4 | A reading counts only with values from the lists and words from the text | FR12.2 |
| BR12.5 | An unsure text gets two buttons | FR12.3 |
| BR12.6 | Only the writer can press, and the first press counts | FR12.3 |
| BR12.7 | After 30 minutes the text goes to the committee head | FR12.3 |
| BR12.8 | A text that is neither becomes an unclear report | FR12.3, FR4.8 |
| BR12.9 | Without the model no text is lost | FR12.15 |
| BR12.10 | A text that arrives while a place is awaited is read like any other | FR12.2, FR4.8 |
| BR12.11 | Work on a text is tried at most three times | FR12.15 |
| BR12.12 | A finished text is emptied | FR12.13 |
| BR13.1 | The resident comes from the sign-in only | FR12.1, FR12.12 |
| BR13.2 | 10 questions in 60 minutes and 30 in 24 hours | FR12.14 |
| BR13.3 | There are three kinds of answer | FR12.1 |
| BR13.4 | A document answer needs a clause that was offered and words that are in it | FR12.4, FR12.5, FR11.4 |
| BR13.5 | A document answer shows the whole stored clause and fixed words | FR12.4, FR12.7 |
| BR13.6 | Ended and only proposed clauses say so | FR12.6 |
| BR13.7 | The refusal is always the same | FR12.5 |
| BR13.8 | Own reports are answered from saved data | FR12.8 |
| BR13.9 | A share of a confirmed case is the recorded one | FR12.10 |
| BR13.10 | A possible share needs exactly one rule in force | FR12.9 |
| BR13.11 | The program reads the price | FR12.9 |
| BR13.12 | A possible share is calculated like a real one | FR12.9, FR12.11 |
| BR13.13 | A question about another apartment is refused | FR12.12 |
| BR13.14 | A question changes no case, rule, price or charge | FR12.13 |
| BR13.15 | Residents get only allowed texts without approval | FR10.2 |
| BR13.16 | Each question gets one reply, to the account that asked | FR12.12 |
| BR13.17 | An answer has a time limit | FR12.5 |
| BR13.18 | Each question is logged without its text | NFR31 |
| BR13.19 | The provider of the everyday model is a setting | FR16.10, NFR25 |
| BR13.20 | The committee head hears why the model cannot be used | FR12.15 |
| BR14.1 | The index holds clauses and nothing else | FR11.1 |
| BR14.2 | A search never returns an old clause | FR11.2 |
| BR14.3 | The index is built whole and then exchanged | FR11.3 |
| BR14.4 | A search returns the 8 nearest clauses | FR11.4 |
| BR14.5 | Ended and only proposed clauses never suggest who pays | FR11.5 |
| BR14.6 | Without the search, only document answers and suggestions stop | FR11.6 |
| BR15.1 | The 20 reports have three groups | FR16.1, FR16.7 |
| BR15.2 | The invented clauses change no earlier result | FR16.2 |
| BR15.3 | Anton decides the answers before any model sees the reports | FR16.3 |
| BR15.4 | There are four runs | FR16.4, FR16.5 |
| BR15.5 | Every model gets the same input | FR16.5, FR16.7 |
| BR15.6 | Payer and clause must both be right | FR16.6 |
| BR15.7 | An outage is repeated, not scored | FR16.8 |
| BR15.8 | The experiment stops at $2 | FR16.10 |
| BR15.9 | The results show the real score | FR16.8, FR16.9 |
| BR15.10 | Only the service and the experiment get the OpenAI key | FR16.10, NFR24 |
| BR15.11 | The experiment cannot reach the building's data | FR16.10 |
| BR16.1 | The main folder cannot change the demo copy | NFR33 |
| BR16.2 | The new test copy takes over from the present one | NFR33 |
| BR16.3 | Tables that are newer than a backup start empty | NFR28 |
| BR16.4 | "Unchanged since" counts only new states | FR15.1 |

BR16.4 is used by U4 and U5; U3 builds it so that both can start.
