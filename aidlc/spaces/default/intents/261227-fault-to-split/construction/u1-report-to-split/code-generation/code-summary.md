# Code summary: U1, from report to split

All 18 plan steps are built. Nothing has been tried live, and nothing is committed.

## Files

| Path | Content |
|---|---|
| `fairshare/` | The Python service: one module for each component, plus `case_manager/`, `record_store/` and the invented data in `data/` |
| `flows/src/`, `flows/build.mjs` | Source of the five n8n flows and the script that builds them |
| `flows/u1/demo/`, `flows/u1/test/` | The finished flows for the demo bot and the test bot |
| `tests/u1/`, `flows/tests/u1/` | Tests |
| `scripts/` | Set up, start, load, back up, restore, leak check |
| `compose.yaml`, `compose.test.yaml`, `Dockerfile`, `pyproject.toml`, `constraints.txt`, `.dockerignore`, `.env.example` | How it is built and run; versions are pinned |
| `.github/workflows/tests.yml` | Runs all tests, the coverage floor and the leak check for each pull request |
| `docs/running-fairshare.md` | Set up, import the flows, demo, repair |
| `.gitignore` | Changed: `private/` and `backups/` added |

`source-manifest.json` lists every file.

## Key decisions

- **One writer:** a lock file and an owner mark in the tables stop a second service on the same data. Loading, backup and restore therefore stop the service first.
- **NocoDB sign-in:** each sign-in ends the earlier ones of the same user, so the service signs in only to create an API token. It keeps its last few tokens and removes older ones.
- **Messages that were never saved** are closed as "not saved" only after one minute, so that a repeat from n8n still works after a restart.
- **AI reading:** answers are limited to the fixed lists, no tools, at most 20 seconds, key only in a header.
- **Flows:** generated from source, without account numbers or credentials. Those are chosen by hand after the import.
- **The committee head's number** is read from `COMMITTEE_HEAD_TELEGRAM_ID`, the name that was already in `.env`.

## Changes after the review

Anton approved these on 28 December 2026.

- **A button press with nothing saved never takes effect later.** This follows workflow 9 of the design. The last sentence of R-13 in the plan no longer holds for such a press. The committee head is asked to look at the case and press again if needed.
- **Messages to the committee head are retried** at least every 30 minutes, always to the current number.
- **Order:** an older message holds back its chat for its first three failed tries (7 minutes).
- **Timer:** each case is one change of its own, and finished cases are skipped.
- **AI calls** that were given up are cancelled.
- **Failed deliveries** are logged, and the committee head gets one notice after three failed rounds in a row.
- **Fifth flow, `FairShare: Problem`:** not in the plan. It sends a fixed text when the Messages flow stops with an error. Only `flows/build.mjs` and the guide mention it.
- **Texts of residents** contain no clickable links in the alert and in the "not saved" notice.
- **Guide:** steps in working order, with the n8n settings that an import drops.

## Tests

Rerun on 28 December 2026, after the last change.

| Test | Result |
|---|---|
| Fast tests: logic, private store, crashes, repeats | 415 passed |
| With a real NocoDB: storage, backup, whole way | 19 passed |
| Flow tests | 52 passed |
| Code style | Passed |
| Coverage of `fairshare/` | 95.20%, floor 80% |
| Leak check of all files and the Git history, also against the real private values | No leak |

## Written but not executed

- **The GitHub workflow:** it runs only after a push.
- **The flows inside n8n:** they were tested in an emulator, not in n8n. Import, buttons, timeouts and the outage counter need the live test.
- **Telegram:** no real call was made.
- **Gemini:** the tests use recorded replies. Outside the tests, Gemini 3.5 Flash-Lite read two invented reports correctly.
- **`compose.yaml` as a running copy, and `start.ps1`:** checked, but not started. `load.ps1`, `backup.ps1` and `restore.ps1` ran against a stand-in for Docker; the commands behind them ran against a real NocoDB.
- **Speed (NFR12):** not measured.

Known gap: nothing is logged if the table `fairshare_log` is missing, or if the report of a delivery fails. In the second case a message can arrive twice.

## Deviations from the plan

- Extra files: `constraints.txt`, `logs.py`, `service.py`, `open_work.py`, `scripts/common.ps1`, `scripts/check-leaks.mjs`.
- The secret scan is an own script. It knows fewer kinds of secrets than a ready-made scanner.
- The hard stop is tested by killing the service process inside the test container.
- **`/start` from a linked account is ignored.** The design does not mention it. Without this, pressing Start in the bot opened an "unclear" case.

## Choices the design left open

- The safety message names the numbers 102 (fire), 101 (ambulance) and 100 (police). Anton confirmed them.
- If one resident has several accounts, messages go to the one that was linked first.
- Moving an account to another resident needs a new, empty copy.
- If another account presses a button while the service is down, the committee head is asked to look at the case and press again if needed.
