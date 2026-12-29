# Test results

Run on 28 December 2026 on the published code, commit `bb31786`, and again on 29 December after the fix of Deliver, on the PC of the committee.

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
| Flow tests of U1, in Node | 54 | 0 | 0 |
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
| Piece 2 with the test bot, n8n, Gemini and Gmail, on 29 December 2026 | Done, with one finding and the gaps below |

What the stored records of the test copy show for piece 2:

| Step | Result |
|---|---|
| Sign-in with a code by email | Done, 15:32 to 15:37 UTC. Gmail took the email at 15:32. It never showed up in the mailbox, which belongs to another service and may not show every email. The right code was typed at 15:37; where it was read is not confirmed. In the retest with another, ordinary mailbox the code arrived in the inbox, not in Spam, within the same minute, 16:25 UTC, and the sign-in worked |
| A second equal report joins by itself | Shown in the retest at 16:26 UTC: two reports of the leaking garden pipe became one case, number 13. In the first test shares were typed too early, before "Change shares", and were read as a report that is not a fault. That case was corrected to roof and leak, and then joined case 1 |
| Price 4,400, shares of apartments 3 and 4 changed with a reason | As expected: 400 and 300, sum 4,400, ten charges saved |
| Confirm, message to the resident, closing | As expected |
| Confirm pressed a second time | Shown in the retest at 16:32 UTC on case 6: refused, and nothing was charged twice. The ten charges add up to 1,000.00 |
| The parking gate: suggestion of the AI | As expected: marked as a suggestion, clause 7.4 |
| Correct to garden and pests, with a reason | As expected: new proposal "unclear", because no document covers it. The old proposal was refused |
| Gas: safety message, alert, Open a case | Alert and case are saved, so Telegram gives the text back. The safety message is not stored, but a screenshot shows it: message, safety message, alert and case all at 17:48 local time |
| Eight reports for the timing | As expected: the right place, fault and payer each time |
| No saved executions in n8n | As expected: Anton looked after the test, and the lists of all four new flows were empty |

**Finding:** at 15:44 UTC Telegram or n8n failed once to send a message. FairShare sent it again after a minute, as designed, but the button seemed dead for 72 seconds, and the next reply waited behind it. The other steps that send messages try three times within seconds; the step in Deliver does not.

**Fix, 29 December 2026, in use since the retest:** the send steps in Deliver now try up to three times, one second apart. n8n repeats a whole step with all its messages, so the service now hands over one message at a time; otherwise others would get a message twice. The next message follows in the same run, about 0.3 seconds later. Alerts and safety messages do not pass through Deliver. Anton agreed to this fix on 29 December; it was made in this step, without going back to the code step. After the fix all 1060 Python tests, with 97% coverage, and all 84 flow tests passed.

**Manual data change for the test:** FairShare has no way to sign out. To try the email with another mailbox, the one link of apartment 4 was removed by hand from the test copy, after a backup. All cases, proposals, shares, charges, events and reports, and the Google sign-in, were the same before and after.

**Independent review of the fix:** ready. One major finding, the order of the update, is now in the guide: start the new service first, then import Deliver. A wrong comment was corrected. Three small points stay as they are:

- The design of piece 1 still says "up to 20 waiting messages" and does not name the quick tries.
- If Telegram takes a message but its answer is lost, that message can arrive up to three times.
- A message that can never be delivered costs about 2 seconds at each of its later tries, before newer messages.

### Reply times

From sending until Telegram took the reply, from the stored times. For typed messages the clock of the PC was corrected by 2.0 seconds, measured after the test; Telegram gives whole seconds only. The last hop to the phone is not covered, nor the safety message.

| Kind | Within the target | Slowest |
|---|---|---|
| Replies without an AI model, 5 seconds | **22 of 25 (88%)**, target 90% | 73, 65 and 10 seconds; the others at most 2.8 |
| Proposals for new fault reports, 30 seconds | **10 of 10** | 13.7, 8.5 and 5.8 seconds |

The first two slow replies are the finding above. The third is the very first message to the new bot; its cause is not known. Not counted: the text that was no fault (3.2 seconds) and the proposal after the correction (4.0 seconds).

Retest on 29 December 2026, 16:25 to 16:36 UTC, with the new service: **15 of 16 (94%)** replies without an AI model within 5 seconds. The slow one took 8.2 seconds, the others at most 3.9. Two reports took 2.9 and 11.5 seconds. In both tests together it is 37 of 41 (90%). Anton confirmed that the new Deliver was published before the retest.

Forty plain connections from this PC to Telegram, with nothing sent: one broke off and one took 3.3 seconds. So the line is the likely cause of slow and failed sends, which is not proven.

## Real models, invented data

| Model | Result |
|---|---|
| Gemini 3.8 Flash, the larger one: who pays when no rule fits | 26 attempts on two days, no answer: overloaded, too slow, or the free limit of 20 calls a day used up |
| Gemini 3.5 Flash-Lite, the everyday one: the same five questions, twice | 10 of 10 right, in 1 to 7 seconds |

## Open targets

No automated test failed. One target was missed at first and is met after the fix, and one has no proof yet:

- **NFR12, speed: met after the fix.** Proposals 10 of 10. Replies without an AI model 22 of 25 before the fix and 15 of 16 after it. The margin is small, because the line to Telegram is sometimes slow.
- **NFR18, five trials with the larger model by 5 January 2027:** the five questions were tried, and the attempts are recorded above, but no answer came. A new attempt on another day costs nothing. On 29 December 2026, shortly after 15:00 UTC, the five questions were asked again, twice each: all 10 calls ended with "high demand" (503), after 1 to 46 seconds. At about 16:40 UTC they were asked once more: four calls ended the same way, and one gave no answer within 75 seconds. That makes 26 attempts on two days without one answer. **Accepted by Anton as an open gap on 29 December 2026.** FairShare uses the everyday model.
