# Constraint Register: FairShare first release

These limits hold for the whole release described in `intent-statement.md`. `Q1` to `Q8` are the confirmed answers in `feasibility-questions.md`.

## Technical

| ID | Constraint | Effect | Source |
| --- | --- | --- | --- |
| T1 | FairShare runs on Anton's existing shared n8n | Its flows and access keys stay separate from the other projects. The n8n is not restarted, upgraded or reconfigured without Anton's agreement | Q1 |
| T2 | Everything except Telegram, Gmail and Gemini runs on one Windows PC | The PC, Docker and the internet connection must be up for the demo. There is no cloud fallback | `docs/technical-environment.md` |
| T3 | Python calculates all money, in whole agorot | Shares always add up to the exact price. An AI model never calculates money | `docs/technical-environment.md` |
| T4 | Rules decide first; the AI model only suggests when no rule fits | Every suggestion needs a quote that Python finds in the document. Otherwise the answer is "unclear" | `docs/technical-environment.md` |
| T5 | Emergency handling uses no AI model and no sign-in | It must work when Gemini is unavailable | `docs/vision.md` |
| T6 | Tables are in NocoDB, or in Airtable's free plan if NocoDB fails on 29 December | Airtable allows 1,000 automated calls a month and needs the internet | Q5 |
| T7 | A repeated message or button press must not act twice | Neither table product is relied on to prevent duplicates | Database and integration leads |
| T8 | Gemini's free limits apply to the whole project, not to each key | A second key does not add capacity. The exact limits must be read in the account | Google's documentation |
| T9 | This PC's security software inspects encrypted traffic | Each part that calls the internet must trust its certificate. Certificate checks are never switched off | Checked |

## Organizational

| ID | Constraint | Effect | Source |
| --- | --- | --- | --- |
| O1 | 13 January 2027 is a hard deadline tied to the course score | Scope gives, not the date | `intent-statement.md` |
| O2 | Anton gives full days on 28, 29 and 30 December and on weekends, and a few days a week otherwise | Work that needs Anton is planned for those days. Questions are grouped | Q7, Anton's update, 27 December 2026 |
| O3 | No money is spent | A free limit that blocks the work is worked around, or scope is cut | Q6 |
| O4 | One Telegram account plays the resident and the committee head | The live demo cannot show another account being refused. An automated test has to cover it | Q4 |
| O5 | Sign-in codes are sent from Anton's personal Gmail account | The project gets access to send from that mailbox and nothing more, if Gmail allows that limit. The address appears in no project file | Q3 |
| O6 | The course's own rules are unknown until Anton checks by 30 December | Tools or the use of AI may still have to change | Q8 |

## Regulatory and data

| ID | Constraint | Effect | Source |
| --- | --- | --- | --- |
| D1 | Invented data only | No real residents' names, phone numbers or debts anywhere, including tests and the demo | `docs/vision.md` |
| D2 | Google may use data sent on the free tier | Only invented data is sent to Gemini | `docs/technical-environment.md` |
| D3 | FairShare does not give legal advice | The committee head decides every case | `docs/vision.md` |
| D4 | The code repository is public | Keys, passwords, addresses and exported flows with secrets never enter it | Checked |

No industry regulation was identified: the release handles invented data, takes no payments and is not deployed. This is an assessment, not legal advice.
