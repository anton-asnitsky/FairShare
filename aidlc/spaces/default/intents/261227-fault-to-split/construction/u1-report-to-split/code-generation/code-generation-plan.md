# Code plan: U1, from report to split

## Summary

- Builds: the Python service, its n8n flows, the invented building data and the setup for piece 1, from a fault report to ten confirmed charges
- Touches: new folders `fairshare/`, `tests/`, `flows/`, `scripts/`, `.github/workflows/`; new files `compose.yaml`, `compose.test.yaml`, `Dockerfile`, `pyproject.toml`, `.dockerignore`, `.env.example`, `docs/running-fairshare.md`; adds two lines to `.gitignore`
- Tests: about 95 Python tests (unit, storage, crash and end-to-end) and about 15 for the flows, all without real accounts or AI calls
- Adds: 5 data elements no requirement asks for by name: `HandledMessage.action`, `HandledMessage.targetNumber`, `Report.answerAttempts`, table `ServiceInfo`, n8n table `fairshare_log`; see Assumptions

## What is built with what

| Part | Choice | Why |
|---|---|---|
| Service | Python 3.14, FastAPI, uvicorn with one worker | Checks the agreed fields; one process means one writer (BR11.3, BR11.9) |
| Calls to NocoDB and Gemini | httpx | One library; no hidden retries that would break BR4.7 |
| Private store | SQLite, in a Docker volume | Built into Python; survives a restart |
| Tables | NocoDB 2026.12.0, own container for FairShare | The version that was tested |
| Tests | pytest, pytest-cov, ruff; `node --test` for the flow code | Few tools; both run in Docker and on GitHub |
| Flows | Built by a script into n8n files that hold no secrets | The same source gives the demo set and the test set |

Versions are pinned. The service is reachable only from this PC (`127.0.0.1`), on a port that is free. The bot tokens stay in n8n; the service does not need them.

## Decisions that complete the design

The design passed its second review with four open points. The specialists found some more. The build follows these decisions, and the tests check them.

| Point | Decision |
|---|---|
| **A stop in the middle of a price button** (R-13) | The press is saved with its action and its proposal or split number. A repeat of an unfinished press skips the "no longer active" check and does every missing step, including the history line and the message. The timer does the same for a press that nobody repeats |
| **A more exact name for the same fault** (R-14) | "Leak" followed by "burst pipe" or "blocked drain" is the same fault. The more exact one is used, and no second case opens |
| **Two identical answers at once** (R-15) | The checks "being worked on" and "already complete" also apply to answers. A saved judgement is looked up again after the model call. After three attempts the answer counts as unreadable |
| **An answer that was not saved** (R-16) | Its key is finished as "done" only if the answer is on the report, otherwise as "not saved" |
| Cancel | Always saves "price cancelled" once for each press, both for the price question and for the shown shares |
| Second copy of the service on the same data | Refused by a lock on the private store and an owner mark in the tables |
| Gemini says "too many requests" | Counts as a used-up limit, so there is no second try |
| Reading old reports after a start | The service accepts calls first. The timer reads one waiting report each time |
| Time of a button press | Telegram sends none, so the time of arrival is used |
| Two deliveries at the same time | While a message to a chat is on its way, later ones for that chat wait |
| Health check | Its own n8n flow each minute, so a slow timer cannot delay it |
| Words in a report that look like formatting | Shown as plain text; link previews are off |

## Files

| Path | Content |
|---|---|
| `fairshare/model.py` | Records and fixed lists |
| `fairshare/cost_splitter.py` | CostSplitter |
| `fairshare/record_store/` | RecordStore: interface, memory copy for tests, NocoDB, private store, backup and restore |
| `fairshare/building_records.py`, `fairshare/data/` | BuildingRecords; the invented building, documents, clauses, rules and residents |
| `fairshare/identity.py` | Identity: links and the committee head check |
| `fairshare/outbox.py`, `fairshare/texts.py` | Outbox and all fixed texts |
| `fairshare/ai_assistant.py` | AiAssistant |
| `fairshare/case_manager/` | CaseManager: reading, decisions, prices, recovery |
| `fairshare/conversation_router.py` | ConversationRouter |
| `fairshare/api.py`, `settings.py`, `clock.py`, `load.py` | E1 to E7, settings, time, loading |
| `flows/src/`, `flows/build.mjs`, `flows/u1/` | MessageFlows: source, build script, finished n8n files |
| `tests/u1/`, `flows/tests/u1/` | Tests |
| `scripts/` | Set up, start, load, back up, restore, leak check |

