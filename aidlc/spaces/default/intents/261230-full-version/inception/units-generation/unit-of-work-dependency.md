# Unit Dependencies: FairShare full version

This describes which unit needs which. The units are defined in `unit-of-work.md`, and the parts they build are in `components.md`. All of them build on the first release, which is finished.

```yaml
units:
  - name: u3-questions-and-experiment
    kind: service
    depends_on: []
  - name: u4-notices-and-reminder
    kind: service
    depends_on: [u3-questions-and-experiment]
  - name: u5-page-rules-and-setup
    kind: service
    depends_on: [u3-questions-and-experiment]
```

## Diagram

```mermaid
graph LR
  U3[U3 Questions and experiment]
  U4[U4 Notices and reminder]
  U5[U5 Page, setup and rule drafting]
  U4 -->|needs| U3
  U5 -->|needs| U3
```

In words: U4 needs U3, and U5 needs U3. U3 needs nothing but the first release. U4 and U5 do not need each other.

## Why

- **U4 needs U3:** notices use the AI connection that U3 separates from the model, the private tables and the restore that U3 adds, and the new way texts are read. They do not need finished answers.
- **U5 needs U3:** rule drafting uses the same AI connection and the quote check. The setup script checks for the local models that search needs. A new document version makes DocumentSearch build its index again.
- **U5 does not need U4:** the page only reads cases, and U3 already gives it the days a case has waited. If U4 is late, U5 can start; the guides then get the part about U4 when it is finished.

## U3 runs on its own

U3 is a complete path through the new version: a question from the phone, sorting, search, the quote check and the answer. It works without notices, the reminder or the page.

## Where the units meet

| Meeting point | Made in U3 | Used or extended later |
|---|---|---|
| Sorting of a text | Fault, question, neither, unsure | U4 adds the awaited notice text before it |
| AI connection | One form for all tasks and models | U4 adds notice drafts, U5 rule drafts |
| Private tables | IncomingText and Question; older backups start new tables empty | U4 adds three tables in the same way |
| Unfinished work after a restart | Saved texts and residents' buttons | U4 adds notices, closing messages and the reminder |
| Buttons for residents | Only Question and Fault | Unchanged |
| Names of the copies and images | New test copy, protected demo | The setup script in U5 uses them |
| Since when the state of a case is unchanged | In the views of CaseManager | U4 for the reminder, U5 for the page |
| Clauses from the search | Answers and payer suggestions | U5 for rule drafts |

## Working at the same time

U4 and U5 could be built side by side, each in its own copy of the project. The plan builds one after the other, because one person tests and approves them. The trial of the page connection on 2 January needs no unit and changes no part of the service.
