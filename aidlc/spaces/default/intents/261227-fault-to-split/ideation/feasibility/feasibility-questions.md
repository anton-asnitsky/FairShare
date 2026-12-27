# Feasibility & Constraints: Clarifying Questions

These questions cover only what Anton alone can answer. What this PC already has was checked on 27 December 2026: Docker, Ollama and a shared n8n are running, and NocoDB is not installed. The project does not use AWS, so there is no question about it.

---

## Q1. Which n8n should FairShare use?

The n8n already on this PC is shared with other projects. Telegram needs a public web address to deliver messages to n8n.

A. A separate n8n for FairShare, with only the addresses Telegram needs made public. The existing n8n stays as it is.
B. The existing shared n8n. It is faster to start, but a mistake or restart affects the other projects, and their data is mixed into backups.
C. A separate n8n that takes over the existing one's public address. This interrupts the other projects.
D. Not yet decided.
X. Other (please specify)

[Answer]: B. The existing shared n8n. It is faster to start, but a mistake or restart affects the other projects, and their data is mixed into backups.

---

## Q2. Are the Telegram bot and the Gemini key ready?

The team needs a Telegram bot used only by FairShare, and a Gemini API key, by 30 December to test the connections early.

A. Both are ready.
B. Not both yet; the missing ones will be created by 30 December.
C. Not both yet, and 30 December is too early.
D. Not known.
X. Other (please specify)

[Answer]: A. Both are ready.

---

## Q3. Which Gmail account sends the sign-in codes?

Residents get a one-time code by email. The system needs access to the account that sends it.

A. A new Gmail account used only for FairShare.
B. An existing spare account.
C. The existing personal account.
D. Not yet decided.
X. Other (please specify)

[Answer]: C. The existing personal account.

---

## Q4. How many Telegram accounts are available for tests and the demo?

The resident and the committee head should be different accounts, so the demo can show that only the committee head can approve.

A. Two or more.
B. One now; a second will be borrowed for tests and the demo.
C. One only; it plays both roles, which makes the approval test weaker.
D. Not known.
X. Other (please specify)

[Answer]: C. One only; it plays both roles, which makes the approval test weaker.

---

## Q5. What happens if NocoDB does not pass its test on 29 December?

`docs/vision.md` says to switch to Airtable. Airtable's free plan allows 1,000 automated calls a month and needs an internet connection.

A. Switch to Airtable's free plan and count the calls.
B. Switch to a paid Airtable plan, which allows 100,000 calls a month.
C. Do not switch; give NocoDB a few more days.
D. Not yet decided.
X. Other (please specify)

[Answer]: A. Switch to Airtable's free plan and count the calls.

---

## Q6. How much money may the project spend on services?

The plan uses free tiers. Google does not publish the exact free limits for the two Gemini models, so they may turn out to be too small.

A. Nothing; free tiers only.
B. A small amount if a free limit blocks the work, asked for each time.
C. A fixed budget, set in advance.
D. Not yet decided.
X. Other (please specify)

[Answer]: A. Nothing; free tiers only.

---

## Q7. How much time can you give the project until 13 January?

You answer questions, approve each step, create accounts and test on your phone. Every wait for an answer uses up days.

A. Every day, about an hour or more.
B. Most days, for short replies only.
C. A few days a week.
D. Not known.
X. Other (please specify)

[Answer]: C. A few days a week.

---

## Q8. Does the course set rules the project must follow?

For example: tools that must or must not be used, limits on AI help, something to hand in on 13 January, or a required format.

A. No rules beyond the dates and the presentation.
B. Yes; I will list them.
C. Not known; I will check by 30 December.
D. Not applicable.
X. Other (please specify)

[Answer]: C. Not known; I will check by 30 December.

---

## Consolidated Summary Confirmation

- **n8n (Q1):** FairShare uses the existing shared n8n. A mistake or a restart there also affects the other projects on it, and backups mix their data.
- **Telegram bot and Gemini key (Q2):** both are ready, so the connections can be tested early.
- **Sign-in codes (Q3):** they are sent from the existing personal Gmail account. The project therefore gets access to send from that mailbox. The address is not written in any project file.
- **Telegram accounts (Q4):** there is one, playing both the resident and the committee head. This makes the approval test weaker: the live demo cannot show another account being refused.
- **If NocoDB fails on 29 December (Q5):** switch to Airtable's free plan and stay within 1,000 calls a month.
- **Money (Q6):** nothing is spent. If a free limit, such as Gemini's, blocks the work, it is worked around or scope is cut.
- **Time (Q7):** a few days a week. Approvals become the bottleneck before 13 January.
- **Course rules (Q8):** not known. Anton checks by 30 December, and this stays open until then.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
