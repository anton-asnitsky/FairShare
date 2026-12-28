# Test results

Run on 28 December 2026 on the published code, commit `bb31786`, on the PC of the committee.

## Build

| Step | Result |
|---|---|
| Test image | Built |
| Finished flows equal to their source | Passed |
| Code style, ruff | Passed |

## Tests

| Command | Passed | Failed | Skipped |
|---|---|---|---|
| Fast tests of U1 | 440 | 0 | 0 |
| Fast tests of U2 | 598 | 0 | 0 |
| All Python tests with a real NocoDB, with coverage | 1060 | 0 | 0 |
| Flow tests of U1, in Node | 53 | 0 | 0 |
| Flow tests of U2, in Node | 30 | 0 | 0 |

The 1060 tests include the 440 and the 598, and 22 more that need NocoDB. The commands are in the test instructions of the two pieces and in `integration-test-instructions.md`.

The flow tests run the code of the flows in Node, not in n8n.

## Coverage

`docker compose -f compose.test.yaml run --rm full pytest tests --cov=fairshare`, exit code 0: **96.70%** of the lines of `fairshare/`, floor 80%.

## Other checks

| Check | Result |
|---|---|
| Leak check of 628 files and the Git history, also against the real values of this PC | No leak |
| GitHub, pull request 7: service with NocoDB, flows, secrets | All three passed |

## Live test

| Part | Result |
|---|---|
| Piece 1 with real Telegram, n8n 3.7.6 and Gemini | Passed on 28 December 2026, after the place fix |
| Piece 2 | Not done yet |

## Real models, invented data

| Model | Result |
|---|---|
| Gemini 3.8 Flash, the larger one: who pays when no rule fits | 11 attempts, no answer: too slow, overloaded, then the free limit of 20 calls a day |
| Gemini 3.5 Flash-Lite, the everyday one: the same five questions, twice | 10 of 10 right, in 1 to 7 seconds |

## Open targets

No test failed. Two targets have no proof yet:

- **NFR12, speed:** needs the live copy with real Telegram and n8n. The measurement is described in `performance-test-instructions.md`.
- **NFR18, five trials with the larger model by 5 January 2027:** the five questions were tried, and the attempts are recorded above, but no answer came. A new attempt on another day costs nothing.
