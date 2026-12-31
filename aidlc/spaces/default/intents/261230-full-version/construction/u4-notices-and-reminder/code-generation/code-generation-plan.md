# Code plan: U4, notices and reminder

## Summary

- Builds: notices to all signed-in residents (AI draft, own text, preview, Send, summary), the closing message, and the daily reminder at 09:00
- Touches: `fairshare/` (three new files: `notices.py`, `notice_checks.py`, `daily_reminder.py`), `tests/`, `flows/tests/`, `.github/workflows/tests.yml`, `docs/running-fairshare.md`; no n8n flow changes
- Tests: about 80 new Python tests (unit, storage, crash and end-to-end) and about 5 for buttons, all without real accounts or AI calls; the earlier tests stay

## What is built with what

Everything stays as in part 1. No library, setting, key or container is added. The draft uses the everyday model through the connection that is there.

New data elements are the private records `Notice`, `ClosingNotice` and `ReminderDay`. The approved design names them and all their columns in `entities.md`. No existing table gets a new column, and the table version stays 2.

## Decisions that complete the design

| Point | Decision |
|---|---|
| **Order of the build** | Tables, notices, closing message, reminder. If time runs out, the reminder is what is missing |
| **Where the code goes** | Notices and the reminder get their own files. The closing message stays in `fairshare/case_manager/`, because it must match the case |
| **Case numbers in the outbox** | A notice keeps its case number, but its kind is left out of the single warnings (BR17.13) |
| **Emptying old notices** | Texts of notices stay in the private store. They are no messages of residents and are needed for a repeat after a stop |
| **More buttons than fit** | The reminder has at most 10 buttons; a message can hold 12 |

## Files

| Path | Change |
|---|---|
| `fairshare/model.py` | Three private records; new list values; the tables that an older backup may lack |
| `fairshare/notices.py`, `fairshare/notice_checks.py` (new) | Drafting, preview, own text, Send, summary, open work; the checks of words, numbers and length |
| `fairshare/daily_reminder.py` (new) | When the reminder is due, its two groups, its message |
| `fairshare/ai_assistant.py` | The task "draft a notice", with plain names and its time limits |
| `fairshare/case_manager/` (`decisions.py`, `recovery.py`, `files.py`, `own_cases.py`, `emergencies.py`) | Close with the ClosingNotice; closing messages; open cases with their waiting time; an emergency saved in one step with a notice |
| `fairshare/conversation_router.py`, `fairshare/waiting.py` | The notice buttons with a meaning of their own; waiting for a notice text |
| `fairshare/outbox.py` | New kinds; notices last; no single warning for a notice |
| `fairshare/open_work.py`, `fairshare/service.py`, `fairshare/api.py` | Unfinished notices and closings, the reminder, the summary after a delivery |
| `fairshare/texts.py` | All new messages; the new button on case messages |
| `tests/u4/`, `flows/tests/u4/` (new) | New tests |
| `tests/u1/`, `tests/u2/`, `tests/u3/` | Only tests that list all tables, buttons or messages, or that close a case |
| `.github/workflows/tests.yml`, `docs/running-fairshare.md` | The new flow tests on GitHub; how to install part 2 in the test copy, and the way back |

None of the files that were here before this work changes.

## Steps

The tests of a layer follow directly after it, as the Testing Contract says. Requirements stand in for user stories, which this project does not have.

