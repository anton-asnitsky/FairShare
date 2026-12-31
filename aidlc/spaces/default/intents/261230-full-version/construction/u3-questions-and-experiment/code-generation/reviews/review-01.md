## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-30T13:10:41Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | docs/running-fairshare.md > lines 33-34 (demo stop/start), 192, 258, 281, 300-301 (way back), 366, 379 | These `docker compose` commands have no `--env-file`, so Compose takes its values from `.env` in this folder. `compose.yaml` refuses to load without `FAIRSHARE_SECRET` and the NocoDB password and token secret (`${...:?is missing}`), also for `stop`, `start` and `logs`. The new `scripts/setup.ps1` writes only `.env.test`, and the experiment section uses `.env` only for the OpenAI values. If `.env` here lacks those values (a fresh clone, or the demo's settings have moved to its folder), the switch and the way back fail at the moment they are needed. I did not open `.env`, so I do not know what this PC has, and the switch was not tried. | Add `--env-file .env.test` to every plain `docker compose` command in the guide, as lines 273 and 307 already do. Try `docker compose ... stop` and `start` once before the switch. | New |
| R-02 | Minor | fairshare/question_checks.py > `NOT_A_PRICE`, line 16 | A case number is skipped only if it has one or two digits. The guide itself suggests starting case numbers at 101 for a reused bot. "How much do I pay for case 105?" then counts 105 as a price that the model did not copy, and the resident gets the refusal. BR13.11 says a number after "case" is not a price. The only test uses "case 12". It fails safely: no wrong share is shown. | Let `case(s)` take longer numbers, keeping the two-digit limit for apartments, and add a test with a three-digit case number. | New |
| R-03 | Minor | fairshare/open_work.py > `timer`, lines 58-64, and `_texts_to_ask`, lines 233-243 | The timer works only on the oldest text in the list. The list also holds decided fault texts that need no model, which `_texts` already handles. If one of these keeps failing (for example the tables refuse its report every time), it stays first: the timer never sorts or answers a later text, and the `elif` never finds a payer for a waiting case. Texts that fail while being sorted are not affected, because their three tries are counted. No such permanent failure was reproduced. | Offer the model slot only to texts that need a model (new texts and document questions), or move a text that failed to the back. | New |
| R-04 | Minor | experiment/runs.py > `Experiment._begin`, lines 194-215; experiment/report.py line 29 | The fingerprint of the answers is saved per OpenAI model folder. After seeing the results, the answers can be edited and the experiment started with another model name: it is accepted, the local model and rules run again against the new answers, and its page still says the right answers were decided before the first start. BR15.3 says answers must not change after the first start. | Compare the answers, reports and clauses with every earlier `start.json` under `results/`, or keep one fingerprint of them beside `spending.json`. | New |
| R-05 | Minor | aidlc/spaces/default/intents/261230-full-version/construction/u3-questions-and-experiment/code-generation/code-summary.md > Test results and Not run yet | I ran only the U3 commands. The figures of 1394 passed, 96.92% coverage and 113 flow and script tests were not run again here. As the summary also says, the new test copy and experiment images were never built, and the backup override with `build: !reset null` was never tried. | Weigh these as unverified at approval. Run the full suite, and build the experiment image (`check` costs nothing) before the switch. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `docker compose -f compose.test.yaml run --rm --build fast pytest tests/u3 -m "not nocodb"` | PASS: 331 passed, 3 deselected | Includes the stop-after-every-save tests of U3. |
| `docker compose -f compose.test.yaml run --rm --build full pytest tests/u3 -m nocodb` | PASS: 3 passed, 331 deselected | Storage and whole way against a real NocoDB. |
| `node --test "flows/tests/u3/*.test.mjs" "scripts/tests/*.test.mjs"` | PASS: 29 passed, 0 failed | The scripts refuse the demo; checked with a stand-in for Docker. |
| `docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare experiment tests/u3` | PASS: All checks passed | No style findings. |

### Summary

In the code paths I traced I found no way to lose a fault, open a second case, send a second reply or show another apartment's data, and the experiment sends no model the expected answers or groups. The one thing to fix before the switch is the guide's `docker compose` commands without `--env-file`; the changed first-release tests I spot-checked (`test_reports.py`, `test_api.py`, `test_stops_and_repeats.py`) keep their purpose.
