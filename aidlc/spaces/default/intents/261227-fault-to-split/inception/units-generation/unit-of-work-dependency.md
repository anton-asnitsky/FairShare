# Unit Dependencies: FairShare first release

This describes which unit needs which. The units are defined in `unit-of-work.md`, and the parts they build are in `components.md`.

```yaml
units:
  - name: u1-report-to-split
    kind: service
    depends_on: []
  - name: u2-signin-and-exceptions
    kind: service
    depends_on: [u1-report-to-split]
```

## Diagram

```mermaid
graph LR
  U1[U1 From report to split]
  U2[U2 Sign-in and exceptions]
  U2 -->|needs| U1
```

In words: U2 needs U1. U1 needs nothing.

## Why U2 needs U1

U2 changes the same service. ADR-003 allows one copy of the service for each set of data, so a test copy uses its own data. "Correct", joining and changed shares work on the cases, proposals and splits that U1 creates, and the sign-in replaces the links that U1 makes by hand.

## U1 runs on its own

U1 is the smallest version that works from end to end: a real report from the phone, a rule, a decision, a price, a split and a message. It uses hand-linked residents, so it does not wait for the sign-in in U2.

## Where the units meet

| Meeting point | Made in U1 | Used or extended in U2 |
|---|---|---|
| Messages between n8n and Python | Agreed form with secret, message key and buttons | New fields, buttons and calls are added; existing ones do not change |
| Stored data | All tables with their final columns | Fills SignInCode, Emergency, and the columns for joining and corrections |
| Case states | All states | New actions between the same states |
| Committee head check | Used for every action | Used for the new actions |
| Saved messages | Outbox and resending | New message texts |
| Test set | Scripts and recorded AI replies | Extended to all 15 criteria |

## Working at the same time

The two units are not built at the same time, because U2 needs U1. Inside U1, the n8n flows and the Python service can be built side by side once the form of their messages is agreed.
