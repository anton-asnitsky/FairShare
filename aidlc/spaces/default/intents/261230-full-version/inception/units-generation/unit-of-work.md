# Units of Work: FairShare full version

The full version is built in three parts. The split follows `requirements.md`, `components.md` and `decisions.md`, and Anton's answers in `units-generation-questions.md`, cited as `[Q1]`, `[Q2]` and `[Summary]`. No feature is cut.

| Unit ID | Directory | Name | Kind | Size | Planned days |
|---|---|---|---|---|---|
| U3 | `u3-questions-and-experiment` | Part 1: Questions and experiment | service | XL | Design 30 December, building 31 December, experiment 2 January |
| U4 | `u4-notices-and-reminder` | Part 2: Notices and reminder | service | L | 2 to 5 January |
| U5 | `u5-page-rules-and-setup` | Part 3: Page, setup and rule drafting | service | L | Design by 7 January, building 8 and 9 January |

U1 and U2 are the pieces of the first release, so the numbers go on from there.

**How they are installed:** all parts extend the same Python service with its n8n flows, on the same PC. U5 adds one page that runs at Lovable. The experiment is a separate program in the same repository. 1 January is free, and 10 to 13 January are for corrections. [Summary]

## U3: Questions and experiment

**Result:** a resident asks in Telegram and gets a checked answer or the fixed refusal. The experiment shows how well the AI finds who pays.

**Responsibilities**

- **Keeping the demo safe, before anything else:** the new version gets its own project name and image name. The scripts in the main folder can no longer rebuild or change the demo copy. [Summary]
- **New test copy:** it uses the same test bot, address and settings as the present one, which is stopped and whose data is kept. A backup of the present version can be restored, with the new tables empty. The same holds later for a backup made before U4 adds its tables.
- **Sorting texts:** every new text is saved, then the AI says fault, question, neither or unsure. This includes the buttons Question and Fault, the 30 minutes, the answer to "where is it?", and finishing texts and residents' button presses after a crash.
- **Document search:** the index, only the latest versions, and marks for ended documents. AI suggestions for who pays use it too.
- **Answers:** documents, own reports, own possible share, the fixed refusal and the question limit.
- **Reading cases:** the views other parts need, including since when the state of a case is unchanged. U4 uses it for the reminder and U5 for the page.
- **AI connection:** instructions are separate from the model, so the same instructions work with Gemini, the local model and OpenAI.
- **Experiment:** 20 invented reports, a new document with invented clauses, four runs, the scores and a results table. It runs in its own container. Since the change of 30 December the bot uses the same OpenAI model.
- **Tests on GitHub:** new test folders are found automatically, and search is tested with recorded numbers, because GitHub has no local model.

**Not in U3:** notices, the closing message, the reminder, and loading a new version of an existing document.

**Shown at the end:** AC16 to AC23, AC30, and AC34 to AC37 and AC40.

**Constraints and notes**

- Order inside the unit: keeping the demo safe and the groundwork, search, the experiment program, sorting, answers. The experiment does not need the bot, so a delay in the answers does not stop it.
- All tests of the first release must pass with the new sorting before answers are added. A clear fault read as a question would be lost, so about 30 texts are tried with the real model on 31 December.
- Anton decides the 20 expected answers before any model sees the reports.
- If U3 is not finished on 31 December, the answers about own reports and possible shares (FR12.8 to FR12.11) move to U4. Sorting recognises these questions from the start, and they get the fixed refusal until then. Their checks move with them: AC19, AC20, AC34 and AC36. The files of this step are then changed. [Summary]

## U4: Notices and reminder

**Result:** everyone hears important news once, and the committee head is reminded of waiting cases.

**Responsibilities**

- **Notices:** "Draft a notice", the AI draft and its checks, "Write my own", the preview, Send, Discard, the fixed list of recipients and the summary of the delivery.
- **Own notice with an emergency word:** the safety message first, then the preview with a warning.
- **Closing message:** one fixed message to everyone who reported the case, late joiners too. Cases closed earlier stay silent.
- **Daily reminder:** at 09:00 Israel time, in two groups, once a day, also after a late start.
- **Delivery:** answers go out before notices, so a question does not wait behind them.
- **New private tables:** Notice, ClosingNotice and ReminderDay.

**Not in U4:** changes to the existing n8n flows. None is needed.

