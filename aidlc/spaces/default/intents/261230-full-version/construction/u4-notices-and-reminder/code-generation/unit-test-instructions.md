# Test instructions: U4, notices and reminder

Strategy: Standard, 5 to 8 tests for each component that changes, plus storage, crash and end-to-end tests. Notices have more, because a mistake there reaches every resident. The tests of a layer are written directly after that layer.

## Setup

- Docker Desktop must be running. The test image, `compose.test.yaml` and the test runners of part 1 are used without a change.
- The flow tests use the test runner built into Node.
- No test reads `.env` or `private/`, uses a real account, or calls Telegram, n8n, Google, Gmail, OpenAI, Gemini or Ollama.

## Commands

Run each from the project folder, exactly as written. They can run before the first new test exists, except that a folder without tests is reported as "no tests".

**1. Fast tests, for use while building.** Logic, SQLite, crash and repeat tests.

```bash
docker compose -f compose.test.yaml run --rm --build fast pytest tests/u4 -m "not nocodb"
```

**2. Tests with a real NocoDB.** Storage, backup and end-to-end tests.

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u4 -m nocodb
```

**3. Flow tests.** The new buttons, and an own notice with an emergency word, through the finished n8n files.

```bash
node --test "flows/tests/u4/*.test.mjs"
```

**4. Code style.**

```bash
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare tests/u4
```

The earlier tests in `tests/u1`, `tests/u2`, `tests/u3` and the flow and script tests must also stay green. Where a rule is replaced (BR13.15, BR16.3) or a list of tables, buttons or messages grows, its test is changed to the new rule. The code summary lists each such test.

## Coverage

- Project floor: 80% of the code lines of `fairshare/`, set in `pyproject.toml`. Build and Test measures it on all tests together, and GitHub does so for each pull request. It is never lowered.
- Measuring it for this unit is a command of its own, because the floor can make it fail:

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u4 --cov=fairshare
```

- Targets of this unit: every rule from BR17.1 to BR20.1 has at least one test that names it, and every row of the design's scenario table is covered. BR20.2, the ten drafts with the real model and the phone test are done by hand and written down.

## What is replaced in tests

| Real part | In tests |
|---|---|
| NocoDB tables | The memory copy; the storage tests run against both |
| Private store | Real SQLite in a temporary folder |
| The everyday model | Recorded replies: a good draft, a digit, an amount, a link, a name, an apartment, a payer, an empty and a too long text, busy, slow, used-up credit, a refused key |
| Time | A clock that the test moves: 09:00 in winter and summer time, both days of the clock change, 24 hours, 30 minutes, 2 minutes |
| Telegram and n8n | The exchanges as the flows send them, with delivered, failed and lost results |
| A crash | The storage stops after save number 1, 2, 3 and so on. A new service then starts on the same data, and the end result is compared |

The checks of the words, the length, the list of recipients, the waiting time and the fixed texts are never replaced.

## Test data

- The invented building, documents, rules and residents from `fairshare/data/`, with up to ten signed-in residents.
- Invented account numbers that are clearly not real, and addresses that end in `.example`.
- Each test starts with empty stores. The tests never use the demo data or a running FairShare.
