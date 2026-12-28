# Security test instructions

The tests run with the full test command in `integration-test-instructions.md`. The leak check is a command of its own:

```bash
node scripts/check-leaks.mjs --history
```

On the PC of the committee it also looks for the real values in `.env` and `private/`. It names the place, never the value.

## What is tested

| Topic | Target | Tests |
|---|---|---|
| A wrong or missing secret | NFR1 | `test_api.py` of both pieces, `flows/tests/u1/files.test.mjs` |
| Another account presses or types | NFR2 | `test_decisions.py`, `test_corrections.py` |
| Instructions in a report or a clause | NFR3 | `test_reports.py`, `test_suggestion.py`, `test_cases.py` |
| Keys, addresses and numbers in Git | NFR4 | The leak check, `flows/tests/u1/leak-check.test.mjs` |
| Codes and keys in logs and saved runs | NFR5 | `test_sign_in.py`, `test_whole_way.py`, `flows/tests/u1/files.test.mjs` |
| Sign-in: tries, age, repeats, unknown addresses | FR3.1 to FR3.5 | `tests/u2/test_sign_in.py` |
| Google access limited to sending | NFR7 | `tests/u2/test_mailer.py` |

## Reviews

Both pieces also had a security review of the code. Their findings and fixes are in the two code summaries.
