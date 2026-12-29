# Requirements across both pieces

**Verdict: FAIL, because one of 99 items has no proof: NFR18. Anton accepted this gap on 29 December 2026.** All 66 functional requirements are built, and all 15 success criteria have an automated test.

U1 is `u1-report-to-split`, U2 is `u2-signin-and-exceptions`. Built in the step Code Generation. File names are relative to `fairshare/` unless a folder is given.

## Functional requirements

| Requirement | Built in |
|---|---|
| FR1.1, FR1.2 | U1: `load.py` |
| FR1.3, FR1.4 | U1: `building_records.py` |
| FR2.1 | U1: `load.py` |
| FR2.2, FR2.5 | U1: `building_records.py` |
| FR2.3 | U1: `building_records.py`; U2: `case_manager/payers.py` |
| FR2.4 | U1: `case_manager/recovery.py` |
| FR3.1, FR3.2, FR3.3, FR3.5 | U2: `identity.py` |
| FR3.4 | U1: `flows/src/code/sort-message.js`; U2: `conversation_router.py` |
| FR4.1 | U1: `ai_assistant.py` |
| FR4.2 | U1: `conversation_router.py` |
| FR4.3 | U1: `open_work.py` |
| FR4.4 | U1: `case_manager/recovery.py`; U2: `case_manager/corrections.py` |
| FR4.5 | U1: `flows/src/code/sort-message.js` |
| FR4.6 | U1 and U2: `texts.py` |
| FR4.7 | U1: `texts.py`; U2: `suggester.py` |
| FR4.8 | U1: `case_manager/recovery.py` |
| FR5.1 | U1: `flows/src/flows.mjs` |
| FR5.2, FR5.3, FR5.5 | U1: `flows/src/code/sort-message.js` |
| FR5.4 | U1: `flows/src/code/alert-text.js` |
| FR5.6 | U2: `case_manager/emergencies.py` |
| FR6.1 to FR6.7 | U2: `case_manager/joining.py` |
| FR7.1, FR7.5 | U1: `case_manager/recovery.py` |
| FR7.2 | U2: `suggester.py` |
| FR7.3 | U1: `case_manager/recovery.py`; U2: `suggester.py` |
| FR7.4 | U1 and U2: `texts.py` |
| FR7.6 | U1: `case_manager/recovery.py`; U2: `case_manager/corrections.py` |
| FR8.1 | U1: `texts.py`; U2: `case_manager/proposals.py` |
| FR8.2 | U1 and U2: `texts.py` |
| FR8.3 | U2: `case_manager/corrections.py` |
| FR8.4, FR8.5 | U1: `case_manager/recovery.py` |
| FR8.6 | U1: `identity.py`; U2: `conversation_router.py` |
| FR8.7 | U1: `conversation_router.py`; U2: `case_manager/files.py` |
| FR8.8 | U1: `case_manager/decisions.py` |
| FR8.9 | U1: `flows/src/code/shared.js`; U2: `texts.py` |
| FR8.10 | U1: `conversation_router.py`; U2: `waiting.py` |
| FR8.11 | U1: `flows/src/code/sort-message.js`; U2: `conversation_router.py` |
| FR8.12 | U1 and U2: `case_manager/files.py` |
| FR8.13 | U1: `case_manager/prices.py` |
| FR9.1, FR9.3 | U1: `cost_splitter.py` |
| FR9.2 | U1 and U2: `cost_splitter.py` |
| FR9.4 | U1: `case_manager/prices.py`; U2: `texts.py` |
| FR9.5 | U2: `case_manager/shares.py` |
| FR9.6 | U1: `case_manager/recovery.py` |
| FR9.7 | U1: `ai_assistant.py`; U2: `suggester.py` |
| FR10.1 | U1 and U2: `case_manager/recovery.py` |
| FR10.2 | U1 and U2: `outbox.py` |
| FR10.3 | U2: `texts.py` |
| FR10.4 | U1: `case_manager/recovery.py`; U2: `texts.py` |
| FR10.5 | U1: `texts.py` |

## Success criteria

| Criterion | Test |
|---|---|
| AC1 | `tests/u1/test_decisions.py`, `test_money.py`, `test_whole_way.py` |
| AC2 | `tests/u1/test_decisions.py`, `tests/u2/test_corrections.py` |
| AC3 | `tests/u1/test_money.py` |
| AC4, AC5 | `tests/u1/test_reports.py`, `test_decisions.py` |
| AC6 | `tests/u1/test_reports.py`, `tests/u2/test_place.py` |
| AC7, AC8 | `tests/u2/test_joining.py` |
| AC9 | `tests/u2/test_suggestion_cases.py` |
| AC10 | `tests/u1/test_building.py`, `tests/u2/test_suggestion_cases.py` |
| AC11 | `tests/u1/test_reports.py`, `tests/u2/test_sign_in.py` |
| AC12 | `tests/u2/test_sign_in.py`: three wrong tries, and the limit of 10 minutes |
| AC13 | `flows/tests/u1/messages.test.mjs`, `flows/tests/u2/emergencies.test.mjs` |
| AC14 | `tests/u1/test_reports.py` |
| AC15 | `tests/u1/test_decisions.py` |

## Quality requirements

The automatic trace lists NFR1 to NFR18 as uncovered, because the trace files of the two pieces name only functional requirements and rules. The rules of the design carry them, and I matched them by hand. The evidence for each one is in `build-and-test-summary.md`.

| Requirement | Rule or place | State |
|---|---|---|
| NFR1 | BR11.1 | Covered |
| NFR2 | BR8.5, BR8.24 | Covered |
| NFR3 | BR4.10, BR7.7 | Covered |
| NFR4, NFR5, NFR15 | BR11.8, BR11.13, leak check | Covered |
| NFR6 | BR11.12 | Covered |
| NFR7 | BR11.14 | Covered |
| NFR8 | BR11.2, BR11.3, BR11.15 | Covered |
| NFR9 | BR11.4, BR11.5, BR11.15 | Covered |
| NFR10 | BR11.5, BR11.6, BR11.7, BR5.6 | Covered |
| NFR11 | BR11.10 | Covered |
| NFR12 | BR4.7, service part only | Measured live after the fix: replies 15 of 16, proposals 10 of 10 |
| NFR13 | BR11.9 | Covered |
| NFR14 | BR11.11, BR8.16 | Covered |
| NFR16, NFR17 | Tests and `.github/workflows/tests.yml` | Covered |
| NFR18 | A recorded trial | **Tried, but the larger model gave no answer** |
