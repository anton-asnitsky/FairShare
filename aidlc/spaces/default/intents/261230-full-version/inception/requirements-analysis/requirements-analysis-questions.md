# Requirements Analysis: Clarifying Questions

These questions cover what only Anton can decide for the full version, due 17 January 2027. The product, bot experience and security leads advised on them. All were answered on cards on 30 December 2026.

---

## Q1. [Product] What may a resident ask about?

A. The documents only.
B. The documents, their own reports and their own possible share.
X. Other (please specify)

[Answer]: B. The documents, their own reports and their own possible share.

---

## Q2. [Product] When does an answer to a question go out?

In the first release only fixed texts went out without approval.

A. At once, with a checked quote. If the quoted clause is not really in the document, the resident gets the fixed text "I cannot answer this, ask the committee".
B. After the committee head approves it.
X. Other (please specify)

[Answer]: A. At once, with a checked quote. If the quoted clause is not really in the document, the resident gets the fixed text "I cannot answer this, ask the committee".

---

## Q3. [Product] Who decides whether a message is a question or a fault?

Emergency words are checked first in every case.

A. The AI decides. When it is unsure, the resident gets two buttons: Question and Fault.
B. The resident always chooses with a button.
X. Other (please specify)

[Answer]: A. The AI decides. When it is unsure, the resident gets two buttons: Question and Fault.

---

## Q4. [Product] Who receives a notice drafted by the AI?

The committee head always approves the text first.

A. All signed-in residents.
B. Only those who reported the fault.
X. Other (please specify)

[Answer]: A. All signed-in residents.

---

## Q5. [Product] When does the daily reminder name a case?

It is one message at 09:00 every day to the committee head.

A. After 1 day without progress.
B. After 3 days without progress.
X. Other (please specify)

[Answer]: A. After 1 day without progress.

---

## Q6. [Product] Are the two leftovers of the first release built?

They are reopening a closed case, and choosing what to do about a different fault in the same place.

A. Leave both out.
B. Build both.
X. Other (please specify)

[Answer]: A. Leave both out.

---

## Q7. [Product] Which price is used for "my possible share"?

A resident may ask before any price is confirmed. The share is always calculated from the active rules.

A. The price the resident types, marked "not decided", or the confirmed price of their own case. A price that is not confirmed yet is never shown.
B. Only the confirmed price of their own case. Before that there is no answer.
X. Other (please specify)

[Answer]: A. The price the resident types, marked "not decided", or the confirmed price of their own case. A price that is not confirmed yet is never shown.

---

## Q8. [Product] From when can the committee head have a notice drafted for a case?

They press a button on the case. Then they can send the draft, write their own text, or discard it.

A. As long as the case is open, also before the decision. Example: "the lift is out of order".
B. Only after the decision.
X. Other (please specify)

[Answer]: A. As long as the case is open, also before the decision. Example: "the lift is out of order".

---

## Q9. [Product] What does the closing message tell the residents?

It goes to everyone who reported the case, late joiners too.

A. "The case is closed", with the decision, its clause and the resident's own share. It does not say that the repair is done.
B. The same, and that the repair is done. The committee head then closes a case only after the repair.
X. Other (please specify)

[Answer]: A. "The case is closed", with the decision, its clause and the resident's own share. It does not say that the repair is done.

---

## Q10. [Product] Does the daily reminder also name decided cases that are not closed yet?

If a case is never closed, nobody gets the closing message. But a repair can take weeks, and the case is then named every day.

A. Yes, in a separate group below the cases that wait for a decision or a price.
B. No, only cases that wait for a decision or a price.
X. Other (please specify)

[Answer]: A. Yes, in a separate group below the cases that wait for a decision or a price.

---

## Q11. [AI experiment] What are the 8 fault reports that no rule covers?

If the right answer to all 8 is "unclear", the rules alone can already get 20 of 20, and the experiment shows nothing about the AI.

A. In 5 of them a clause in the documents decides, but no active rule exists. In 3 no document helps, so "unclear" is right. An answer counts as correct only with the right payer and the right clause. A few invented clauses are added to the documents for this.
B. The same reports, but only the payer has to be right.
C. All 8 expect "unclear".
X. Other (please specify)

[Answer]: A. In 5 of them a clause in the documents decides, but no active rule exists. In 3 no document helps, so "unclear" is right. An answer counts as correct only with the right payer and the right clause. A few invented clauses are added to the documents for this.

---

## Consolidated Summary Confirmation

- **Questions (Q1, Q2, Q3):** residents ask about the documents, their own reports and their own possible share. The AI decides question or fault, and shows two buttons when unsure. Emergency words come first. Answers go out at once with a checked quote, or with "I cannot answer this, ask the committee".
- **Possible share (Q7):** from a price the resident types, marked "not decided", or from the confirmed price of their own case.
- **Notices (Q4, Q8):** the committee head presses a button on an open case. The AI drafts the text. They send it, write their own, or discard it. It goes to all signed-in residents.
- **Closing a case (Q9):** everyone who reported it, late joiners too, gets one fixed message: the case is closed, the decision, its clause and their own share. It does not say that the repair is done.
- **Daily reminder (Q5, Q10):** one message at 09:00 with the cases that had no progress for a day. Decided cases that are not closed are in a separate group.
- **Experiment (Q11):** 20 fault reports, 12 covered by rules and 8 not. In 5 of the 8 a clause decides, in 3 "unclear" is right. The payer and the clause must both be right. Anton decides the expected answers before any run.
- **Left out (Q6):** reopening a closed case, and the choice for a different fault in the same place.

Assumptions included in this summary:

- Answers about a resident's own reports and share are fixed texts filled from saved data, and Python calculates the amounts. The quote check applies to answers from the documents. A share answer also names its clause.
- If neither button is pressed within 30 minutes, the message goes to the committee head as "unclear".
- A resident may ask 10 questions an hour and 30 a day, so the free Gemini limit is kept for fault reports.
- The words of a resident's report are not given to the AI that drafts notices.
- With no case waiting, no reminder is sent. If the PC is off at 09:00, the reminder is sent after it starts on the same day.
- The four runs are: rules only; the local model; the larger model; rules first, then the larger model. The target of 16 of 20 is for the last one. The larger model is OpenAI, used only here, with $5 prepaid. Everyday use stays on free Gemini.
- After a fault report the resident still hears nothing until the committee head acts, as in the first release.
- The committee page only shows open cases and costs, and only Anton can open it. Its details and those of rule drafting are settled by about 5 January.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