## Steps

The tests of a layer follow directly after it, as the Testing Contract says. Requirements stand in for user stories, which this project does not have.

- [x] **Step 1: Project skeleton.** `pyproject.toml`, `Dockerfile`, `.dockerignore`, `compose.yaml`, `.env.example` (names only), `settings.py` that names a missing setting without its value. `private/` and `backups/` are added to `.gitignore`. (NFR13, BR11.9)
- [x] **Step 2: Test runner.** `compose.test.yaml` with a throwaway NocoDB, pytest settings with the 80% floor, ruff, and one first test that runs. (NFR17)
- [x] **Step 3: Records and tables.** `model.py` with the 17 entities and the lists exactly as in `entities.md`, including the columns that only U2 fills, plus `HandledMessage.action`, `HandledMessage.targetNumber`, `Report.answerAttempts` and the table `ServiceInfo` (`infoKey`, `ownerId`, `schemaVersion`). Creation of the NocoDB tables and the SQLite tables; the start is refused if a table does not match. (FR1.1, FR2.1, NFR8, NFR9, NFR14, BR11.9)
- [x] **Step 4: Tests for step 3.** Every column type survives saving and reading, including empty text, 0, no value, times and lists.
- [x] **Step 5: Storage.** The common interface, the memory copy, NocoDB and SQLite. A record is written once under its key; an unknown result is looked up before writing again; lists are read to the last page. Backup and restore of both stores. (BR11.3, BR11.9, BR11.10, NFR8, NFR11)
- [x] **Step 6: Tests for step 5.** The same tests run against memory, SQLite and a real NocoDB. Backup into an empty copy; refusal of a copy that is not empty.
- [x] **Step 7: Money, building, people.** CostSplitter with exact whole agorot; the price format; the invented data with clause texts; loading that can be repeated; rule lookup; links and the committee head check. (FR1.1 to FR1.4, FR2.1 to FR2.5, FR3.4, FR9.1 to FR9.3, NFR2)
- [x] **Step 8: Tests for step 7.** ₪4,400, ₪3,700 without apartments 1 and 2, ₪100, and 1,000 prices with and without exemptions; accepted and refused price formats; all 15 rules; expired, old, draft and conflicting rules; loading twice. (AC1, AC2, AC3, AC4, AC5, AC10)
- [x] **Step 9: Messages and the AI model.** Outbox with its message keys, waiting times and order; all texts; what a resident may see. AiAssistant with fixed answer values, the 20-second limit and the retry rule. (FR4.1, FR4.4, FR4.6, FR4.7, FR8.1, FR8.9, FR10.1 to FR10.5, NFR3, NFR6, NFR10)
- [x] **Step 10: Tests for step 9.** Recorded AI replies, among them unusable, slow and refused ones; instructions inside a report; no other share, name or apartment number in a resident's message. (AC5, AC14)
- [x] **Step 11: Cases and conversation.** Workflows 3 to 9 with the decisions above: reports, the question about the place, proposal, approve, reject, price, shares, confirm, close, order of texts, repeated messages, and finishing open work. (FR4.2, FR4.3, FR4.8, FR7.1 to FR7.6, FR8.2 to FR8.13, FR9.4, FR9.6, FR9.7, NFR8, NFR9, NFR14)
- [x] **Step 12: Tests for step 11.** Every scenario in the design's table. The service is stopped after every single save and must reach the same end result. Two identical requests at once plus a repeat, 20 rounds. A second account presses every button. (AC1, AC2, AC4, AC5, AC6, AC10, AC14, AC15)
- [x] **Step 13: Calls E1 to E7.** The fields and values fixed in the design, the secret check before anything else, logs without personal details, start and lock. (NFR1, NFR4, NFR5, NFR10, NFR15)
- [x] **Step 14: Tests for step 13.** Missing, wrong and unset secret; one full path from report to charges over HTTP with a real NocoDB, with one hard stop of the container; a search of all logs for secrets, account numbers and message texts. (AC1, AC11 in part)
- [x] **Step 15: n8n flows.** Four flows: Messages, Deliver, Timer, Health. The emergency check, the safety message and alert, one retry and then the "not saved" message, buttons, delivery results, the outage notice, and the small log table `fairshare_log` (`loggedAt`, `step`, `reason`). Saving of run contents is switched off. (FR4.5, FR5.1 to FR5.5, NFR1, NFR5, NFR10, NFR15)
- [x] **Step 16: Tests for step 15.** They run the code inside the finished n8n files: emergency words and exceptions, captions, group chats, hidden digits and addresses, every answer of the service, three failed health checks. No finished file holds a credential, an account number or a webhook number. (AC13, NFR4)
- [x] **Step 17: Setup and automatic checks.** Scripts to set up, start, load, back up and restore, safe to run twice. Setup adds only missing generated values to the private `.env` and shows none. GitHub runs all tests, the coverage floor and a secret scan for each pull request. (NFR4, NFR11, NFR13, NFR17)
- [x] **Step 18: Notes and trace.** `docs/running-fairshare.md`: start, load, import the flows, demo steps, backup, and what to do when something is down. A check that every rule and requirement of U1 has code and a test.

