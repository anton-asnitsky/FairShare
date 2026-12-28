# Functional Design: Clarifying Questions for U2

The backend lead advised on these questions. The first choice is the recommended one. Everything else in the design follows `requirements.md`, `components.md`, `unit-of-work.md` and the design of U1.

---

## Q1. May the AI suggest who pays when a rule exists but is a draft or waits for review?

Example: the parking gate breaks. Its rule waits for review, so it is not used. The larger AI model could read the same clause and suggest "shared".

A. No. It stays "unclear", and the message says that a rule for this is waiting for review. Otherwise an unreviewed rule comes back through the AI.
B. Yes, marked as an AI suggestion.
X. Other (please specify)

[Answer]: B. Yes, marked as an AI suggestion.

---

## Q2. What does a resident read when the committee head decided something by hand?

Example: you change "who pays" to "shared", so there is no clause to quote. Or you change the shares.

A. "The committee decided that the cost is shared", and their own share. Your typed reason stays with you, because it could name another apartment.
B. The same, with your typed reason.
C. You also pick a clause from a list each time.
X. Other (please specify)

[Answer]: A. "The committee decided that the cost is shared", and their own share. Your typed reason stays with you, because it could name another apartment.

---

## Q3. Do you get a message when another report joins an open case?

Example: the roof leak is case 12, and apartment 7 reports the same leak. A decided case counts as open until you close it.

A. Yes, a short note without buttons: "Case 12: another report, from apartment 7", with its text. Otherwise nobody notices that a fault came back after a repair.
B. No. You see it only in the tables.
X. Other (please specify)

[Answer]: A. Yes, a short note without buttons: "Case 12: another report, from apartment 7", with its text. Otherwise nobody notices that a fault came back after a repair.

---

## Q4. How do you show the email sign-in, when your own Telegram account is already linked by hand?

A linked account is never asked to sign in.

A. Start piece 2 with new, empty tables and link nobody by hand. Old test cases stay only in the backup. This needs no extra code.
B. Keep the present data, and add a small command on the PC that removes one link.
C. Use a second Telegram account.
X. Other (please specify)

[Answer]: A. Start piece 2 with new, empty tables and link nobody by hand. Old test cases stay only in the backup. This needs no extra code.

---

## Q5. Must you type a reason when you only fill in something that was unknown?

Example: the AI could not read a report. You choose "lobby" and "broken light".

A. No. A reason is needed only when you change a known value or choose who pays. The history still says that you chose the values.
B. Always a reason.
X. Other (please specify)

[Answer]: A. No. A reason is needed only when you change a known value or choose who pays. The history still says that you chose the values.

---

## Consolidated Summary Confirmation

- **Sign-in:** a resident sends an email address, gets a 6-digit code by email and types it in Telegram. Piece 2 starts with new, empty tables, and Anton signs in like everyone else (Q4).
- **AI suggestion:** if no usable rule fits, the larger AI model may suggest who pays. It must quote a clause word for word, and FairShare checks the quote. Nothing is decided until Anton presses a button.
- **Rule that waits for review or is a draft (Q1):** it is still never used. The AI may suggest a payer all the same. It reads the bylaws' clause, but not the unreviewed rule. The proposal says that this is an AI suggestion and that a rule for this fault is waiting for review or is only a draft.
- **Parking gate:** the clause says only apartments with a parking space pay, but FairShare does not know which ones have one. All ten apartments take part unless Anton changes the shares by hand. The proposal says so.
- **"Correct":** Anton can change the place, the fault or who pays, until the price is confirmed. A reason is needed only when a known value changes or when choosing who pays (Q5).
- **Decided by hand:** the resident reads that the committee decided, and their own share. The typed reason stays with Anton (Q2).
- **Same fault reported again:** the report joins the open case, and Anton gets a short note with its text (Q3). A decided case is open until it is closed.
- **Changed shares:** Anton types only the apartments that change, for example `3: 500.00`. The sum must match the price exactly.
- **Emergencies:** they are now saved. "Open a case" on the alert starts a case, and Anton chooses the place and the fault.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
