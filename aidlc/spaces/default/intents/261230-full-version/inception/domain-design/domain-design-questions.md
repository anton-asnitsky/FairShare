# Domain Design: Clarifying Questions

These questions cover what only Anton can decide for the design of the full version. The leads for AI, the Python service, data and connections advised on them. Everything else follows from the approved requirements and is in the summary. Both were answered on cards on 30 December 2026.

---

## Q1. [AI] Who chooses the steps for answering a question?

`docs/technical-environment.md` names "tool calling": the AI itself picks which tools to use, such as a search or a share calculation. The answers must be safe to send without approval, so this decides how much freedom the AI has.

A. The program. The AI only says which of three kinds a question is (document, own reports, possible share), and the program runs fixed steps.
B. The AI, with tools that can only read and calculate. It is more flexible and closer to the proposal's "question agent", but it needs more calls to the free Gemini, is harder to test and is easier to mislead.
X. Other (please specify)

[Answer]: A. The program. The AI only says which of three kinds a question is (document, own reports, possible share), and the program runs fixed steps.

---

## Q2. [AI experiment] Which local model is used in the experiment?

A local model runs on this PC and costs nothing.

A. `gemma4:e4b`, the proposal's choice. It must be downloaded first, about 7 to 10 GB.
B. `gemma3:4b`, which is already installed. It is an older model than the proposal names.
X. Other (please specify)

[Answer]: A. `gemma4:e4b`, the proposal's choice. It must be downloaded first, about 7 to 10 GB.

---

## Consolidated Summary Confirmation

- **Parts (follows the requirements):** the nine parts of the first release stay. New are DocumentSearch, QuestionDesk (answers questions), Notices, DailyReminder and PageData (the committee page's data). Rule drafting is only outlined until about 5 January. The experiment is a separate program outside the bot.
- **Answers (Q1):** the program chooses the steps. The AI says what kind of question it is and which clause answers it, with words copied from that clause. The program checks the words and shows the whole clause.
- **Local model (Q2):** `gemma4:e4b`, downloaded before the experiment.

Assumptions included in this summary:

- The search index is rebuilt in memory when FairShare starts. With so few clauses this takes seconds, and an old version can never stay in it.
- A new text is saved privately before the AI sees it. It becomes a report only when it is a fault.
- For "How much if the roof costs 4400?" without a named fault, the program uses the rule of that place only if there is exactly one. Otherwise the resident gets "I cannot answer this, ask the committee".
- As decided in the first release, a message whose delivery is uncertain is sent again. A notice can therefore rarely arrive twice, but nobody misses it.
- If the committee head's own notice has an emergency word, the safety message comes first and the preview can take up to a minute. No flow in n8n has to change for this.
- The existing n8n flows stay as they are. One small new flow is added for the committee page.
- The invented clauses for the experiment go into a new document, so the bylaws keep their version.
- The new version runs in a new test copy that starts with the data of the present one. The present test copy stays as the way back, and the demo bot is not touched.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
