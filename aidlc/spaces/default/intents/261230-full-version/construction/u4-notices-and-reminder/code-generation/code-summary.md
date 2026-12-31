# Code summary: U4, notices and reminder

Built on 31 December 2026 from the approved plan. All 16 steps are done. The tests use no real AI model, bot, email or n8n. Nothing was committed, and no n8n flow changed.

## What was built

| Part | Where |
|---|---|
| Notices: AI draft, own text, preview, Send, Discard, summary | `fairshare/notices.py` |
| Checks of the words of a draft; warnings and length of an own text | `fairshare/notice_checks.py` |
| Daily reminder with its two groups and buttons | `fairshare/daily_reminder.py` |
| Closing message | `fairshare/case_manager/decisions.py`, `recovery.py`, `own_cases.py` |
| The task "draft a notice" with plain names and time limits | `fairshare/ai_assistant.py` |
| Three private records; tables that an older backup may lack | `fairshare/model.py` |
| Buttons, waiting for a notice text, emergency word in a notice | `fairshare/conversation_router.py`, `waiting.py` |
| Order of sending; no single warning for a notice | `fairshare/outbox.py` |
| Work left after a stop; summary after a delivery | `fairshare/open_work.py`, `api.py`, `service.py` |
| All new messages and buttons | `fairshare/texts.py` |
| Installing part 2 in the test copy, and the way back | `docs/running-fairshare.md` |

`source-manifest.json` lists every file. `traceability.json` names one file for each rule and requirement.

## Test results

| Check | Result |
|---|---|
| All Python tests, with a real NocoDB | 1,921 passed, 0 failed |
| Coverage of `fairshare/` | 97%; the floor is 80% |
| Flow and script tests | 134 passed, 0 failed |
| Code style; finished n8n files; search for leaks | No findings |

This is the run on the final files, after the seven changes below. Before them, 1,883 Python tests passed.

The tests of U4 alone cover about 76% of the program. The floor of 80% counts for all tests together, so that single command ends with an error, as the test instructions say.

## Changes after the review

Anton approved part 2 with these seven changes on 31 December 2026.

| Point | Change |
|---|---|
| Case numbers could come back on the way back to part 1 | The guide sets a higher first case number before (R-01) |
| Sentences about money passed the check of a draft | 28 more words are refused, such as billed, fee, insurance, tenant (R-02, BR17.6) |
| Harmless drafts were refused | The model is told to avoid "one apartment" and "share" (R-03) |
| "Your text was not used" after Send could mislead | The answer adds that a fault must be sent again, or that the emergency was saved (R-04) |
| The design said that an emergency and a notice are saved in one step | The design now says two saves (R-05, BR17.16) |
| Send and Discard gave no answer of their own | Each is confirmed once, also after a stop |
| "There is no draft" stayed after a correction of the case | A new draft can be asked for at once (BR17.3) |

## Trial with the real model

Ten drafts with `gpt-6-luna` on 31 December 2026, for ten different places and faults, four of them decided and two inside an apartment. All ten passed the check. Each took between 0.5 and 1.7 seconds. The first ten were usable too, but four began with "Residents,"; the instructions now forbid that.

## Trial of the move and the way back

Tried once in separate copies with invented data: part 2 started on the data of part 1, and a new copy of part 1 took the backup. The numbers of all records were the same. The flows and Telegram were not part of it. There was no case in that data.

## Decisions

- **One place starts sending.** Only the press of Send reaches it. The list of residents, the time and the key of the press are saved in one step, and everything after that is completed if it is missing.
- **The history line ends the preparing of copies.** After "To N residents" no copy is added, so nobody gets one late.
- **An apartment that is exempt** reads "Your share: ₪0.00." in the closing message, as in the answer about own reports.
- **An owner who pays** reads "paid by you", without a line about a share.
- **The reminder runs before the work that needs an AI model**, because that can take long.
- **Wording that the design did not give**: "the draft is being written", "no resident is signed in", "this notice was not sent", and the history line "To N residents". The summary names the number not reached also when it is 0.

## Deviations from the plan

- **Order of the tests.** Steps 1 to 5 were tested layer by layer. For steps 6 to 15 the code of all layers was written first and the tests afterwards. The earlier tests ran once after all this code, not after steps 8, 10 and 14. That run showed 73 failures, all in the tests listed below.
- **BR17.16 is not one step.** The store cannot save two records at once. The emergency is saved first, then the notice. If the service stops in between, the repeat from n8n adds the notice. Without a repeat only the emergency is there, and the text must be typed again. The guide names this limit.
- `files.py` and `emergencies.py` needed no change. `identity.py` changed: it lists the signed-in residents and the names to look for.

## Changed earlier tests

No test was removed.

| Test | Why |
|---|---|
| `tests/u1/samples.py`, `test_model.py` | Three new records |
| `tests/u1/world.py`, `tests/u3/world.py` | Helpers: new time columns are not compared; a hook for more parts |
| `tests/u1/test_api.py`, `test_reports.py`, `tests/u2/test_suggestion_cases.py`, `tests/u3/test_sorting.py` | The button "Draft a notice" (BR17.2) |
| `tests/u1/test_decisions.py`, `test_whole_way.py` | The closing message and its history line (BR18.1, BR18.2) |
| `tests/u1/test_messages.py` | Residents may also get a closing message and a notice (BR18.7) |
| `tests/u2/test_corrections.py` | The new buttons; those of a notice are tested from other accounts in U4 |
| `tests/u1/test_decisions.py`, `tests/u2/test_emergencies.py` | Tolerate one ReminderDay, which the timer saves (BR19.4) |
| `tests/u1/test_stops_and_repeats.py` | Tolerates a ClosingNotice whose Close did not count; it is saved before the state (BR18.1) |

## Installed in the test copy, and the phone test

Part 2 was installed in the test copy on 31 December 2026, after a backup made with the program of part 1. The demo copy was not touched. Anton then did the phone test with the test bot, and all eight steps passed:

1. The daily reminder came by itself within a minute after the flows were on: nine cases that wait for a decision, one decided case, and a button for each.
2. The AI draft for a lift fault was marked "draft, not sent" and named no payer.
3. An own text replaced the draft word for word.
4. Send gave a confirmation, the notice and a summary.
5. Discard was confirmed, and nobody got that notice.
6. A draft from before the decision was refused after the shares were confirmed.
7. The new draft named the decision and the clause, and no share.
8. After Close the resident got the decision, the clause and the own share.

Only one resident is signed in to the test copy. A notice to several residents, a resident who cannot be reached, and a late joiner are covered by tests, not by the phone test.
