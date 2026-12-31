# Architecture Decisions: FairShare full version

These decisions explain the design in `components.md` and follow `requirements.md`. `[Q1]`, `[Q2]` and `[Summary]` are Anton's answers in `domain-design-questions.md`. ADR-001 to ADR-009 are in the first release's `decisions.md` and stay valid. Numbering continues from there.

## ADR-010: Add five small parts to the bot

- **Context:** Questions, search, notices, the reminder and the page's data are new. CaseManager is already the largest part.
- **Decision:** Each gets its own part. They may call CaseManager, and it never calls them. The closing message stays in CaseManager.
- **Consequences:** Good: each can be built, tested and left out on its own. Security: answers and the page can only read cases. Bad: more parts to connect and explain.
- **Alternatives Rejected:** **Everything in CaseManager:** fewer parts, but harder to test. **Notices, closing message and reminder in one part:** they start differently, and the closing message must match the case exactly.

## ADR-011: The program answers questions in fixed steps

- **Context:** Answers go out without approval. `docs/technical-environment.md` names tool calling, where the AI chooses its own steps.
- **Decision:** The AI names one of three kinds of question; the program does the rest. [Q1]
- **Consequences:** Good: easy to test, with few Gemini calls. Security: the AI cannot ask for another resident's data, because it cannot ask for anything. Bad: a new kind of question needs new code, and it departs from the proposal, which the presentation should mention.
- **Alternatives Rejected:** **An AI agent with read-only tools:** more flexible, but more calls and easier to mislead. It can be reconsidered if the lecturer's rules ask for it.

## ADR-012: Pick a clause by number, check copied words, show the whole clause

- **Context:** Only a checked quote may go out (FR12.4). Part of a clause can mislead, for example without "It was proposed that".
- **Decision:** One call sorts and reads a text. Only a question about documents needs a second call: the AI gets the clauses found, picks one by its number and copies words from it. The program checks the words and shows the whole stored clause.
- **Consequences:** Good: the text is always exact, and an invented quote is noticed. Security: no words of the AI reach a resident. Bad: a real clause that does not answer the question is not noticed, so known cases are tested.
- **Alternatives Rejected:** **Number only:** nothing shows that the AI read the clause. **Copied text only:** could leave out the important half. **One call with all clauses:** cheaper, but without the document search that FR11.4 asks for.

## ADR-013: Rebuild the search index in memory at every start

- **Context:** There are about 20 to 30 clauses in the latest versions. An old version must never appear.
- **Decision:** DocumentSearch keeps the index only in memory and asks BuildingRecords about every hit. [Summary]
- **Consequences:** Good: nothing to back up, clean or upgrade. Security: the index holds only invented documents. Bad: Ollama must run at the start. If it does not, FairShare starts anyway and tries again.
- **Alternatives Rejected:** **Saved in the private store:** survives a restart, but can become outdated, and every question needs Ollama anyway. **A vector database:** made for far more data, and one more service to run.

## ADR-014: Reach Ollama only from this PC

- **Context:** The service runs in Docker and Ollama on Windows, where it can use the graphics card. Ollama has no sign-in.
- **Decision:** Ollama keeps listening only on this PC. The service reaches it through Docker's name for the PC. This worked in a test on 30 December.
- **Consequences:** Good: nothing to set in the firewall. Security: other devices cannot connect. Other containers on this PC could, including the shared n8n, so no flow may call Ollama. Bad: it depends on how Docker Desktop works.
- **Alternatives Rejected:** **Ollama open to the network with a firewall rule:** one mistake exposes it. **Ollama in Docker:** probably cannot use the AMD card on Windows.

## ADR-015: Save a text privately before sorting it

- **Context:** A crash or an AI failure must not lose a fault, and a question is not a report.
- **Decision:** ConversationRouter saves each new text as an IncomingText in the private store. A fault becomes a Report. So does a text that is neither a question nor a fault, or an unsure text without a press for 30 minutes; the committee head gets these as "unclear". A question never becomes a Report. The text is emptied once it is handled. [Summary]
- **Consequences:** Good: no fault is lost, and pressing Fault needs no second AI call. Security: questions never appear in NocoDB. Bad: one more step to complete after a crash.
- **Alternatives Rejected:** **Save every text as a report:** no new table, but questions would sit among the reports. **Sort first, save later:** a crash could lose a fault.

## ADR-016: New data in new tables only

- **Context:** The service refuses to start when a stored table has other columns than expected. The present test data should be kept.
- **Decision:** All new data goes into new tables in the private store. The time since a case's state last changed is taken from the case history. The new version starts in a new test copy, restored from a backup. The restore is changed to accept a backup without the new tables and to start them empty. [Summary]
- **Consequences:** Good: existing tables stay as they are, and the old copy is the way back. Security: new private data stays out of NocoDB. Bad: the restore needs a small change and a test with a real old backup; the Google sign-in must be repeated for the new copy, and two test copies cannot use the same bot at the same time.
- **Alternatives Rejected:** **New columns in existing tables:** neater, but needs an upgrade step that does not exist. **Start with empty data:** simpler, but loses the test history.

