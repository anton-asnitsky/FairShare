# Feasibility Assessment: FairShare first release

Assessed on 27 December 2026 against `intent-statement.md`. The first release is due on 13 January 2027.

Sources: `Q1` to `Q8` are Anton's confirmed answers in `feasibility-questions.md`. "Checked" means it was looked up on this PC or in the supplier's documentation on 27 December 2026. "Assumption" means it has not been tested.

## Verdict

**The product can be built. Anton has since chosen a shorter plan and offered more time, so the schedule can now fit.**

*Updated after approval on 27 December 2026: Anton gives full days on 28, 29 and 30 December and on weekends, and a few days a week otherwise. The three points below describe the plan as it was when assessed; the update after them describes the plan now.*

- **Technically feasible, medium confidence.** The backend, integration, AI, database and DevOps leads each judged their part feasible by 13 January. Nothing has been connected or tested yet.
- **Not feasible with the current plan and time.** 14 more steps come before the first code, and most need at least one reply from Anton, who has a few days a week (Q7). The plan, the scope or both must shrink. Scope Definition is where Anton decides this.
- **The 29 December checkpoint will be missed under the current plan**, because no code can exist by then.

**After the update:** four steps come before the first code instead of 14. The search index, reopening closed cases, and choosing what to do about a different fault in the same place move to 20 January. The 29 December checkpoint will probably be a day late, and the 5 January one is realistic. The connections are still untested.

## Technical viability

| Part | Verdict | Confidence | Main condition |
| --- | --- | --- | --- |
| Rule lookup, exact cost split and quote check | Feasible | High | About 15 rules and the building data are ready |
| Connections between Telegram, Gmail, Gemini, n8n, the tables and the Python service | Feasible | Medium | One real call through each connection works by 2 January |
| Reading a report from free text | Feasible | Medium to high | The Gemini free limit is large enough |
| Who-pays suggestion when no rule fits | Feasible | Medium | Its accuracy has not been measured; "unclear" is an accepted answer |
| Six linked tables | Feasible | Medium to high | NocoDB passes the test below by 29 December |
| Running the demo on this PC | Feasible | Medium to high | The PC, the internet connection and the shared n8n all stay up |

### What is already in place

- This PC has enough memory, disk and processing power. Docker, Ollama and n8n are running. (Checked)
- The model that searches the building documents is installed. (Checked)
- The Telegram bot and the Gemini key are ready. (Q2; the connections are not tested)
- Both Gemini models named in `docs/technical-environment.md` are available, have a free tier and are offered in Israel. (Checked in Google's documentation)

### What is missing

- NocoDB is not installed. (Checked)
- The Python service, the message flows, the invented building documents and the rules do not exist yet. (Checked)
- The course's own rules are not known. Anton checks by 30 December. (Q8)

## Test for NocoDB, due 29 December

NocoDB passes only if all of these are true. Otherwise the project switches to Airtable's free plan (Q5).

- [ ] Six linked tables hold the 10 apartments (880 m² in total) and about 15 rules.
- [ ] n8n and the Python service can each create, read and update a linked record.
- [ ] Two identical requests at the same moment, plus one repeat, leave one case and one set of charges.
- [ ] A price of ₪3,700 reads back exactly.
- [ ] A case still shows version 1 of its rule after version 2 is added.
- [ ] The data survives a restart, and a backup can be restored into an empty copy.

This test needs a little setup work before the planned building steps. Whether to do it early is part of the Scope Definition decision.

## Main risks

The full list is in `raid-log.md`. These four could stop the release:

1. **Too little time for the current plan** (R1). A shorter plan and a smaller scope are needed.
2. **Connections that work alone but fail together** (R2). Test one real call through each early.
3. **A free limit that is too small, with no money to raise it** (R3). Count the calls and use recorded replies in automated tests.
4. **The shared n8n** (R4). A mistake or restart affects FairShare and Anton's other projects.

## Recommendation

Continue to Scope Definition, and decide three things there before anything else:

1. A shorter plan that fits a few days a week.
2. What is cut first if 13 January is at risk. The confirmed cutting order covers only work that is already outside this release.
3. Whether the NocoDB test and the connection tests run early.
