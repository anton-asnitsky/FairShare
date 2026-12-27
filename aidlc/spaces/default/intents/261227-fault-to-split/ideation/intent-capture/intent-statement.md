# Intent Statement: FairShare first release

## Problem Statement

Every fault in a shared building raises the same questions: is it shared property or the resident's own, is it under warranty, does a service contract cover it, and how is the cost divided? [Q1]

The answers sit in bylaws, contracts and minutes that nobody rereads. As a result, decisions are slow, arguments follow and the wrong apartments get charged. [Q1]

The first release takes one fault from a Telegram report to an approved decision and a correct cost split. [desc]

## Target Customer

| Customer | How this release serves them | Source |
| --- | --- | --- |
| Committee head | Decides and approves everything in this release | [Q2] [Q5] |
| Resident | Reports the fault in Telegram that starts the case | [Q2] [desc] |

Both are roles played in the course demo with invented data. No real residents use this release. [Q2]

The admin role is not served yet. It arrives with the committee page on 20 January 2027. [Q2]

## Success Metrics

All three must be true on 13 January 2027: [Q3] [Q9]

| Metric | Target | Source |
| --- | --- | --- |
| Success criteria listed in `docs/vision.md` for this release | 15 of 15 pass | [Q3] |
| Complete cases run from report to approved split in a live demo | 1 | [Q3] |
| Product owner sign-off | Given | [Q3] |

## Initiative Trigger

- This is a graded course project, and the score depends on 13 January 2027. [Q4]
- The project is presented on 25 and 27 January 2027. [Q4]
- It addresses a volunteer committee head who has little time. [Q4]
- Nothing is really deployed. [Q4]

## Initial Scope Signal

- Workflow-selected scope: `mvp`. [scope]

### Confirmed product boundary

These stay in the first release: [Q8]

- The who-pays suggestion for faults that no rule covers. [Q8]
- Emergency handling. [Q8]

These are left out of the first release: [Q8]

- **Planned for 20 January 2027:** question agent, drafted notices, automatic rule drafting, daily reminder, committee page and the LLM (AI language model) experiment. [Q8]
- **Planned for 24 January 2027:** setup script, slides and final documentation. [Q8]
- **Not planned:** collecting payments, comparing contractors' quotes, Hebrew documents and real residents' data. [Q8]

### Date and scope

- 13 January 2027 is a hard deadline, so scope is what gives if time runs short. [Q9]
- The agreed cutting order is automatic rule drafting first, then the daily reminder, then the committee page. [Q9]
- All three items in that order are already outside this release, so the order names nothing to cut before 13 January. [Q8] [Q9]

## Assumptions & Open Questions

These points come from `docs/vision.md`. None of them is answered here. [assumption]

- **Open:** what residents receive after a decision in this release, because drafted notices only arrive on 20 January 2027. To settle in requirements analysis. [assumption]
- **Open:** which replies may go out without the committee head's approval. To settle in requirements analysis. [assumption]
- **Open:** whether the committee head approves the decision and the price in one step or two. To settle in requirements analysis. [assumption]
- **Open:** which apartment carries a leftover agora when a price does not divide evenly. To settle in requirements analysis. [assumption]
- **Open:** how one leak reported from two apartments is recognised as one case. To settle in requirements analysis. [assumption]
- **Open:** whether the Telegram, Gmail, Gemini and Lovable accounts are ready. To check in feasibility. [assumption]
- **Unchecked assumption:** cost is shared by floor area unless the bylaws say otherwise. No lawyer has checked this. [assumption]