## What the build does not do

- It does not touch the running n8n, the bots, or containers of other projects, and it makes no real AI call.
- It does not change `README.md` or the other documents in `docs/`.
- It does not commit or push. That needs Anton's separate yes.

After the build, these can only be checked live, with Anton: n8n reaching the service, both bots with real messages and buttons, real AI replies and speed (NFR12), and that n8n keeps no message contents. The first to try is whether n8n reaches the service, because n8n shares the network of another container. Anton imports and switches on the flows; the notes from step 18 list each click.

## Risks

| Risk | What the plan does |
|---|---|
| n8n cannot reach the service | Tried first in the live test, before the flows are imported. If it fails, Anton is asked before anything in n8n changes |
| n8n stops in the middle of a message | That text is lost, even an emergency, because n8n has already confirmed it to Telegram. This belongs to the accepted limit "PC, n8n or Telegram down", and is written in the notes |
| NocoDB changes or loses a value type | Step 4 tests every type against the real NocoDB |
| The build takes longer than 30 December | Fallback 1 January. Nothing is cut without Anton |

## Assumptions

- `HandledMessage.action` (step 3): which button was pressed. Without it, a stopped press cannot be finished (NFR9, review point R-13).
- `HandledMessage.targetNumber` (step 3): the proposal or split number of that button, for the same reason.
- `Report.answerAttempts` (step 3): how often reading an answer was tried, so that it ends after three attempts (review point R-15).
- `ServiceInfo` (step 3): one line in the tables that says which copy of the service owns the data and which table version it has. BR11.9 asks for one writer but names no place for the mark.
- `fairshare_log` (step 15): a table in n8n with time, step and reason only. n8n keeps no run history for these flows, so failures would otherwise leave no trace (BR11.6). It is created by hand in the shared n8n and touches nothing else there.
- "Urgent" means that water is running, or that people could get hurt. No document defines it. It is only shown to the committee head and decides nothing.
- The names of the residents, the clause texts and the reasons of the rules are written during the build. All are invented.

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "mvp",
  "test_strategy": "standard",
  "project_type": "greenfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    }
  ],
  "obligations": {
    "strategy": "standard",
    "strategy_volume": [
      "Five to eight tests per component.",
      "Unit tests plus integration tests for key boundaries.",
      "Add E2E, performance, or security tests when requirements demand them."
    ],
    "scope_floor": [
      "Meet an 80% line-coverage floor.",
      "Run the selected tests in CI before merge."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
    "runner_step": "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - implement.",
      "Data model / database behavior - write and run its tests after implementation.",
      "Repository / data access - implement.",
      "Repository / data access - write and run its tests after implementation.",
      "Business logic - implement.",
      "Business logic - write and run its tests after implementation.",
      "API / endpoint - implement.",
      "API / endpoint - write and run its tests after implementation.",
      "Frontend behavior - implement.",
      "Frontend behavior - write and run its tests after implementation.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:e9fcb92dfa1ec301e3a4dc8f0b82d7a5332642653bfa3566e8dd3dbdf3715359",
  "contract_sha256": "sha256:53394010929c8f075178d322c5f7fe90e71300aa98c8d3417a176fcca73b16da"
}
```
