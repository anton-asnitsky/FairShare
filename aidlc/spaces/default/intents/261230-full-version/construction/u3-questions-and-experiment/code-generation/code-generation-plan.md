# Code plan: U3, questions and experiment

## Summary

- Builds: protection of the demo copy, sorting of texts into faults and questions, checked answers from the documents, own reports and possible shares, and the experiment with 20 reports and four runs
- Touches: `fairshare/`, `experiment/` (new), `scripts/`, `tests/`, `flows/tests/`, `Dockerfile`, `.dockerignore`, `.env.example`, `compose.yaml`, `compose.test.yaml`, `compose.experiment.yaml` (new), `.github/workflows/tests.yml`, `docs/running-fairshare.md`; no n8n flow changes
- Tests: about 100 new Python tests (unit, storage, crash, experiment and end-to-end) and about 10 for buttons and scripts, all without real accounts or AI calls; the tests of the first release stay

## What is built with what

Everything stays as in the first release: Python, FastAPI, httpx, SQLite, NocoDB and generated n8n files. No library is added. Ollama and OpenAI are called with httpx. The search compares 24 clauses in plain Python, so no vector database is needed.

New data elements are the private records `IncomingText` and `Question`. The approved design names them and all their columns in `entities.md`. No column is added to an existing table, and the table version stays 2, so a backup of the present version can be restored.

## Decisions that complete the design

| Point | Decision |
|---|---|
| **Order of the build** | The demo is protected first. Own reports and possible shares are the last part of the bot, so they can move to part 2 as the approved plan allows. The experiment does not depend on them |
| **Backing up the present test copy** | It runs an image without a name. Step 1 gives it the name `fairshare-service:test-2026-12-30`. A small temporary file tells Docker to use exactly this image for the backup, and nothing is built |
| **Images of the first release** | The names used until now are not built again, so nothing replaces them |
| **Everyday model for sorting and picking** | Changed by step 18: `gpt-6-luna`. Before: the present one, `FAIRSHARE_GEMINI_MODEL` |
| **Address of Ollama** | A setting with the default `http://host.docker.internal:11434`. FairShare never starts or stops Ollama itself. The guide says how to start it |
| **Names of the models** | All are settings: search `embeddinggemma`, local `gemma4:e4b`, OpenAI `gpt-6-luna`. Prices per million tokens are settings too, entered from OpenAI's price page on the day of the experiment |
| **OpenAI key** | `OPENAI_API_KEY` in `.env`. Changed by step 18: also in `.env.test`, for the service of the new test copy |
| **What a refused demo call says** | "The demo has its own folder. This folder works only with the test copy." |
| **Answer sheet** | A Markdown file with the 20 reports and all clauses, and a JSON file with empty answers. I enter what Anton decides, and only that |

## Files

| Path | Change |
|---|---|
| `scripts/common.ps1` and the six scripts that use it | Test copy by default, the demo refused, the new project name |
| `compose.yaml`, `compose.test.yaml`, `Dockerfile`, `.dockerignore`, `.env.example` | New names; Ollama and model settings; the experiment's image |
| `fairshare/model.py`, `fairshare/record_store/` | Two private records, new list values, restoring older backups |
| `fairshare/data/documents.json`, `fairshare/building_records.py`, `fairshare/load.py` | "House rules", clauses that were only proposed, exactly one rule for a place |
| `fairshare/local_model.py`, `fairshare/document_search.py` (new) | Ollama; index and search |
| `fairshare/ai_assistant.py`, `fairshare/suggester.py` | Reading and sorting in one call; picking a clause; suggestions with found clauses |
| `fairshare/conversation_router.py`, `fairshare/incoming_texts.py` (new) | Order of texts; sorting, the two buttons, answers to "where is it?" |
| `fairshare/question_desk.py`, `fairshare/price_words.py` (new) | Limits, answers, own reports, possible shares; reading a price from a text |
| `fairshare/case_manager/`, `fairshare/open_work.py`, `fairshare/outbox.py`, `fairshare/texts.py`, `fairshare/service.py`, `fairshare/settings.py` | Reports that arrive with a reading, read-only views, open work, new messages, new settings |
| `experiment/`, `compose.experiment.yaml` (new) | Reports, answers, runs, score and results |
| `tests/u3/`, `flows/tests/u3/`, `scripts/tests/` (new) | New tests |
| `.github/workflows/tests.yml`, `docs/running-fairshare.md` | New tests run on GitHub; how to run the copies, Ollama and the experiment |

`.dockerignore` and `.env.example` were here before this work. They change because the experiment needs its own image and the new settings need a description. `.env` and `.env.test` are not changed by me.

## Steps

The tests of a layer follow directly after it, as the Testing Contract says. Requirements stand in for user stories, which this project does not have.

