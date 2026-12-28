# Integration test instructions

Framework: pytest in Docker and the test runner of Node. No test uses a real account, `.env`, Telegram, n8n, Gemini or Gmail. All data is invented.

## Commands

**Everything, with the coverage of `fairshare/` (floor 80%):**

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests --cov=fairshare
```

**Only the tests with a real NocoDB:**

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests -m nocodb
```

**The flows:**

```bash
node --test "flows/tests/**/*.test.mjs"
```

## What is tested where parts meet

| Boundary | Tests |
|---|---|
| Service, private store and NocoDB: the whole way over HTTP, with a hard stop | `tests/u1/test_whole_way.py`, `tests/u2/test_whole_way.py` |
| The same storage tests against memory and NocoDB | `tests/u1/test_record_store.py`, `tests/u2/test_storage.py` |
| Backup, and restore into an empty copy | `tests/u1/test_whole_way.py`, `tests/u1/test_record_store.py` |
| A stop after every single save, and the same request twice | `tests/u1/test_stops_and_repeats.py`, `tests/u2/test_stops.py` |
| n8n and service: the calls E1 to E8, on both sides | `tests/u1/test_api.py`, `tests/u2/test_api.py`, `flows/tests/` |
| The alert is written in the flow and read in the service | `flows/tests/u2/alert-samples.json`, used by both sides |
| Google and Gmail, with a stand-in | `tests/u2/test_mailer.py` |

## Piece 1 and piece 2 together

- Sign-in (piece 2), then report, price and shares (piece 1), then changed shares (piece 2): `tests/u2/test_whole_way.py`.
- A backup of piece 1 is refused by piece 2 with a clear reason: `tests/u2/test_storage.py`.
- Where piece 2 replaces a rule of piece 1, the old test was changed. The list is in the code summary of piece 2.

## Only the live test can show

Real Telegram, n8n 3.7.6, Gemini, Google and Gmail. The steps are the demo table in `docs/running-fairshare.md`.
