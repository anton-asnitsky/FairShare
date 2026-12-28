# Test instructions: U1, from report to split

Strategy: Standard, 5 to 8 tests for each component, plus storage, crash and end-to-end tests. CaseManager has more, because most rules are there. The tests of a layer are written directly after that layer.

## Setup

- Docker Desktop must be running. Nothing else has to be installed for the Python tests: pytest, pytest-cov and ruff are in the test image.
- The flow tests use the test runner built into Node, which is already on this PC.
- `compose.test.yaml` defines two test services. `fast` uses the memory copy and SQLite. `full` also starts a throwaway NocoDB that has no volume and no open port.
- No test reads `.env`, uses a real account, or calls Telegram, n8n, Gemini or Gmail.

## Commands

Run each from the project folder, exactly as written.

**1. Fast tests, for use while building.** They contain the logic, SQLite, crash and repeat tests.

```bash
docker compose -f compose.test.yaml run --rm --build fast pytest tests/u1 -m "not nocodb"
```

**2. Tests with a real NocoDB.** They contain the storage, backup and end-to-end tests.

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u1 -m nocodb
```

**3. Flow tests.** They run the code taken from the finished n8n files.

```bash
node --test "flows/tests/u1/*.test.mjs"
```

**4. Code style.**

```bash
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare tests/u1
```

Command 1 can already be run after step 2 of the plan, before the first real test exists.

## Coverage

- Project floor: 80% of the code lines of `fairshare/`, set in `pyproject.toml`. Build and Test measures it on all tests together, and GitHub does so for each pull request. It is never lowered.
- Measuring it for this unit is a command of its own, because the floor can make it fail:

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u1 --cov=fairshare
```

- Targets of this unit: every rule from BR1.1 to BR11.12 has at least one test that names it, in the service or in the flows. The tests in Python and in Node together cover the scenarios in the design.

## What is replaced in tests

| Real part | In tests |
|---|---|
| NocoDB tables | The memory copy, which checks the same columns and values. The same storage tests run against both, so it cannot be more forgiving |
| Private store | Real SQLite in a temporary folder |
| Gemini | Recorded replies, also busy, slow, refused and unusable ones |
| Time | A clock that the test moves, so nobody waits 30 minutes |
| Telegram and n8n | The calls E1 to E7 as the flows send them; for the flow code, an invented input |
| A crash | The storage stops after save number 1, 2, 3 and so on. The test then starts a new service on the same data and compares the end result |

Calculations, rules and case states are never replaced.

## Test data

- The invented building, documents, rules and residents from `fairshare/data/`, the same as in the demo.
- Invented account numbers that are clearly not real. No real name, address, email or Telegram number.
- Each test starts with empty stores. Each run against NocoDB creates its own base and throws it away.
- The tests never use the demo data or a running FairShare.
