# RAID Log: FairShare first release

Risks, assumptions, issues and dependencies for the release described in `intent-statement.md`. `Q1` to `Q8` are the confirmed answers in `feasibility-questions.md`. Likelihood and impact are judgements, not measurements.

## Risks

| ID | Risk | Likelihood | Impact | What we do about it | Owner |
| --- | --- | --- | --- | --- | --- |
| R1 | The work does not fit the time Anton has (Q7, Anton's update, 27 December 2026) | Medium | High | The shorter plan Anton chose, grouped questions, and full days on 28 to 30 December and weekends | Anton, product lead |
| R2 | The connections fail when put together: n8n cannot reach the Python service or the tables, or security software blocks a call | Medium | High | Make one real call through each connection by 2 January, before building on it | Integration lead |
| R3 | A Gemini free limit is too small, with no money to raise it (Q6) | Medium | High | Read the limits in the account first. Use recorded replies in automated tests. Rules and the cost split keep working without Gemini | AI and data lead |
| R4 | A mistake or restart of the shared n8n stops FairShare or Anton's other projects (Q1) | Medium | High | Keep FairShare's flows and keys separate. Export only its own flows as backup. Ask Anton before any restart or upgrade | DevOps lead |
| R5 | NocoDB fails its test on 29 December | Medium | High | Switch to Airtable's free plan (Q5) and count calls | Database lead |
| R6 | Two cases or two sets of charges for one fault | Medium | High | One part of the system writes cases and charges, one at a time, and a repeat changes nothing | Backend lead, database lead |
| R7 | Access to the personal Gmail account expires or is too broad (Q3) | Medium | Medium | Allow sending only, if possible. Test again shortly before the demo | Integration lead |
| R8 | The AI suggestion quotes a real clause that does not apply | Medium | Medium | Try five faults that no rule covers by 5 January. The committee head always decides | AI and data lead |
| R9 | The approval check looks unproven with one Telegram account (Q4) | High | Medium | Add an automated test in which a different, invented account tries to approve and is refused | Integration lead |
| R10 | The PC, internet or a supplier fails during the demo | Low | High | Stop changes on 11 January. Back up, test the restore, and record the backup video by 12 January | DevOps lead |
| R11 | A course rule forbids a tool or limits AI help (Q8) | Low | High | Anton checks by 30 December. Avoid work that is hard to undo until then | Anton |

## Assumptions

| ID | Assumption | If it is wrong | When it is checked |
| --- | --- | --- | --- |
| A1 | Cost is shared by floor area unless the bylaws say otherwise. No lawyer has checked this | The default split is wrong | Not planned; shown as an accepted limit |
| A2 | Telegram can deliver messages to the shared n8n | Messages have to be fetched instead, which is extra work | Connection test, by 2 January |
| A3 | The personal Gmail account allows a separate app to send mail | Another sending account is needed | Connection test, by 2 January |
| A4 | NocoDB runs on this PC without the internet | The tables also depend on the connection | NocoDB test, 29 December |
| A5 | Ollama can be reached from the FairShare service | Document search has to run differently | Connection test, by 2 January |

## Issues

| ID | Issue | Next step | Owner |
| --- | --- | --- | --- |
| I1 | The 29 December checkpoint will probably be a day late | The NocoDB test runs early, as Anton agreed | Database lead |
| I2 | A cutting order inside this release is proposed but not agreed | Ask Anton before any further cut | Anton, product lead |
| I3 | There is no fallback for reading a report when the everyday Gemini model is unavailable | Settle in Requirements Analysis | Product lead, AI and data lead |
| I4 | Several product questions are open, listed in `intent-statement.md` | Settle in Requirements Analysis | Anton |

## Dependencies

| ID | We depend on | For | Needed by | State |
| --- | --- | --- | --- | --- |
| P1 | Telegram bot and the committee head's account number | Reports and approvals | 30 December | Bot ready (Q2); not tested |
| P2 | Gemini key | Reading reports, suggestions | 30 December | Ready (Q2); not tested |
| P3 | Personal Gmail account | Sign-in codes | 30 December | Exists (Q3); access not set up |
| P4 | Shared n8n | All message flows | Now | Running |
| P5 | NocoDB or Airtable | All data | 29 December | Not installed |
| P6 | Invented building documents and about 15 rules | Everything that decides who pays | Before the who-pays work | Not written |
| P7 | Course rules | Confirming tools and AI use | 30 December | Anton checks (Q8) |
