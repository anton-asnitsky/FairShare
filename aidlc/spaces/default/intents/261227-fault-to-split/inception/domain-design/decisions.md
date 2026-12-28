# Architecture Decisions: FairShare first release

These decisions explain the design in `components.md` and follow `requirements.md`. `[Q1]` to `[Q5]` are Anton's answers in `domain-design-questions.md`. Anton approved them on 27 December 2026, together with the fixes from the review. ADR-009 was added on 28 December 2026, when Anton chose it.

## ADR-001: Keep the flows thin and put the logic in Python

- **Context:** The shared n8n is used by other projects and its flows are hard to test. The requirements have many exact rules about cases, money and access.
- **Decision:** MessageFlows only receives, sends, checks for emergencies and runs the timers. All other decisions are made in Python. Emails are the exception: Python sends them (ADR-009).
- **Consequences:** Good: rules and money can be tested automatically, and a mistake in n8n cannot change a case. Security: access is checked in one place, and Python refuses any call without the right secret. Bad: when Python is down, only emergencies and forwarding work.
- **Alternatives Rejected:** **Logic in n8n flows:** quicker to draw, but hard to test and mixed with other projects. **No n8n at all:** simpler to run, but the proposal names n8n.

## ADR-002: Check for emergencies in the message flows

- **Context:** FR5.1 and FR5.3 ask for an immediate safety message without sign-in or AI. It matters most when something else has failed.
- **Decision:** The emergency list, the safety message and the alert live only in MessageFlows, before any call to Python. Photo captions are checked too [Q2]. If an emergency cannot be recorded, the alert says so, and its button can record it later.
- **Consequences:** Good: works without Python, NocoDB or Gemini. Security: the committee head's account number is also kept privately in n8n, and the alert reveals nothing to the sender. Bad: the list is tested with scripted messages, not in the Python tests.
- **Alternatives Rejected:** **In Python:** easier to test, but silent when Python is down. **In both:** two lists that can drift apart.

## ADR-003: One writer, and confirm last

- **Context:** In the test on 27 December, two identical requests written straight to NocoDB made two cases. NocoDB offers no duplicate protection without a licence, and it does not save a case and its charges in one step.
- **Decision:** CaseManager is the only component that creates cases and charges. RecordStore performs one write at a time with fixed keys. Charges are written first, and the split is marked as confirmed last. At every start and on the timer, open work is finished.
- **Consequences:** Good: repeats and crashes cannot duplicate charges (NFR8, NFR9). Security: other parts cannot change money. Bad: only one copy of the service may run, and changes made by hand in NocoDB bypass these checks.
- **Alternatives Rejected:** **Writing from n8n:** failed the test. **A database with full transactions instead of NocoDB:** stronger, but it departs from the proposal. **A paid NocoDB licence:** no money is spent.

## ADR-004: Keep decisions, splits and charges inside CaseManager

- **Context:** A confirmation changes the case, its split and its charges together.
- **Decision:** CaseManager owns all of them. CostSplitter only calculates.
- **Consequences:** Good: one owner for each case and its history. Security: the committee head check sits next to every action. Bad: CaseManager is the largest component and needs the most tests.
- **Alternatives Rejected:** **A separate charges component:** a confirmation would span two owners. **A separate approval component:** it would need to know every case state as well.

## ADR-005: Call the AI models from Python, with no power to act

- **Context:** The models are unpredictable, have free limits and may read text that contains instructions.
- **Decision:** AiAssistant makes both calls. It returns only values from fixed lists or a quote. The resident's text never reaches the model that suggests a payer. BuildingRecords checks the quote.
- **Consequences:** Good: tests use recorded replies, and keys stay out of the shared n8n. Security: instructions in a report cannot change a rule, price or payer. Bad: a real quote can still be the wrong clause, so the committee head decides.
- **Alternatives Rejected:** **Calling Gemini from n8n:** quicker to connect, but replies would be stored in the shared n8n. **One model call for everything:** fewer calls, but the resident's text would influence who pays.

## ADR-006: Save every message before sending it

- **Context:** Python can save a decision and then fail to send the message.
- **Decision:** Outbox saves each message first, and MessageFlows collects and confirms it after every call and on the timer. The caller supplies the chat, and the message keeps its buttons. An uncertain message is sent again [Q4]. Sign-in codes are never saved, and Outbox emails them itself (ADR-009).
- **Consequences:** Good: no decision message is lost. Security: codes do not appear in stored data. Bad: a message can rarely arrive twice, and a restart cancels codes that were not sent yet.
- **Alternatives Rejected:** **Sending directly:** simpler, but a failure loses the message. **Never resending:** a resident might not hear the decision.

## ADR-007: Keep private data out of NocoDB

- **Context:** Anyone who opens NocoDB sees its tables, and the project may switch to Airtable, which is a cloud service.
- **Decision:** Telegram accounts, sign-in codes, awaited values, handled messages and outgoing messages are kept in a separate private store on this PC.
- **Consequences:** Good: a switch to Airtable sends no private data to the cloud. Security: less is visible in NocoDB. Bad: two stores must be backed up and restored together.
- **Alternatives Rejected:** **Everything in NocoDB:** one store, but private data is visible and could move to the cloud. **Everything in the private store:** simplest to keep consistent, but the proposal names NocoDB.

## ADR-008: Add tables to the six in the proposal

- **Context:** The requirements need documents, clause texts, changed shares, a history and emergencies.
- **Decision:** The six tables stay as named, and six are added in NocoDB [Q5].
- **Consequences:** Good: each decision, share and rule version can be traced. Security: the history shows every action. Bad: more tables to set up and explain in the presentation.
- **Alternatives Rejected:** **Six tables only:** the history and changed shares would be packed into single fields and be hard to test.

## ADR-009: Send the sign-in emails from Python

- **Context:** The approved design sent the emails with sign-in codes from n8n. NFR7 asks for access to send only. Google has such a permission, but n8n's documentation does not list it as supported.
- **Decision:** Outbox sends the emails itself through the Gmail API and asks Google only for permission to send. Anton creates a Google client ID and secret, kept in `.env`, and signs in once on this PC. Anton chose this on 28 December 2026. It is built in U2.
- **Consequences:** Good: the access cannot read mail. Security: sent codes and email addresses do not pass through the shared n8n, and the saved sign-in stays in a private folder on this PC. Codes that residents type in Telegram still pass through n8n. Bad: Python gets one more outside connection, and in Google's "Testing" status Anton must sign in again after 7 days. The proposal planned Gmail through n8n, so the presentation should mention the change.
- **Alternatives Rejected:** **Google sign-in inside n8n:** no code to write, but its access is probably wider than sending. **An app password:** quicker and without the 7-day limit, but it can also open the mailbox. **A service account:** does not work with a personal Gmail account.
