# Test instructions: U2, sign-in, corrections and exceptions

Strategy: Standard, 5 to 8 tests for each component that changes, plus storage, crash and end-to-end tests. CaseManager has more, because most new rules are there. The tests of a layer are written directly after that layer.

## Setup

- Docker Desktop must be running. The test image, `compose.test.yaml` and the test runners of U1 are used as they are.
- The flow tests use the test runner built into Node.
- No test reads `.env` or `private/`, uses a real account, or calls Telegram, n8n, Gemini, Google or Gmail.

## Commands

Run each from the project folder, exactly as written. They can run before the first new test exists, except that a folder without tests is reported as "no tests".

**1. Fast tests, for use while building.** Logic, SQLite, crash and repeat tests.

```bash
docker compose -f compose.test.yaml run --rm --build fast pytest tests/u2 -m "not nocodb"
```

**2. Tests with a real NocoDB.** Storage, backup and end-to-end tests.

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u2 -m nocodb
```

**3. Flow tests.** They run the code taken from the finished n8n files.

```bash
node --test "flows/tests/u2/*.test.mjs"
```

**4. Code style.**

```bash
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare tests/u2
```

The tests of U1 in `tests/u1` and `flows/tests/u1` must also stay green. Where a rule of U1 is replaced, its test is changed to the new rule, and the code summary lists each such test. The approved verification command runs both units together.

## Coverage

- Project floor: 80% of the code lines of `fairshare/`, set in `pyproject.toml`. Build and Test measures it on all tests together, and GitHub does so for each pull request. It is never lowered.
- Measuring it for this unit is a command of its own, because the floor can make it fail:

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u2 --cov=fairshare
```

- Targets of this unit: every rule of this unit has at least one test that names it, in the service or in the flows, and every row of the design's scenario table is covered.

## What is replaced in tests

| Real part | In tests |
|---|---|
| NocoDB tables | The memory copy; the storage tests run against both |
| Private store | Real SQLite in a temporary folder |
| Gemini, both models | Recorded replies: a good suggestion, no clause, an invented quote, a quote with one word changed, busy, slow, and the free limit used up |
| Google and Gmail | A stand-in that records what is sent and can refuse, be slow, or report an ended sign-in |
| Random codes | A source with fixed codes; one test uses the real source |
| Time | A clock that the test moves: 10 minutes, 30 minutes, one hour, 14 days |
| Telegram and n8n | The exchanges E1 to E8 as the flows send them; for the flow code, an invented input |
| A crash | The storage stops after save number 1, 2, 3 and so on. A new service then starts on the same data, and the end result is compared |

Calculations, rules, the quote check and case states are never replaced.

## Test data

- The invented building, documents, rules and residents from `fairshare/data/`, the same as in the demo.
- Invented account numbers that are clearly not real, and addresses that end in `.example`.
- Each test starts with empty stores. Each run against NocoDB creates its own base and throws it away.
- The tests never use the demo data or a running FairShare.
