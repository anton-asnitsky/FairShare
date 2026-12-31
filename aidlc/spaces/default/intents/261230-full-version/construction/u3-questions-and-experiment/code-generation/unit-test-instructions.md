# Test instructions: U3, questions and experiment

Strategy: Standard, 5 to 8 tests for each component that changes, plus storage, crash and end-to-end tests. ConversationRouter and QuestionDesk have more, because most new rules are there. The tests of a layer are written directly after that layer.

## Setup

- Docker Desktop must be running. The test image, `compose.test.yaml` and the test runners of the first release are used. Only their names change, so that they never replace an image of the demo.
- The flow and script tests use the test runner built into Node.
- No test reads `.env` or `private/`, uses a real account, or calls Telegram, n8n, Gemini, Google, Gmail, OpenAI or Ollama.

## Commands

Run each from the project folder, exactly as written. They can run before the first new test exists, except that a folder without tests is reported as "no tests".

**1. Fast tests, for use while building.** Logic, SQLite, crash and repeat tests, and the experiment.

```bash
docker compose -f compose.test.yaml run --rm --build fast pytest tests/u3 -m "not nocodb"
```

**2. Tests with a real NocoDB.** Storage, backup and end-to-end tests.

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u3 -m nocodb
```

**3. Flow and script tests.** The resident's two buttons through the finished n8n files, and the refusal to touch the demo.

```bash
node --test "flows/tests/u3/*.test.mjs" "scripts/tests/*.test.mjs"
```

**4. Code style.**

```bash
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare experiment tests/u3
```

The tests of the first release in `tests/u1`, `tests/u2`, `flows/tests/u1` and `flows/tests/u2` must also stay green. Where a rule of the first release is replaced (BR4.1, BR4.6, BR4.8, BR7.7, BR8.20, BR10.7), its test is changed to the new rule, and the code summary lists each such test.

## Coverage

- Project floor: 80% of the code lines of `fairshare/`, set in `pyproject.toml`. Build and Test measures it on all tests together, and GitHub does so for each pull request. It is never lowered.
- Measuring it for this unit is a command of its own, because the floor can make it fail:

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u3 --cov=fairshare
```

- Targets of this unit: every rule from BR12.1 to BR16.4 has at least one test that names it, and every row of the design's scenario table is covered, except the rows that need the real models or two running copies. Those are done by hand and written down.

## What is replaced in tests

| Real part | In tests |
|---|---|
| NocoDB tables | The memory copy; the storage tests run against both |
| Private store | Real SQLite in a temporary folder |
| The everyday model with both providers, sorting and picking a clause | Recorded replies: fault, question, both, neither, unsure, invented words, a clause that was not offered, words of another clause, busy, slow, a used-up limit or credit, and a refused key |
| Ollama, search | Recorded numbers for the clauses and the test questions; also not reachable, slow, and coming back later |
| Ollama and OpenAI, experiment | Recorded replies, also unreadable ones, an outage, a refused key and a used amount of tokens |
| Time | A clock that the test moves: 60 minutes, 24 hours, 30 minutes, 2 minutes |
| Telegram and n8n | The exchanges as the flows send them |
| A crash | The storage stops after save number 1, 2, 3 and so on. A new service then starts on the same data, and the end result is compared |

Calculations, rules, the quote check, the reading of prices, the limits and the score of the experiment are never replaced.

## Test data

- The invented building, documents, rules and residents from `fairshare/data/`, with the new document "House rules".
- The texts used for tests are not the 20 reports of the experiment. A test checks this.
- Invented account numbers that are clearly not real, and addresses that end in `.example`.
- Each test starts with empty stores. The tests never use the demo data or a running FairShare.
