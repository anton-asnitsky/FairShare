# Build and test summary

**Status on 29 December 2026: everything builds, every automated test passes, and the live test of piece 2 passed after one fix. One target has no proof: the larger model gave no answer. Anton accepted this on 29 December.**

This summary covers the `code-generation-plan`, the `unit-test-instructions` and the `code-summary` of both pieces, `u1-report-to-split` and `u2-signin-and-exceptions`.

## Kinds of tests

| Kind | Where |
|---|---|
| Unit and component tests | `tests/u1`, `tests/u2` |
| Storage, whole way, stops and repeats | The same folders; `integration-test-instructions.md` |
| Flow tests in Node | `flows/tests/` |
| Security | `security-test-instructions.md` |
| Speed | `performance-test-instructions.md` |

Coverage: the floor of 80% applies to the whole of `fairshare/`. Each rule of both pieces has at least one test that names it.

## Target Verification Matrix

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| Coverage floor, NFR17 | Testing Contract, requirements | At least 80% of lines | 96.70% | `test-results.md` | Build and Test | Met |
| Tests in CI before merge | Testing Contract | In the plan's CI step | The plan runs no CI Pipeline | `aidlc-state.md`. GitHub still runs all tests for each pull request | none | N/A |
| Volume of tests | Testing Contract | 5 to 8 tests for each component, and tests at key boundaries | 1060 and 84 tests | `test-results.md` | Build and Test | Met |
| NFR1 | requirements | A wrong secret writes nothing | Refused | `test_api.py` | Build and Test | Met |
| NFR2 | requirements | Another account changes nothing | Refused | `test_decisions.py`, `test_corrections.py` | Build and Test | Met |
| NFR3 | requirements | Text changes no rule, price, status or payer | Nothing changed; the models have no tools | `test_reports.py`, `test_suggestion.py` | Build and Test | Met |
| NFR4 | requirements | Zero findings | Zero in 628 files and the history | Leak check | Build and Test | Met |
| NFR5 | requirements | No code or key in logs or saved runs | None in the logs; the flows are set to save no run | `test_sign_in.py`, `files.test.mjs` | Build and Test | Met |
| NFR6 | requirements | Only invented data goes to a model | All loaded data is invented | `fairshare/data/`, BR11.12 | Build and Test | Met |
| NFR7 | requirements | Gmail access limited to sending | A wider permission is refused | `test_mailer.py` | Build and Test | Met |
| NFR8 | requirements | One case and one set of charges in 20 of 20 rounds | 20 of 20 | `test_stops_and_repeats.py` | Build and Test | Met |
| NFR9 | requirements | Repeating completes without duplicates | Same result after a stop at every save | `test_stops_and_repeats.py`, `test_stops.py` | Build and Test | Met |
| NFR10 | requirements | No report lost, and the head is told | As expected | `messages.test.mjs`, `delivery-and-timer.test.mjs` | Build and Test | Met |
| NFR11 | requirements | Data survives a restart; a backup restores | Same records | `test_whole_way.py`, `test_record_store.py` | Build and Test | Met |
| NFR12 | requirements | 5 seconds and 30 seconds, each in 9 of 10 tries | After the fix: replies 15 of 16 (94%), proposals 10 of 10. Before it: replies 22 of 25 | `test-results.md` | Build and Test | Met |
| NFR13 | requirements | One PC, free limits | Runs on one PC; only free plans were used, and a used-up limit refuses calls | Live test of piece 1, `test-results.md` | Build and Test | Met |
| NFR14 | requirements | Every step has its time and its rule or quote | Stored | Tests of BR11.11 and BR8.16 | Build and Test | Met |
| NFR15 | requirements | Failures are logged without personal details | As expected | Tests of BR11.8 | Build and Test | Met |
| NFR16 | requirements | All 15 criteria tested, with recorded AI replies | 15 of 15 | `cross-unit-traceability.md` | Build and Test | Met |
| NFR18 | requirements | Five trials with the larger model by 5 January 2027, recorded | 26 attempts on two days, no answer | `test-results.md` | none later in the plan | Unverified |

## Readiness

| Question | Answer |
|---|---|
| Does it build? | Yes |
| Is it tested? | Yes: automatic tests with stand-ins, and two live tests with the real Telegram, n8n, Gemini, Google and Gmail |
| Is it ready for the demo? | Piece 1 yes. Piece 2 passed its live test on 29 December, after one fix |

## Still open

- **Larger model:** no answer so far. FairShare uses the everyday model, which had 10 of 10 right. Anton accepted the recorded tries on 29 December.
- **Line to Telegram:** sometimes slow. It is the likely cause of late replies, which is not proven.
- **Restore on the running copy:** tried only against a test NocoDB.
- The known limits are in the two code summaries.