**Shown at the end:** AC24 to AC29, AC39 and AC41. That several real people get a notice is shown on 15 January with a second Telegram account; before that, invented recipients are used.

**Constraints and notes**

- The reminder is built last.
- After a stop at any moment, every notice, closing message and reminder is completed and none is prepared twice.

## U5: Page, setup and rule drafting

**Result:** Anton sees open cases and costs in the browser, FairShare can be set up on a similar computer, and the AI can prepare rules that only the committee head can make active.

**Responsibilities**

- **Trial of the page connection on 2 January:** an almost empty page, one new n8n flow and an invented answer. It checks no key, a wrong key, a wrong user, and the right key and user. It needs no other unit and no approval of U3 or U5 before it, because it holds only invented data. Its flow and page are kept as the start of the real ones, and the result is written into the design of U5. [Q1]
- **Committee page:** the page at Lovable with its sign-in, the n8n flow, and the service's read-only data call with its own key.
- **Setup script:** it names what is missing, such as Docker, Ollama with its models or a key, and can run twice without harm. GitHub runs it twice as a test.
- **Guides:** installing, using the bot in both roles, how the parts work together, the experiment results and the known limits. They describe only what is finished; if U4 is late, its part is added when it is done.
- **Changed documents:** loading a new version of a document sends the rules on its changed clauses to "needs review". The committee head sees such a rule and makes it active again or rejects it.
- **Rule drafting:** drafts by the AI and their full preview. Making a draft active or rejecting it works as for a rule in review.
- **Preparing the move of the demo bot:** written steps, a backup, and the way back to the version of 30 December.

**Not in U5:** the move itself. Anton is asked on 15 January, after the last full live test, and nothing is moved without a yes. [Summary]

**Shown at the end:** AC31 to AC33 and AC38.

**Constraints and notes**

- Its design waits for Anton's answers of about 5 January about the page and rule drafting.
- Order inside the unit: page, setup script and guides, changed documents, rule drafting.
- If the page and the setup script do not work on the evening of 8 January, Anton is asked whether rule drafting is left out. Sending rules to review, and making them active again, stays in. [Summary]
- The setup script is best tried on a second Windows computer. If there is none, it is tried in a new folder on this PC, and the guide says so.

## Which parts belong where

| Component | U3 | U4 | U5 |
|---|---|---|---|
| MessageFlows | | | Page flow |
| ConversationRouter | Sorting, buttons, place answers, unfinished texts | Notice buttons and text, starting the reminder | Rule draft buttons |
| QuestionDesk | All | | |
| DocumentSearch | All | | Rebuilding after a new document version |
| Notices | | All | |
| DailyReminder | | All | |
| PageData, CommitteePage | | | All |
| Identity | | List of signed-in residents | |
| CaseManager | Reports with a reading, clauses from the search, reading cases for answers, "state since" | Closing message, history of notices | Open cases and costs for the page |
| BuildingRecords | Ended and latest marks, added document | | New versions, status of rules |
| CostSplitter | Used unchanged | | |
| AiAssistant | Models separated, sorting, picking a clause | Notice drafts | Rule drafts |
| RuleDrafting | | | All |
| Experiment | All | | |
| Outbox | Buttons for residents, answers, limit text | Notices, closing message, reminder, order of delivery | Rule drafts |
| RecordStore | IncomingText, Question, restore of older backups, memory version | Three more tables | |
| SetupTool | Names of the copies, protection of the demo | | Everything else |

## Quality requirements per unit

| Unit | Must prove |
|---|---|
| U3 | NFR19, NFR21, NFR22, NFR24, NFR25, NFR27, and its own part of NFR20, NFR29, NFR30, NFR31, NFR32 and NFR33 |
| U4 | NFR26 for notices, NFR28, and its own part of NFR20, NFR29, NFR30, NFR31, NFR32 and NFR33 |
| U5 | NFR23, NFR26 for rules, and its own part of NFR20, NFR25, NFR29, NFR32 and NFR33 |

## Risks

- **U3 is very large for one day of building.** The rule above says what moves. 10 to 13 January absorb a delay.
- **2 January is full:** the experiment, the page trial, and the start of U4. U4 can go on until 5 January.
- **The lecturer's rules are not known yet.** They can change what must be ready first.
- **The prepaid OpenAI credit is shared** by everyday use and the experiment. Tests use recorded replies.
