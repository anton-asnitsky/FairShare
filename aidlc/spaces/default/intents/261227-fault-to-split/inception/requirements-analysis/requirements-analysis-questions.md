# Requirements Analysis: Clarifying Questions

These questions cover what Anton alone can decide for the 13 January release, including what the next design steps need. The product, security and design leads advised on them. The first choice is the recommended one, except in Q12, which is a fact.

---

## Q1. Is the decision approved together with the price, or in two steps?

The repair price is often unknown when the fault is reported.

A. Two steps. First decide who pays. Later enter the price, see every apartment's share, and confirm. Nothing is charged before that.
B. One step. Nothing is decided until the price is known.
X. Other (please specify)

[Answer]: A. Two steps. First decide who pays. Later enter the price, see every apartment's share, and confirm. Nothing is charged before that.

---

## Q2. What can the committee head change with "Correct"?

The same choices are used when the answer is "unclear".

A. Who pays, the place and the fault, chosen from lists. A changed place or fault is checked against the rules again.
B. Who pays only, with a reason.
C. Who pays, the place, the fault and each apartment's share.
X. Other (please specify)

[Answer]: C. Who pays, the place, the fault and each apartment's share.

---

## Q3. What do residents get after a decision in this release?

Notices drafted by AI arrive on 20 January.

A. A fixed message to those who reported the fault, sent when the committee head confirms: the decision, its clause and their own share.
B. A fixed message with the status only, without an amount.
C. Nothing; the committee head tells them.
X. Other (please specify)

[Answer]: A. A fixed message to those who reported the fault, sent when the committee head confirms: the decision, its clause and their own share.

---

## Q4. Which messages may go out without the committee head's approval?

The vision says nothing is sent before approval, but the bot has to answer residents.

A. Fixed texts only: sign-in codes, "received", the question about the place, "joined an open case", safety and error messages. Never who pays.
B. Safety messages and sign-in codes only.
X. Other (please specify)

**Follow-up:** the first choice was B. It conflicted with the success criterion that the bot asks where the leak is, so a second question settled it.

[Answer]: X. Safety messages, sign-in codes, "where is it?", wrong-code texts and please-sign-in texts go out without approval. Nothing else does.

---

## Q5. What happens when a report has the same place but a different fault, or matches a case closed in the last 14 days?

Letting the committee head choose moves to 20 January.

A. A new case, and the approval message names the related case.
B. A new case, without a note.
C. The report joins or reopens the earlier case automatically.
X. Other (please specify)

[Answer]: A. A new case, and the approval message names the related case.

---

## Q6. What happens when one leak is reported from two apartments?

The place includes the apartment number, so the two reports do not match. Burst pipes in apartments 2 and 7 must stay two cases.

A. Two cases, with a warning to the committee head, who can reject the duplicate.
B. The bot asks the resident where the leak comes from.
C. They are joined automatically. This breaks the success criterion about apartments 2 and 7.
X. Other (please specify)

[Answer]: A. Two cases, with a warning to the committee head, who can reject the duplicate.

---

## Q7. Does FairShare charge a private fault to the responsible apartment?

Example: the burst pipe in apartment 6. The success criteria say only that the owner is responsible.

A. No. It records who is responsible, without a price or a charge.
B. Yes. The committee head enters the price and that apartment is charged all of it.
X. Other (please specify)

[Answer]: A. No. It records who is responsible, without a price or a charge.

---

## Q8. Which apartment pays the leftover agorot when a price does not divide evenly?

The shares must add up to the exact price.

A. The apartments whose shares were rounded down the most pay one agora more each. Ties go to the lowest apartment number.
B. The largest apartment pays all of the leftover.
X. Other (please specify)

[Answer]: A. The apartments whose shares were rounded down the most pay one agora more each. Ties go to the lowest apartment number.

---

## Q9. What happens if nobody reacts to an emergency alert?

The resident always gets the safety message, which says to call the emergency services.

A. Nothing more. The alert is sent once, and the safety message covers the rest.
B. The alert is repeated until the committee head confirms seeing it.
C. A second person is alerted. This needs another Telegram account.
X. Other (please specify)

[Answer]: A. Nothing more. The alert is sent once, and the safety message covers the rest.

---

## Q10. Which language does the bot speak?

The invented building documents are in English.

A. English only.
B. Hebrew only.
C. Both, following the resident.
X. Other (please specify)

[Answer]: A. English only.

---

## Q11. Which email addresses do the invented residents use for sign-in codes?

Made-up addresses could belong to strangers. Real addresses stay in private local data, never in the repository.

A. Variants of the personal Gmail address, so every code arrives in that mailbox. The address may be visible in the demo.
B. A separate test mailbox.
C. No email; the code is shown in the chat. This drops real sign-in.
X. Other (please specify)

[Answer]: A. Variants of the personal Gmail address, so every code arrives in that mailbox. The address may be visible in the demo.

---

## Q12. Who else can edit the shared n8n?

This is a fact. Anyone who can edit it may be able to use FairShare's stored keys.

A. Only Anton.
B. Other people too.
C. Not known.
X. Other (please specify)

[Answer]: A. Only Anton.

---

## Consolidated Summary Confirmation

- **Decision and price (Q1):** two steps. First who pays; later the price, with every apartment's share shown before the committee head confirms. Nothing is charged before that.
- **"Correct" (Q2):** the committee head can change who pays, the place, the fault and each apartment's share. Changed shares are accepted only if they add up exactly to the price. A reason is recorded, and a share given to an exempt apartment is flagged.
- **After a decision (Q3):** those who reported the fault get a fixed message, sent when the committee head confirms: the decision, its clause and their own share.
- **Messages to residents without approval (Q4):** only safety messages, sign-in codes, "where is it?", wrong-code texts and please-sign-in texts. After a complete report the resident hears nothing until the committee head acts. That includes a report that joins an open case, and a report sent while Gemini is unavailable.
- **Same place with a different fault, or a match with a recently closed case (Q5):** a new case, and the approval message names the related one.
- **One leak from two apartments (Q6):** two cases with a warning. The committee head rejects the duplicate.
- **Private faults (Q7):** the responsible person is recorded, without a price or a charge.
- **Leftover agorot (Q8):** one agora each to the apartments rounded down the most. Ties go to the lowest apartment number.
- **Emergency alert (Q9):** sent once to the committee head. The resident is always told to call the emergency services.
- **Language (Q10):** English only.
- **Test residents' emails (Q11):** variants of the personal Gmail address, kept out of the repository. The address may be visible in the demo.
- **Shared n8n (Q12):** only Anton can edit it.

Assumptions included in this summary:

- The invented roof warranty has expired, so the roof leak is shared.
- The committee head closes a case with a button. Rejecting a proposal also closes it.
- Emergencies are recognised from a fixed list of words: gas, fire, smoke, sparks, trapped in the lift. A burst pipe is a normal report.
- If Gemini is unavailable, the report is saved and the committee head chooses the place and fault.
- Photos and voice messages get no reply, because Q4 does not allow one, and they do not open a case.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
