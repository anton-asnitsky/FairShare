# Code summary: U2, sign-in and exceptions

All 20 plan steps are built. Piece 2 has not been tried live, and nothing of it is committed. The demo copy still runs piece 1 with the place fix.

## Files

| Path | Content |
|---|---|
| `fairshare/case_manager/` | New: `corrections.py` (Correct), `joining.py` (similar reports), `shares.py` (changed shares), `payers.py` and `proposals.py` (who pays), `emergencies.py`, `progress.py` |
| `fairshare/` | New: `mailer.py` and `google_signin.py` (codes by Gmail), `suggester.py` (AI suggestion), `waiting.py` (awaited values). Sign-in is in `identity.py`; most other modules changed |
| `flows/src/`, `flows/ready/` | The five flows. The finished files moved from `flows/u1/` to `flows/ready/` |
| `scripts/` | New: `google-signin.ps1`. Setup, loading and the leak check also cover the new private values |
| `tests/u2/`, `flows/tests/u2/` | The tests of U2 |
| `docs/running-fairshare.md` | Google, addresses, the new demo, the change from piece 1 to piece 2 and the way back |

`source-manifest.json` lists every file.

## Key decisions

- **The place is never guessed.** The model no longer gets the sender's apartment, and a place counts only if the report names it.
- **A change counts from one save.** Correct and Change shares are collected in a private draft, so a stop cannot apply half of a change.
- **No call to a model or to Gmail happens inside the store lock.**
- **Codes and addresses** are kept only as keyed fingerprints. The replies for known and unknown addresses are the same, and emails leave in the background.
- **AI suggestion:** it gets place, fault and the clauses in force. It counts only if its quote stands in the named clause. Its own reason is cleaned, marked as the model's words and shown only to the committee head.
- **Piece 2 has its own Docker project, `fairshare-2`.** The data of piece 1 stays untouched, and going back means starting the old project from its tag.

## Tests

Run on 28 December 2026 on the final code, with the approved command.

| Test | Result |
|---|---|
| All Python tests, with memory, SQLite and a real NocoDB | 1060 passed |
| Coverage of `fairshare/` | 96.70%, floor 80% |
| Flow tests | 83 passed |
| Finished flow files up to date, code style | Passed |
| Leak check of all files and the Git history, also against the real private values | No leak in 634 files |

Stops are tested at every single save of workflows 12 to 18. In addition, the backend lead ran 360 random runs of up to 110 steps and found no problem in the shares, charges or cases. That script was a one-time check and is not part of the project.

After the design check only the guide and this summary changed: the way back to piece 1 needs a Git tag `piece-1` that includes the place fix. It is made with the commit, once Anton approves that.

## Tried with the real models, invented data only

| Model | Result on 28 December 2026 |
|---|---|
| Everyday model, reading reports after the place fix | 27 of 28 right, one without an answer because of the free limit |
| Larger model, Gemini 3.8 Flash, suggesting who pays | 11 attempts, no answer: too slow, overloaded, then the free limit of 20 calls a day |
| Everyday model, Gemini 3.5 Flash-Lite, suggesting who pays | 5 questions, twice each: all 10 right, in 1 to 7 seconds |

## Reviews

- **Backend lead:** no wrong share or sum, no stuck case, no lost or doubled decision. Two findings fixed.
- **Security:** nothing critical or high. One medium and three low findings fixed; one low finding is partly open (see below).

Fixed after the reviews:

- A resident's text is shown in one line, so it cannot imitate "Payer:" or "Source:".
- An old Cancel of the price question no longer ends a correction.
- `FAIRSHARE_FIRST_CASE_NUMBER` has no default, so a forgotten value cannot let old buttons reach new cases.
- The email says that nobody ever asks for the code.
- The model's reason cannot look as if its quotation had ended.

## Deviations from the plan and the design

- **The default model for suggestions is the everyday one**, not Gemini 3.8 Flash as in `docs/technical-environment.md`, FR7.2 and BR7.6. The larger one stays a setting. Anton confirmed this on 28 December 2026. NFR18 asks for five attempts with the real larger model by 5 January; it gave no answer in 11, so NFR18 is still open.
- **When both the alert and the saving of an emergency fail**, the notice names no button and asks the committee head to report the fault. Anton confirmed this on 28 December 2026.
- **At most 10 emails with a code go to one address in an hour**, whoever asks. The design limits only each Telegram account. Someone who keeps asking can therefore block the sign-in of one resident for a while.
- **Correct, reason and price:** the old Cancel of the price is refused during a change; BR8.22 did not name it.
- **The change from piece 1 to piece 2** uses a separate Docker project instead of emptying the old tables.
- **Google is "In production"**, so a second sign-in on 12 January is not needed; a test email on that day is enough.
- **An address must be plain ASCII** to be loaded, because the emails go only to such addresses.

## Changed tests of piece 1

| File | Reason |
|---|---|
| `test_ai_assistant.py`, `test_whole_way.py` | The place fix; the start of the process is shared with the U2 tests |
| `test_settings.py` | New settings |
| `samples.py`, `test_model.py`, `test_record_store.py` | The record `Draft`, table version 2, a code without a resident |
| `test_api.py`, `test_decisions.py`, `test_messages.py`, `test_reports.py` | New buttons (BR8.13, BR9.4), no Approve on an unclear proposal, new kinds of messages (BR10.7), the text that asks for the address (BR3.4) |
| `test_reports.py`, `test_decisions.py`, `test_stops_and_repeats.py` | Equal reports now join (BR6.1) |
| `test_building.py` | Messages go to the account linked last (BR3.8) |
| Flow tests `run-flow.mjs`, `files.test.mjs`, `messages.test.mjs` | `/emergency`, the button on the alert (BR5.6, BR5.9), the new folder |
| `leak-check.test.mjs`, `trace.test.mjs` | New private values; rules that U2 replaces are left out |

## Not executed

- **A real Google sign-in and a real email.** Google was replaced by a stand-in.
- **The new flows in n8n 3.7.6**, with 12 buttons.
- **Whether Telegram returns the alert text** with a press on "Open a case". If not, only emergencies that could not be saved are affected.
- **The PowerShell scripts as a whole.** `setup.ps1` ran on invented files; `google-signin.ps1` was only checked for syntax, and its program ran in a container.
- **Backup and restore of a running copy** of piece 2. The commands behind them ran against a real NocoDB.
- **Speed (NFR12).**

## Known limits

- A press that was cut off before anything was saved is closed as "not saved" and must be pressed again.
- An old Cancel of one kind of change can end another unfinished change of the same case. Nothing decided is affected.
- A report that joins within the last minute before an approval can count as "after the decision". The committee head still sees it.
- A thank-you that names a place and a fault can open an "unclear" case that a real report then joins. Correct solves it.
- An emergency whose saving failed gets the time of the press, not of the message.
- If the service stops between saving a code and sending it, the resident asks again.
- The example with ₪4,400 in workflow 17 of the design has wrong shares: apartments 3 and 4 pay ₪350 each, not ₪450. The code and the guide are right.

- The earlier account gets no notice when another account signs in for the same apartment. Whoever does that needs access to the resident's email first.

## Decided with the approval

Anton approved piece 2 on 28 December 2026 and decided:

- The everyday model suggests who pays, and the emergency notice stays as built.
- The missing notice to the earlier account stays a known limit.
- `.gitignore` also names `client_secret*.json`, `google-signin*.json` and `addresses*.json`.