## ADR-017: Timers and one-time messages in the service

- **Context:** The reminder, closing messages and notices must survive a restart and not be prepared twice.
- **Decision:** The service checks on the existing one-minute timer. It saves what is due before it sends: a ReminderDay, a ClosingNotice, or a notice with its fixed list of recipients.
- **Consequences:** Good: no existing flow in n8n changes, and a late start is caught up. Security: a notice goes only to the residents who were signed in when Send was pressed. Bad: the reminder can be up to a minute late.
- **Alternatives Rejected:** **A 09:00 schedule in n8n:** does not catch up after the PC was off. **Windows Task Scheduler:** one more part to install.

## ADR-018: Send again when a delivery is uncertain

- **Context:** NFR28 asks for no second copy. When Telegram accepts a message but the reply is lost, nobody can tell whether it arrived.
- **Decision:** As in ADR-006, it is sent again. NFR28 therefore means that no message is prepared twice; in rare cases one can still arrive twice. [Summary]
- **Consequences:** Good: nobody misses a notice. Security: no effect. Bad: a rare second copy, listed as a known limit.
- **Alternatives Rejected:** **Never send again:** no second copy, but somebody could miss a notice about their home.

## ADR-019: Page data through n8n with its own key

- **Context:** The page runs in the cloud, and the data stays on this PC. `docs/technical-environment.md` asks for a server check, a key and an admin check in n8n.
- **Decision:** The page's server checks the sign-in, then calls one new flow with a page key and the ID of the signed-in user. The flow checks the key, compares the ID with the one allowed admin, and asks PageData, which has a key of its own. How the ID is set up is settled with the other page details by about 5 January.
- **Consequences:** Good: one copy of the data, always current. Security: this is the first new public way to the data, so it is small, read-only and without names or report texts; whoever has the page key could also send the admin's ID, so a leaked key would still allow reading. Bad: the page shows an error when the PC is off.
- **Alternatives Rejected:** **Copy the data to Lovable:** works when the PC is off, but makes a second, older copy in the cloud. **Open the service to the internet:** exposes every call.

## ADR-020: Keep the experiment outside the bot

- **Context:** The experiment needs OpenAI, and the bot must have no access to its key (FR16.10). It should test the same instructions and search as the bot.
- **Decision:** Experiment is a separate program in the same repository. It runs in its own container and uses AiAssistant, DocumentSearch and BuildingRecords, with the building data loaded from files into memory. AiAssistant separates the instructions from the model. The local model is `gemma4:e4b`. [Q2]
- **Consequences:** Good: it measures the real code, and cannot touch cases. Security: the key is given only to this program, it opens none of the bot's stored data, and only invented data is sent. Bad: the Gemini code must be split before the experiment can start.
- **Alternatives Rejected:** **Inside the bot:** reuses everything, but the bot would hold the key. **A separate notebook:** quick, but would test other code.

## ADR-021: gpt-6-luna is the everyday model

- **Context:** The bot used the free Gemini. On 30 December 2026 Anton decided to use `gpt-6-luna` every day, although this costs money. It has no free daily limit, and the experiment then tests the model that the bot really uses. This replaces the part of ADR-020 that keeps the key away from the bot.
- **Decision:** The provider is a setting: OpenAI by default, Gemini as the way back. The tasks, their instructions and the checks of the answers are the same for both. There is no automatic change between them. If credit, limit or key is the cause of a failure, the committee head gets one message a day. The experiment stays a separate program (ADR-020).
- **Consequences:** Good: the experiment now measures the model that the bot uses, and there is no free daily limit to watch. Security: the service holds one more key, in a git-ignored file; answers are checked as before; OpenAI may keep texts for up to 30 days, so only invented data is sent. Bad: everyday use costs money, shares its credit with the experiment, and stops reading texts when the credit is used up.
- **Alternatives Rejected:** **Stay with Gemini:** free, but its daily limit is unknown. **Compare both first:** Anton chose to have no comparison, so nothing here says that one model is better than the other. **Change to Gemini automatically:** hides the problem and makes answers differ without a visible reason.

## Changes made after the review

The review of 30 December raised nine points (R-01 to R-09). A fix for each was presented to Anton together with the design, and Anton answered "Approve". All nine fixes are included above and in `components.md`: R-01 in ADR-016, R-03 in ADR-020, R-04 in ADR-015, R-07 in ADR-019, and R-02, R-05, R-06, R-08 and R-09 in the descriptions of the components. The decision log lists the points as "Accepted risk", because the approval was recorded without naming the fixes. They are fixed, and none is left open.
