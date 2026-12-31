## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-30T10:37:42Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/decisions.md > ADR-016 (also components.md > RecordStore behaviour) | The design says an old backup can be restored into the new version. With the present code it cannot. `fairshare/record_store/backup.py` wants every table of the running version inside the backup file. An old backup has no IncomingText, Question, Notice, ReminderDay or ClosingNotice, so restore stops with "This file is not a complete backup". The record counts would also not match. The new test copy depends on this restore. | Say that restore must accept a backup without the new tables and treat them as empty. Add a test that restores a backup of the present version. | New |
| R-02 | Major | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > CaseManager and ConversationRouter behaviour | Nobody reads the answer to "Where is it?". Today CaseManager asks the AI to read it (`case_manager/reading.py`, step JUDGE): does it complete the old report, or is it a new fault? The design says CaseManager no longer asks for a reading. ConversationRouter only sorts "a new text", and a place answer is an awaited value. The design also says a question can arrive while the place is awaited, so the answer must be sorted too. | Name who calls the AI for a place answer and in what order. Say what happens for each result: place, new fault, question, unsure, or AI unavailable. | New |
| R-03 | Major | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > component Experiment (also decisions.md > ADR-020) | The Experiment cannot run as drawn. It uses BuildingRecords, which reads through RecordStore, but RecordStore is not in its list. RecordStore imports `fcntl`, so it does not load on Windows. It also locks the data for one process, so it cannot open the data while the service runs. If it does open the real stores, it can reach real cases, so "cannot touch cases" is not true. | Decide where the Experiment runs and where its clauses and rules come from. For example: load `fairshare/data` files into an in-memory store, with no NocoDB and no private data. State that it runs on Windows or in its own container, and how it reaches Ollama. | New |
| R-04 | Minor | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/decisions.md > ADR-015 (also components.md > ConversationRouter behaviour) | ADR-015 says only a fault becomes a Report. But "neither" texts, and unsure texts with no button press, go to the committee head as "unclear". In the first release that means a Report and a case. The text of an IncomingText is also emptied after use. A developer cannot tell if a case is opened or only a message is sent. | Say which records are made for "neither" and for the 30-minute timeout. | New |
| R-05 | Minor | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > ConversationRouter behaviour | The design does not say in which call the AI sorts the text. It cannot be `/submit`: that call never waits for the AI, and n8n stops it after 8 seconds. It also does not say who finishes a saved IncomingText or an unanswered question after a crash. Today's crash recovery also treats every unfinished button press as a committee head press. | Say that sorting runs in `/continue`. Name who finishes left-over texts and resident button presses, and how often it tries. | New |
| R-06 | Minor | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > component QuestionDesk behaviour | "Over the limit it calls no model" is not true. ConversationRouter already called the AI to sort the text before QuestionDesk checks the limit. So one resident can still use up the free Gemini calls. | Correct the sentence. Either accept this as a known limit or check the limit before sorting, without blocking fault reports. | New |
| R-07 | Minor | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > component MessageFlows behaviour (committee page flow) | The flow "checks that the caller is the admin", but the design does not say what the page server sends or how n8n checks it. With only the page key, n8n cannot know who signed in. | Settle this by 5 January with the other page details, and record it as open now. | New |
| R-08 | Minor | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > component CaseManager behaviour (closing message) | ClosingNotice is saved before the case is closed. After a crash between the two, the case is still open but has a ClosingNotice. "Open work completes cases that have a ClosingNotice" could then send "closed" for an open case. | Say that the message is sent only when the case is closed and has a ClosingNotice. | New |
| R-09 | Minor | aidlc/spaces/default/intents/261230-full-version/inception/domain-design/components.md > component DailyReminder behaviour | "Since when the state is unchanged" comes from the case history. The history also has lines that do not change the state, such as a late joiner or the new notice line. Using the last line would reset the 24 hours. | List which history actions count as a state change. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability (domain-design) | PASS, 0 findings | Every listed FR has a target that exists. It does not check that the target can really do the work. |
| sensor-required-sections (components.md, decisions.md) | PASS | Structure is complete. |
| sensor-upstream-coverage (requirements; both files) | PASS | Requirements are referenced. |
| Own script on the component catalogue | 18 components, depends_on and dependents match, no cycle | No circular dependency. |

No test command was run: this stage has no code.

### Summary

The split into parts is clear and has no cycles. Three gaps should be weighed before approval: the old backup cannot be restored as claimed, nobody reads the "Where is it?" answer, and the Experiment cannot use the data the way it is drawn.
