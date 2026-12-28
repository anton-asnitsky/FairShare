# Units of Work: FairShare first release

The first release is built in two pieces. The split follows `requirements.md`, `components.md` and `decisions.md`, and Anton's answers in `units-generation-questions.md`, cited as `[Q1]` to `[Q5]`. No requirement is cut.

| Unit ID | Directory | Name | Kind | Size | Target date |
|---|---|---|---|---|---|
| U1 | `u1-report-to-split` | From report to split | service | XL | 30 December 2026 |
| U2 | `u2-signin-and-exceptions` | Sign-in, corrections and exceptions | service | L | 2 to 3 January 2027 |

**How they are installed:** both pieces are one Python service with its n8n flows, on the same PC and with the same stored data. U2 extends U1 and replaces it in place. The service, not each unit, is what gets installed. [Q1]

## U1: From report to split

**Result:** on Anton's phone, a fault report becomes a proposal, a decision, a price, an exact split and a message to the resident.

**Responsibilities**

- **Setup:** the bot, the data and the flow addresses are settings, so a separate test copy with its own data can run beside the demo. Each set of data has only one copy of the service writing to it. NocoDB and the Python service start with written commands. The invented building, documents and about 15 rules are loaded by a repeatable step. All tables get their final columns, also those that only U2 fills.
- **Residents:** invented residents are linked to a Telegram account by hand. Every other account is refused, and its report is not saved.
- **Reports:** the AI model reads place, fault and urgency. The bot asks "where is it?" once and waits at most 30 minutes, so an old question cannot swallow a new report. A report that is still unclear, or that the model could not read, goes to the committee head.
- **Emergencies:** the fixed safety message and an immediate alert, also for photo captions. [Q2]
- **Rules:** the active rule gives the payer. Without a rule, the answer is "unclear".
- **Decision:** Approve and Reject. An "unclear" case can only be rejected until U2. [Q3]
- **Money:** price, exact split, all shares shown before confirmation, and one set of charges.
- **Messages:** one decision message to the resident who reported, and every message is kept until it is delivered.
- **Safety net:** secret checks, the committee head check, one write at a time, repeated messages ignored, unfinished work completed after a crash, and a notice when a service is down.
- **Quality:** automatic tests on GitHub before each merge, a check that no key appears in logs or saved flow runs, no saving of message contents in the FairShare flows, a health check, and a backup that is restored into an empty copy.

**Not in U1:** sign-in by email, joining similar reports, "Correct", hand-changed shares, AI suggestions for who pays, and saving emergencies.

**Shown at the end**

| Shown | Success criterion |
|---|---|
| Roof leak, ₪4,400: proposal with clause, approval, all shares, confirmation and the resident's message | AC1 |
| Routine lift fault: covered, no charge | AC4 |
| "There's a leak": the bot asks where | AC6 |
| "I smell gas": safety message, and an alert with the sender's apartment | AC13 |
| Reject: nothing sent, nothing charged | AC15 |
| Confirm pressed twice: still one set of charges | FR8.7, FR9.6 |

Tested automatically in U1: the lift repair split (AC2, from a case that the test prepares; U2 proves it from a real report), uneven prices (AC3), the private fault (AC5), draft rules (AC10), instructions inside a report (AC14), and refusal of an unknown account (part of AC11).

**Constraints and notes**

- The way n8n and Python talk to each other is agreed in the functional design before either side is built.
- Work can start before the bot tokens exist, with invented messages and recorded AI replies.
- The real n8n, Telegram and Gemini connections are tested on 29 December, or on 28 December if the bots exist by then. The same test checks whether Telegram returns the alert text for "Open a case".
- CaseManager follows all case states from the start, so U2 adds actions and not states.
- When charges start being written, the price and shares can no longer change.

## U2: Sign-in, corrections and exceptions

**Result:** all 15 success criteria pass, and residents sign in by themselves.

**Responsibilities**

- **Sign-in:** codes by email with all limits, the three sign-in texts, and the step that loads residents' addresses from a private file.
- **Emergencies:** saving the emergency, including after an outage, and "Open a case". [Q2]
- **"Correct":** another payer, place or fault with a reason. This also settles "unclear" cases. [Q3]
- **Similar reports:** joining, related cases, recently closed cases, and the warning for two apartments.
- **Hand-changed shares:** the exact sum, a reason, and a flag for exempt apartments.
- **AI suggestion for who pays:** only when no rule fits, with a checked quote.
- **Quality:** scripted tests for all 15 criteria, five real AI attempts by 5 January, and another restore test.

**Constraints and notes**

- U2 is built and tested with the second Telegram bot and separate test data, so the working U1 is not interrupted. [Q4]
- Before U2 replaces U1: a backup, all U1 tests again, and a tag to go back to.
- The Python service sends the emails itself, with Google's permission to send only (NFR7, ADR-009). This is tested when U2 is built. If it does not work, Anton decides before anything else is connected. The rest of U2 does not wait for it.
- U2 adds fields, buttons and calls to what n8n and Python exchange in U1. The existing ones do not change.

## Which parts belong where

| Component | U1 | U2 |
|---|---|---|
| MessageFlows | Receive, deliver, timer, emergency message and alert, outage notice | Saving emergencies, "Open a case" |
| ConversationRouter | Reports, awaited place and price, 30-minute limit, repeated messages, timer, the sender's apartment for an emergency alert | Sign-in steps, awaited reason and shares |
| Identity | Committee head check, links made by hand | Sign-in, codes, loading residents |
| CaseManager | Reports, proposals, decisions, price, split, charges, history, recovery | Correct, joining, warnings, emergencies, changed shares |
| BuildingRecords | Everything except the quote check | Quote check |
| CostSplitter | Calculating shares | Checking changed shares |
| AiAssistant | Reading reports | Suggesting a payer |
| Outbox | Proposals, questions, decision messages, resending | Sign-in texts, emails with codes, warnings |
| RecordStore | Everything, including backup and restore | Extended test data |

## Quality requirements per unit

| Unit | Must prove |
|---|---|
| U1 | NFR1, NFR2, NFR3, NFR4, NFR5 for keys, NFR6, NFR8, NFR9, NFR10, NFR11, NFR12, NFR13, NFR14, NFR15, NFR17, and its own part of NFR16 |
| U2 | NFR5 for sign-in codes, NFR7, NFR16 for all 15 criteria, and NFR18. It repeats the U1 checks for everything it adds |

## Risks

- **U1 may not be finished on 30 December.** It is very large, its design and approvals fall in the same days, and the real connections are untested. In that case U1 finishes by 1 January, U2 moves with it, and 4 to 10 January absorbs the delay. The restore test can move to 31 December, but it must pass before U2 changes stored data.
- **2 to 3 January is tight for U2.** 4 to 10 January is kept free for overflow and testing.
- **Until U2, only Anton uses the bot.** It has no sign-in yet.
- **Course rules:** if document search is required on 13 January, this split changes. Anton checks by 28 December.
