# Functional Design: Clarifying Questions for U1

The backend lead advised on these questions. The first choice is the recommended one. Everything else in the design follows `requirements.md`, `components.md` and `unit-of-work.md`.

---

## Q1. Who pays for a leak inside an apartment when nobody knows where it comes from?

A burst pipe is different: there the owner of the apartment where it burst is responsible.

A. "Unclear", and the committee head decides. Otherwise the apartment that suffers the leak could be blamed.
B. The owner of the apartment where it was seen.
X. Other (please specify)

[Answer]: A. "Unclear", and the committee head decides. Otherwise the apartment that suffers the leak could be blamed.

---

## Q2. What are the two ground-floor apartments exempt from?

A. Only lift costs.
B. Lift and stairwell costs.
X. Other (please specify)

[Answer]: A. Only lift costs.

---

## Q3. How long does the bot wait after "Enter price" is pressed?

A. 30 minutes. The case stays open, and the button can be pressed again.
B. Until a price is typed or Cancel is pressed. A report sent later could then be taken for a price.
X. Other (please specify)

[Answer]: A. 30 minutes. The case stays open, and the button can be pressed again.

---

## Q4. Which clause changes in the second version of the bylaws?

A. The parking gate. Its rule waits for review, so the demo shows that an unreviewed rule is never used.
B. The roof. That would touch the main demo case.
X. Other (please specify)

[Answer]: A. The parking gate. Its rule waits for review, so the demo shows that an unreviewed rule is never used.

---

## Consolidated Summary Confirmation

- **Building:** apartments 1 to 4 are 70 m², 5 to 8 are 90 m², 9 and 10 are 120 m². Apartments 1 and 2 are on the ground floor and exempt only from lift costs (Q2).
- **Everyone shares, 9 rules:** roof leak; lift repair outside the contract; burst pipe or blocked drain in the main pipes; broken light in the stairwell, lobby or parking; lobby door; cracks in the outside walls.
- **Covered, no charge, 2 rules:** routine lift fault; roof leak under warranty. That warranty has expired, so the roof leak is shared.
- **Apartment owner, 2 rules:** burst pipe or blocked drain inside an apartment.
- **Never used, 2 rules:** a garden pipe rule that is a draft, and the parking gate rule that waits for review (Q4).
- **"Unclear", the committee head decides:** everything else, for example pests, noise, or a leak inside an apartment with an unknown source (Q1).
- **Price:** `4400`, `4,400.50` or `₪4400` can be typed. The bot waits 30 minutes (Q3).
- **After a crash:** the service finishes a confirmation that was already started. While it does, the price cannot change and the case cannot be rejected.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
