# Code plan: U2, sign-in, corrections and exceptions

## Summary

- Builds: email sign-in, "Correct", joining of similar reports, hand-changed shares, AI suggestions for who pays, saved emergencies with "Open a case", and a fix for the guessed place in piece 1
- Touches: `fairshare/`, `flows/`, `tests/`, `scripts/`, `compose.yaml`, `.env.example`, `.github/workflows/tests.yml`, `docs/running-fairshare.md`; the finished flows move from `flows/u1/` to `flows/ready/`
- Tests: about 110 new Python tests (unit, storage, crash and end-to-end) and about 15 for the flows, all without real accounts, emails or AI calls; the tests of piece 1 stay

## What is built with what

Everything stays as in piece 1: Python, FastAPI, httpx, SQLite, NocoDB and generated n8n files. No library is added. Gmail is called with httpx.

The only new data element is the private record `Draft`. The approved design names it in `entities.md`; it holds a change that has begun. No column is added to an existing table. The table version goes from 1 to 2, so a copy with old tables refuses to start instead of mixing the two.

## Decisions that complete the design

The design passed its second review with nine open points. The integration lead added some more. The build follows these decisions, and the tests check them.

| Point | Decision |
|---|---|
| **A text while a decided change is being applied** (R-11) | A decided draft is never ended or changed by a text. The text only removes the awaited value and is then read as usual. The awaited reason is removed when the change of shares is decided, too |
| **A match that changes while open work is finished** (R-12) | After finishing open work on the other case, search again and use that result |
| **An emergency case that has joined** (R-13) | The repair of emergency cases leaves out joined and rejected cases |
| **A moved report without its history line** (R-14) | "Without an event" means on the case the report belongs to now. The report that opened the case gets "reported", every other one "joined" |
| **A case without a proposal** (R-15) | Repaired only if it has no decided draft; otherwise the draft is completed |
| **Time of "joined"** (R-16) | The moment of linking, not the time of the report |
| **Draft for a chosen payer** (R-17) | It holds no place or fault; the case keeps its own. "Nothing changed" compares the payer with the current proposal |
| **A press on an old list without a draft** (R-18) | "This button is no longer active" |
| **Scenario that cannot be run** (R-19) | The crash test uses an approved shared case that waits for a price, with "covered" chosen as the payer |
| Buttons in n8n | n8n cannot take a list of buttons. The build script writes fixed steps for 0 to 12 buttons, always in rows of three. More than 12 is reported as a failed delivery, so later messages still go out |
| Reading an alert back | The service accepts only the exact fixed heading and takes the apartment only from its own line there, never from the message below. A long alert says "Continued in the next message" in the heading, and the button is on the first part |
| Alert time | May be missing in E8, because an emergency is also saved when the alert failed |
| Sign-in at Google | A script opens Google's page once. It asks only for the permission to send, checks what Google granted, and keeps the sign-in in FairShare's private folder. Anton signs in; no password passes through FairShare |
| Google's sign-in has ended | The log says so. Renewing is the same script. In Google's "Testing" state it ends after 7 days |
| Larger AI model | Its name is a setting, like the everyday one. The default is the model in `docs/technical-environment.md` |

## Files

| Path | Change |
|---|---|
| `fairshare/ai_assistant.py` | Place check; suggesting a payer |
| `fairshare/model.py`, `fairshare/record_store/` | `Draft`, new list values, table version 2, backup |
| `fairshare/identity.py`, `fairshare/mailer.py` (new) | Sign-in and codes; Google and Gmail |
| `fairshare/case_manager/` | `corrections.py`, `joining.py`, `shares.py`, `emergencies.py` (new); proposals, prices, recovery |
| `fairshare/building_records.py`, `cost_splitter.py` | Clauses for the model, quote check, unused rules; reading changed shares |
| `fairshare/conversation_router.py`, `outbox.py`, `texts.py` | Order of texts, new buttons, new messages |
| `fairshare/api.py`, `settings.py`, `load.py` | E8, new fields and settings, residents' addresses |
| `flows/src/`, `flows/build.mjs`, `flows/ready/` | Up to 12 buttons, saving emergencies, "Open a case" |
| `tests/u2/`, `flows/tests/u2/` | New tests |
| `scripts/` | Google sign-in; setup adds the new private key |

## Steps

The tests of a layer follow directly after it, as the Testing Contract says. Requirements stand in for user stories, which this project does not have.

