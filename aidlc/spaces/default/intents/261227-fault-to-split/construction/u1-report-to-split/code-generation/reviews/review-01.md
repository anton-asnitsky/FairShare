## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-28T09:56:08Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | fairshare/conversation_router.py > finish_presses (lines 339-349), with _first_time (lines 130-132) and flows/src/code/not-saved-text.js (lines 3-4) | A button press that fails because the tables are down is kept as open and carried out later, although the committee head was told "Not done, please press again". Reproduced: Confirm pressed during a tables outage failed (0 charges); the next timer call wrote 10 charges, moved the case to decided and prepared the resident's decision message. Also reproduced: Reject pressed during an outage failed; the head's next press, Approve, first carried out the old Reject, so Approve was refused and the case ended rejected, which is final. The code plan (R-13) asks the timer to finish a stopped press, but the functional spec (workflow 9) says a press of which nothing was saved is finished as not saved, and the message the head reads says the same. | Decide which is right and make the two agree. Either replay only a press whose action already counts (proposal approved, case rejected or closed, split confirming) and close the others as not saved; or keep the replay, change the "Not done" message and the setup guide to say the press may still be carried out, and send a message when it is. Add a test with a tables outage (not a crash after a save) for Confirm and Reject. | New |
| R-02 | Minor | fairshare/outbox.py > collect (lines 91-119) | A message waiting after a failed send no longer holds back later messages to the same chat, so they overtake it. Reproduced: the proposal got outcome retry, Reject was then pressed, and the next collect returned only the "rejected" confirmation; the proposal arrives a minute or more later with live-looking buttons. The functional spec (workflow 10, step 2) says messages are sent in the order created for that chat. | Treat a chat as busy while an older message for it is still waiting for its retry time, or record that overtaking is accepted. | New |
| R-03 | Minor | flows/src/code/alert-text.js (line 8) and flows/src/code/not-saved-text.js (line 10) | Resident text in the emergency alert and in the "not saved" notice is only HTML-escaped. Telegram still turns web addresses, /commands and @names into clickable links in the committee head's chat; a message such as "fire, see evil.example/x" from an account that is not signed in reaches the head as a live link. The service's own proposal breaks these (texts.as_data), and BR4.10 asks for text without links. | Apply the same invisible breaks as texts.as_data in shared.js to the resident's text in both flow messages, and add a flow test with an address and a command. | New |
| R-04 | Minor | docs/running-fairshare.md > Set up once, step 1 and step 5 | The guide cannot be followed strictly in order: step 1 says to read your account number from "the Telegram Trigger in n8n", but no flow with that trigger exists until the import in step 5. It also never says to create the Telegram bot credential in n8n before step 5.3 asks to choose it. | Add the steps: create the Telegram credential, then add a temporary flow with a Telegram Trigger to read the number, then delete it before publishing the four flows. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| pytest tests/u1 -m "not nocodb" | PASS: 380 passed, 19 deselected | Logic, private store, crash and repeat tests pass |
| pytest tests/u1 -m nocodb | PASS: 19 passed, 380 deselected | Storage, backup and whole way pass on the throwaway NocoDB |
| pytest tests/u1 --cov=fairshare | PASS: 399 passed; total coverage 95.21%, floor 80% | Confirms the figure in the code summary |
| node --test flows/tests/u1 | PASS: 37 passed, 0 failed | The flows run in the project's own emulator, not in n8n |
| ruff check fairshare tests/u1 | PASS: All checks passed | |
| node flows/build.mjs --check | PASS: exit 0 | Finished flow files are up to date |

### Summary

The money, repeat and crash paths held up, and all checks pass. The main thing to weigh before approval is that a button press reported to the committee head as not done can still be carried out later, including an irreversible confirm or reject. Not verifiable here and left for the live test: the node settings inside real n8n and the shape of the Gemini request.
