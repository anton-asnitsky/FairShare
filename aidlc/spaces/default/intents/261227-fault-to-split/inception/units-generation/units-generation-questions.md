# Units Generation: Clarifying Questions

The product, backend, integration and DevOps leads advised on the split. The first choice is the recommended one. Both pieces are one Python service with its n8n flows, installed on the same PC. Piece 2 extends piece 1, so they are built one after the other.

---

## Q1. How many pieces should the first release have?

A. Two. Piece 1 is a working path from report to split. Piece 2 adds everything else.
B. Three. Piece 2 is divided, with one more round of approvals.
X. Other (please specify)

[Answer]: A. Two. Piece 1 is a working path from report to split. Piece 2 adds everything else.

---

## Q2. When are the emergency safety message and alert built?

They were planned for piece 2. They come first in the flow that receives messages, and without them "I smell gas" gets no safety message until piece 2.

A. In piece 1. Saving the emergency and the "Open a case" button come in piece 2.
B. In piece 2, as planned. Piece 1 is smaller, and only Anton uses the bot until then.
X. Other (please specify)

[Answer]: A. In piece 1. Saving the emergency and the "Open a case" button come in piece 2.

---

## Q3. When is the "Correct" button built?

Without it, an "unclear" case can only be rejected, and the lift repair for ₪3,700 cannot be shown on the phone. Its split is still tested automatically in piece 1.

A. In piece 2, as planned. Piece 1 is already the largest piece and is due on 30 December.
B. In piece 1. The lift repair can be shown earlier, but 30 December is at greater risk.
X. Other (please specify)

[Answer]: A. In piece 2, as planned. Piece 1 is already the largest piece and is due on 30 December.

---

## Q4. Should there be a second Telegram bot for testing?

A bot can deliver its messages to only one place, so testing piece 2 with the same bot would interrupt the working piece 1.

A. Yes. Anton creates two free bots, one for the demo and one for tests.
B. No. One bot, which is switched between the working version and the test version.
X. Other (please specify)

[Answer]: A. Yes. Anton creates two free bots, one for the demo and one for tests.

---

## Q5. Is this plan for the split approved?

- **Piece 1 (service, very large, 30 December):** setup, invented data, rules, reading a report, "where is it?", approve and reject, price, exact split, charges, the decision message, recovery after a crash, backup, and automatic tests on GitHub. Residents are linked by hand, and all other accounts are refused.
- **Piece 2 (service, large, 2 to 3 January):** sign-in codes, similar reports, "Correct", hand-changed shares, the AI suggestion for who pays, the 30-minute limit, and everything about emergencies that is not in piece 1. It needs piece 1.

A. Approve Plan
B. Revise Plan
X. Other (please specify)

[Answer]: A. Approve Plan

---

## Consolidated Summary Confirmation

- **Pieces (Q1):** two. Both run as one service on the same PC, and piece 2 needs piece 1.
- **Emergencies (Q2):** the safety message and the alert are in piece 1. Saving the emergency and "Open a case" are in piece 2.
- **"Correct" (Q3):** in piece 2. The split of the lift repair is tested automatically in piece 1.
- **Telegram bots (Q4):** two free bots, one for the demo and one for tests.
- **Plan (Q5):** approved. Piece 1 is due by 30 December and piece 2 by 2 to 3 January. No requirement is cut.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
