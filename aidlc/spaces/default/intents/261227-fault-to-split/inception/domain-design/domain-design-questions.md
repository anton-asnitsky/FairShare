# Domain Design: Clarifying Questions

The requirements answer most design questions. These five remain, because they change what Anton sees or what the course proposal promised. The backend, database, integration and AI leads advised on them, and the first choice is the recommended one.

---

## Q1. What does the committee head receive when a report cannot be saved?

The requirements say the text is sent straight to the committee head (NFR10). At that moment the system cannot check who wrote it, and the text could be a sign-in code or an email address.

A. The text, marked "sender not checked, not saved". Anything that looks like a sign-in code or an email address is hidden.
B. Only a notice that a message could not be saved, without its text. This changes the requirement.
X. Other (please specify)

[Answer]: A. The text, marked "sender not checked, not saved". Anything that looks like a sign-in code or an email address is hidden.

---

## Q2. Is the caption of a photo checked for emergency words?

Photos and voice messages get no reply and open no case (FR4.5), but someone could send a photo with the caption "gas smell".

A. Yes. An emergency caption gets the safety message and an alert. Any other photo is still ignored.
B. No. Photos are ignored completely.
X. Other (please specify)

[Answer]: A. Yes. An emergency caption gets the safety message and an alert. Any other photo is still ignored.

---

## Q3. How does the system treat a lift fault when the resident cannot know whether the contract covers it?

A routine lift fault costs nothing, but a repair outside the contract is shared by eight apartments. A resident writes only "the lift is stuck".

A. As a routine fault covered by the contract. The committee head uses "Correct" when it is outside the contract, and the split follows from the rule.
B. As "unclear" every time, so the committee head always chooses. This breaks the success criterion about routine lift faults.
X. Other (please specify)

[Answer]: A. As a routine fault covered by the contract. The committee head uses "Correct" when it is outside the contract, and the split follows from the rule.

---

## Q4. What happens if it is uncertain whether a message was delivered?

Telegram may receive a message while the confirmation gets lost. Charges are never repeated either way.

A. Send it again. In rare cases someone gets the same message twice.
B. Do not send it again. In rare cases someone never gets it.
X. Other (please specify)

[Answer]: A. Send it again. In rare cases someone gets the same message twice.

---

## Q5. May the design use more than the six tables named in the proposal?

The proposal names apartments, residents, reports, cases, charges and rules. The requirements also need documents with clauses, proposals, splits, a case history, emergencies and outgoing messages.

A. Yes. Keep the six and add tables for the rest.
B. No. Put everything into the six tables. This makes the history and the changed shares harder to follow and test.
X. Other (please specify)

[Answer]: A. Yes. Keep the six and add tables for the rest.

---

## Consolidated Summary Confirmation

- **Unsaved report (Q1):** the committee head receives the text, marked "sender not checked, not saved". Anything that looks like a sign-in code or an email address is hidden.
- **Photo captions (Q2):** checked for emergency words only. Other photos are still ignored.
- **Lift faults (Q3):** treated as routine and covered by the contract until the committee head corrects them.
- **Uncertain delivery (Q4):** the message is sent again, so in rare cases someone gets it twice. Charges are never repeated.
- **Tables (Q5):** the six tables in the proposal stay, and others are added.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