- [x] **Step 1: Protect the demo.** Give the image of the present test copy a name of its own. New names for project, images and test containers. The scripts work with the test copy by default and refuse the demo. (NFR33, BR16.1)
- [x] **Step 2: Tests for step 1.** Every script with "demo" and without a copy, with a stand-in for Docker that records each call. No call may name the project of the demo. Check that the demo and the present test copy still run the same images as before.
- [x] **Step 3: Settings and test runner.** The settings of the table above; a missing one is named without its value. Check that the U3 test commands run, and add them to GitHub's checks. (NFR4, NFR22, FR16.10)
- [x] **Step 4: Data.** `IncomingText` with `messageKey`, `residentId`, `telegramAccount`, `text`, `awaitedReportId`, `status`, `route`, `questionKind`, `place`, `placeApartment`, `fault`, `urgency`, `liftRepair`, `priceWords`, `pressKey`, `sortAttempts`, `answerAttempts`, `receivedAt`, `expiresAt`. `Question` with `messageKey`, `residentId`, `kind`, `result`, `askedAt`. New values: meanings `text` and `choice`, actions `question` and `fault`, message kinds `chooseKind`, `answer`, `questionRefused`, `questionLimit`. (FR12.2, FR12.3, FR12.13, FR12.14, FR12.15)
- [x] **Step 5: Tests for step 4.** Every constraint in `entities.md`; steps never go back; a finished text is empty.
- [x] **Step 6: Storage and documents.** Saving and listing the two records; backup, and restore of older backups without them; "House rules"; the list of clauses that were only proposed. (FR16.2, NFR28, BR15.2, BR16.3)
- [x] **Step 7: Tests for step 6.** Against memory, SQLite and a real NocoDB. A backup in the form of the present version is restored with the same records and total of charges; one that lacks another table is refused. The payer suggestions of the first release still give the same result.
- [x] **Step 8: Search.** Ollama for numbers, the index, building and exchanging it, the checks for old, ended and only proposed clauses, behaviour without Ollama; payer suggestions use the found clauses. (FR11.1 to FR11.6, BR14.1 to BR14.6)
- [x] **Step 9: Sorting.** One reading for faults and questions; saving before the model; the two buttons; answers to "where is it?"; three tries; reports without a reading; emptying texts. (FR4.8, FR8.11, FR12.2, FR12.3, FR12.15, BR12.1 to BR12.12)
- [x] **Step 10: Answers from the documents.** Limits, picking a clause, its checks, the fixed texts, the refusal, one reply per question, the log line without text. (FR10.2, FR12.1, FR12.4 to FR12.7, FR12.12 to FR12.14, NFR31, BR13.1 to BR13.7, BR13.13 to BR13.18)
- [x] **Step 11: Own reports and possible shares.** Own cases with their state, the recorded share, exactly one rule, reading the price, the calculation, no number of another apartment; the time since when a case is unchanged, for parts 2 and 3. (FR12.8 to FR12.11, BR13.8 to BR13.12, BR16.4)
- [x] **Step 12: Tests for steps 8 to 11.** Written right after each of these steps. Every row of the design's scenario table; a stop after every single save of workflows 19 to 25, also with the place answer and the 30 minutes; every text and button repeated; two texts at once; another account on both buttons; no text, price or account in logs or in `Question`. (AC16 to AC23, AC34 to AC37, AC40, NFR9, NFR19)
- [x] **Step 13: Exchanges and start.** `more_work` for every new text and for the two buttons, the index at the start and on the timer, the new open work. The form of E1 to E8 stays. (NFR1, NFR15)
- [x] **Step 14: Tests for step 13.** One full path over HTTP with a real NocoDB: sign in, a question, an unsure text with a press, a fault, a possible share, with one hard stop in the middle. The two buttons go through the finished n8n files without a change.
- [x] **Step 15: The experiment.** The 20 reports and the answer sheet; checks before a start; one search for all runs; four runs; the local and the OpenAI model with the same instructions; outages; the $2 limit; score, table and target. (FR16.1 to FR16.10, BR15.1 to BR15.11)
- [x] **Step 16: Tests for step 15.** Groups against the rules; a missing or changed answer; what each model gets; a wrong clause, a failed quote, an unreadable reply; an interrupted and a finished run; the cost limit; no key in results, logs or errors; the bot cannot get the key.
- [x] **Step 17: Setup, notes and trace.** The switch to the new test copy with the backup and the way back, Ollama, and how to run the experiment, in `docs/running-fairshare.md`. A check that every rule and requirement of U3 has code and a test. The search for leaked values also knows OpenAI keys. (NFR4, NFR22, BR16.2)

- [x] **Step 18: The everyday model is gpt-6-luna.** Added on 30 December 2026; Anton wrote "Approve the change to gpt-6-luna as proposed." One connection for each provider, chosen by a setting; the same tasks and checks; Gemini as the way back; one message a day about credit, limit or key; the setup script copies the key without showing it; the text of the results and the guide. With tests for both providers. (FR12.15, FR16.8, FR16.10, NFR24, NFR25, NFR27, BR13.19, BR13.20, BR15.9, BR15.10)

## What the build does not do

- It does not change the demo bot, the present test copy or their data, the shared n8n, or containers of other projects. Step 1 only adds a name to an image.
- It makes no real AI call and sends no message.
- It does not run the experiment or fill in a right answer.
- It does not change `README.md` or other documents in `docs/`.
- It does not commit or push. That needs Anton's separate yes.

**After the build, with Anton:**

1. The right answers for the 20 reports, before any model sees them.
2. The OpenAI key in `.env`.
3. About 30 texts and 20 questions with the real everyday model. None of them is one of the 20 reports. A clear fault that is read as a question must be fixed before the phone test.
4. The switch to the new test copy, the Google sign-in for it, and the phone test.
5. The experiment on 2 January: first the access to the model and its answers in a fixed form, then the four runs.

## Risks

| Risk | What the plan does |
|---|---|
| It is a lot for 31 December | Steps 1 to 10 come first. If step 11 is not finished, own reports and possible shares move to part 2, as approved, and get the fixed refusal until then |
| The first-release code for reading reports is moved | All its tests run after step 9, before answers are added |
| The prepaid credit | Tests use recorded replies. The trial with 50 texts measures the cost; the committee head hears when the credit is used up |
| The local model and the search need the same memory | The experiment does all searches first |
| `gpt-6-luna` is not open to the new account, or gives no fixed form | Checked before the first run. Another model needs only a setting, and Anton chooses it |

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