- [x] **Step 1: Test runner.** Check that the commands in `unit-test-instructions.md` start, and add the new flow tests to GitHub's checks.
- [x] **Step 2: Data.** `Notice` with `noticeId`, `version`, `caseId`, `source`, `originKey`, `text`, `basis`, `status`, `warnings`, `attempts`, `recipients`, `createdAt`, `endKey`, `sentAt`, `summaryAt`. `ClosingNotice` with `caseId`, `dueAt`, `finishedAt`. `ReminderDay` with `day`, `result`, `doneAt`. New values: awaited kind `noticeText`; meanings `noticeButton` and `noticeText`; actions `notice`, `sendnotice`, `ownnotice`, `dropnotice`; message kinds `notice`, `closing`, `noticePreview`, `noticeReply`, `noticeSummary`, `reminder`; history lines `noticeSent`, `noticeDiscarded`, `closingSent`. (FR13.1, FR14.1, FR15.1, `entities.md`)
- [x] **Step 3: Tests for step 2.** Every constraint in `entities.md`; a notice never goes back a step; text and recipients never change after Send.
- [x] **Step 4: Storage and backups.** Saving and listing the three records; a backup without them can be restored. (NFR28, BR20.1)
- [x] **Step 5: Tests for step 4.** Against memory, SQLite and a real NocoDB, also the new history lines. A backup in the form of part 1 is restored with the same records and total of charges; one that lacks another table is refused.
- [x] **Step 6: Delivery.** The new message kinds with their readers; notices last; a waiting notice holds back nothing else; no single warning for a notice. (FR10.2, FR13.6, NFR30, BR17.18, BR18.7)
- [x] **Step 7: Drafting.** "Draft a notice" on the case messages; what the model gets; plain names; time limits; the checks of the words; the fixed line about the payer; preview, or "there is no draft"; showing an unsent notice again. (FR13.1 to FR13.3, FR13.7, BR17.1 to BR17.8)
- [x] **Step 8: Own text, Send and Discard.** Waiting for the text; its length and warnings; the emergency word; Send with its checks and the fixed list of residents; the summary; Discard; the end of the case; history lines. (FR13.4 to FR13.6, FR13.8 to FR13.10, FR8.10, BR17.9 to BR17.17, BR17.19)
- [x] **Step 9: Tests for steps 6 to 8.** Written right after each of these steps. The rows of the design's scenario table about notices; a stop after every single save of workflows 29 to 31; every button and text repeated, from another account and from an old message; no notice text in logs or history. (AC24 to AC26, AC39, AC41, NFR26, NFR31)
- [x] **Step 10: Closing message.** Saving the ClosingNotice before the state; one message for each resident who reported; its fixed text; the history line; older closed cases stay silent; the new sentence in "is decided". (FR8.8, FR14.1 to FR14.5, BR18.1 to BR18.6)
- [x] **Step 11: Tests for step 10.** Three reports with one late joiner; Close twice; every kind of decision; a joined case; a stop after every save; the charges stay the same. (AC27)
- [x] **Step 12: Daily reminder.** When it is due in Israel time; the two groups; its message with buttons; the ReminderDay after the message; it runs before the work that needs a model. (FR15.1 to FR15.5, BR19.1 to BR19.6)
- [x] **Step 13: Tests for step 12.** Before and after 09:00; the days of both clock changes; no waiting case; a late start; two calls at once; 11 cases in a group; a damaged case; no chat of the committee head; a stop between the two saves. (AC28, AC29)
- [x] **Step 14: Start, exchanges and open work.** `more_work` for "Draft a notice"; unfinished notices and closings; the summary after a delivery; the end of the waiting. The form of E1 to E8 stays. (NFR28, NFR29)
- [x] **Step 15: Tests for step 14.** One full path over HTTP with a real NocoDB: a report, an approval, an own notice to several residents, Close, the reminder, with one hard stop in the middle. The new buttons and an own notice with an emergency word go through the finished n8n files without a change.
- [x] **Step 16: Earlier tests, notes and trace.** All earlier tests run; those that list tables, buttons or messages are extended, and the code summary names each one. The guide explains the backup, the image of part 1 and the way back. A check that every rule and requirement of U4 has code and a test. (NFR33, BR20.2)

## What the build does not do

- It does not change the demo bot, the test copy or their data, the n8n flows, the shared n8n, or containers of other projects.
- It makes no real AI call and sends no message.
- It does not change `README.md` or other documents in `docs/`.
- It does not commit or push. That needs Anton's separate yes.

**After the build, with Anton:**

1. Ten drafts with the real everyday model, to look at the wording, the refused drafts and the time.
2. The way back to part 1, tried once in a separate copy.
3. Part 2 in the test copy, after a backup, and the phone test. That day's reminder comes at once if it is after 09:00.

## Risks

| Risk | What the plan does |
|---|---|
| A notice goes to everyone by mistake | Only one place in the code can start sending. Tests cover each other way to it: old buttons, repeats, stops, other accounts |
| The router and the closing of cases are changed, and part 1 depends on them | All earlier tests run after steps 8, 10 and 14 |
| The word check refuses too many drafts | The ten real drafts show it; "Write my own" always works |
| Only one real Telegram account until 15 January | Several residents are invented in the tests; the test with a second account follows on 15 January |

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "refactor",
  "test_strategy": "standard",
  "project_type": "brownfield",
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
      "Keep the existing test suite green.",
      "This scope adds no extra new-test floor beyond the selected test strategy."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
    "runner_step": "Verify the existing test runner/configuration and record the exact unit-scoped command.",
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
      "Verify the existing test runner/configuration and record the exact unit-scoped command.",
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
  "input_sha256": "sha256:660339547af66f012d8298de63f895cfcce600f8fe1ca4ab82be64618d9cf361",
  "contract_sha256": "sha256:f07680fc39b21fa9bd40e895ce92def548ebf81ccd6d3791ae7e0fafb590adba"
}
```
