# Functional Design: Clarifying Questions for U3

The leads for the Python service and for AI advised on these questions. Anton answered both on cards on 30 December 2026. Everything else in the design follows `requirements.md`, `components.md`, `unit-of-work.md` and the first release.

---

## Q1. What does a resident see about their own report when the payer is approved but the price is still missing?

A. "Waiting for the price", without the payer. Until the price is confirmed, the committee head can still correct the payer, and the decision message also waits until then.
B. The payer and the clause at once. The resident knows earlier, but may see something that is corrected later.
X. Other (please specify)

[Answer]: A. "Waiting for the price", without the payer. Until the price is confirmed, the committee head can still correct the payer, and the decision message also waits until then.

---

## Q2. Which OpenAI model is used in the experiment?

The costs are estimates for one full experiment of 28 calls.

A. `gpt-6.2-sol`, about $0.31. It leaves enough of the $5 for repeats.
B. `gpt-6-luna`, about $0.02. The cheapest, but small, so the comparison with the local model says less.
C. `gpt-6.3-astra`, about $1.34. The strongest, but only about three full experiments fit into $5.
X. Other (please specify)

[Answer]: B. `gpt-6-luna`, about $0.02. The cheapest, but small, so the comparison with the local model says less.

---

## Consolidated Summary Confirmation

- **Price still missing (Q1):** the resident sees "Waiting for the price", without the payer.
- **OpenAI model (Q2):** `gpt-6-luna`. The name is a setting, and the results name the model. It is called "the OpenAI model" and no longer "the larger model", also in the requirements.

Assumptions included in this summary:

- A text with both a fault and a question, such as "The roof leaks, who pays?", gets the two buttons, Question and Fault. A clear request for a repair is a fault.
- An answer from a document shows the whole clause and ends with: "This is what the document says. It is not legal advice. To report a fault, write what is broken and where."
- Own reports: the 5 newest, then "and N more".
- Possible share: the price may be written as 4400, 4,400 or ₪4400.50. Two prices, or a price that cannot be read, get the fixed refusal. A question that names another apartment does too, unless it is the place of the fault.
- The limits count the last 60 minutes and the last 24 hours. Refused questions count, questions over the limit do not.
- After a stop or a crash, a saved text is finished at the next start. After three interrupted tries it goes to the committee head.
- Five invented clauses go into a new document, "House rules": garden lights, cracks in the stairwell, an apartment's own front door, pests in an apartment, and a blocked garden drain.
- The experiment stops when a right answer is missing or was changed, or when it has cost $2. A run that did not finish gets no score.
- The 20 reports and the five clauses are shown to Anton on 31 December, before Anton decides the right answers.
- Before anything is built, the scripts of the main folder lose access to the demo copy.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