- [x] **Step 1: The place is never guessed.** Correct piece 1: the everyday model no longer gets the sender's apartment. It returns the words that name the place, and whether it is the sender's own home. The service accepts a place only if these words are in the text, and an apartment number only if it is written there; it fills in the sender's own apartment itself. Skipped if Anton has this fixed before. (FR4.1, FR4.2, BR4.2, AC6)
- [x] **Step 2: Tests for step 1.** Ten reports with and without a place, an answer with invented place words, an apartment number that is not in the text, and that no apartment number is sent.
- [x] **Step 3: Settings and test runner.** New settings: fingerprint key, first case number, larger model, Google client, path of the saved sign-in, file of addresses. A missing one is named without its value. Check that the U2 test commands run; add them to GitHub's checks. (NFR4, NFR13, NFR17, BR11.16)
- [x] **Step 4: Data.** The private record `Draft` with `caseId`, `kind`, `basedOn`, `place`, `placeApartment`, `fault`, `payer`, `responsibleApartment`, `shares`, `reason`, `lastKey`, `expiresAt`, `decidedAt`; the new list values of `entities.md` for AwaitedInput, HandledMessage, Proposal and OutgoingMessage; `SignInCode.residentId` may be empty; case state `joined` with its number; table version 2. (FR3.2, FR8.3, FR9.5, BR11.15)
- [x] **Step 5: Tests for step 4.** Every constraint in `entities.md`; a copy with old tables is refused.
- [x] **Step 6: Storage.** Saving, removing and listing drafts, codes and links; open work that includes them; backup and restore with the new record. (NFR9, NFR11)
- [x] **Step 7: Tests for step 6.** The storage tests of piece 1 also for the new record, against memory, SQLite and a real NocoDB; backup into an empty copy.
- [x] **Step 8: Groundwork for cases.** Proposals, prices and messages that need no rule and no report; approved proposals that can be replaced; repair lines as changed in the design; decision messages by the order of events. (FR8.12, FR10.1, BR8.13, BR8.23, BR10.5, BR10.6)
- [x] **Step 9: Correct.** Lists, Keep, reason, new proposal, old buttons, cancel, the refusal while a change is being applied. (FR4.4, FR7.6, FR8.2, FR8.3, FR8.6, FR8.7, FR8.10, BR8.14 to BR8.24)
- [x] **Step 10: Similar reports.** Joining, related and recently closed cases, the duplicate warning, joining after a correction, buttons of a joined case, the note to the committee head. (FR6.1 to FR6.7, FR8.1, FR10.4)
- [x] **Step 11: Changed shares.** Reading the lines, exact sum, reason, flag for exempt apartments, dropped changes at a new price. (FR9.2, FR9.4, FR9.5, BR9.8 to BR9.12)
- [x] **Step 12: AI suggestion.** What is sent, the quote check, the three reasons for "unclear", the notes about an unused rule and about all ten apartments. (FR2.3, FR4.7, FR7.2 to FR7.4, FR9.7, NFR3, NFR6)
- [x] **Step 13: Emergencies.** Saving, "Open a case", reading a returned alert, a report for a signed-in sender. (FR5.6, NFR10)
- [x] **Step 14: Sign-in.** Codes with all limits, equal replies, the order of texts, loading addresses, sending in the background, Google's sign-in and permission check. (FR3.1 to FR3.5, FR8.11, FR10.2, FR10.3, NFR4, NFR5, NFR7)
- [x] **Step 15: Tests for steps 8 to 14.** Written right after each of these steps. Every row of the design's scenario table; a stop after every single save of workflows 12 to 18; every text and button repeated; two actions at once while the model is running; another account on every new button; no code or address in stores, logs or backups. (AC2, AC7 to AC13, NFR2, NFR8, NFR9)
- [x] **Step 16: Exchanges.** E8, `alertText` in E1, `more_work` for button presses, up to 12 buttons in E5. The fields are fixed in the design. (NFR1, NFR15)
- [x] **Step 17: Tests for step 16.** One full path over HTTP with a real NocoDB: sign in, report, second report, Correct, changed shares, confirm; with one hard stop in the middle.
- [x] **Step 18: n8n flows.** Buttons in rows, "Continued in the next message", the button on the alert, E8 with one retry and the notice "not saved yet", the alert text with the press. The finished files move to `flows/ready/`, for the demo bot and the test bot. (FR4.6, FR5.6, FR8.9, NFR5, NFR10)
- [x] **Step 19: Tests for step 18.** 0 to 12 buttons and 13; the order safety message, alert, saving; two failures; an alert that goes from the flow to the service and back, with a long text, special characters and a false "From: apartment 3" in the message; an email address that contains an emergency word. (AC13)
- [x] **Step 20: Setup, notes and trace.** The Google sign-in script; setup that adds only missing private values and shows none; `docs/running-fairshare.md` with the n8n version, Google, the test bot, the change from piece 1 to piece 2 and the way back. A check that every rule and requirement of U2 has code and a test. The search for leaked values also covers codes and addresses. (NFR4, NFR13, NFR16, NFR17, NFR18)

## What the build does not do

- It does not touch the shared n8n, the bots, the running demo copy or its data, or containers of other projects. The demo copy keeps running piece 1 until Anton says otherwise.
- It makes no real AI call and sends no email.
- It does not change `README.md` or the other documents in `docs/`.
- It does not commit or push. That needs Anton's separate yes.

**After the build, with Anton:**

1. Put the Gmail client ID and secret in `.env`, and sign in to Google once.
2. Try piece 2 with the second bot and its own data: sign-in, 12 buttons, and "Open a case".
3. Five attempts with the real larger model, by 5 January.
4. Then a backup and a tag of piece 1, and piece 2 takes its place in the demo: first the service, then the flows, with Deliver first. Until the new flows are in, a message with more than three buttons waits.
5. Sign in to Google again on 12 January.

## Risks

| Risk | What the plan does |
|---|---|
| It is a lot for 2 to 3 January | The order of the steps is by value. 4 to 10 January is kept free. Nothing is cut without Anton |
| Gmail does not work in time | Sign-in is the last part of the logic. Everything else can be tested with accounts linked by hand |
| Telegram does not return the alert text | Only emergencies that could not be saved are affected. They must then be typed by hand |
| The free limit of the AI is about 15 calls a minute | After that the payer is "unclear", and Correct still works |
| The heading of the alert is written in the flow and read in the service | One shared example is tested on both sides |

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
