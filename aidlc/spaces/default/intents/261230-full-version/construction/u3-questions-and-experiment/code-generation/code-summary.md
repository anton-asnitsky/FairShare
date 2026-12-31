# Code summary: U3, questions and experiment

Built on 30 December 2026 from the approved plan. All 18 steps are done. The tests use no real AI model, bot, email or n8n. The trial with 50 texts used the real `gpt-6-luna`. Nothing was committed.

## What was built

| Part | Where |
|---|---|
| The demo is protected; new test copy | `scripts/`, `compose.yaml`, `compose.test.yaml`, `docs/running-fairshare.md` |
| Sorting a text, the two buttons, answers to "where is it?" | `fairshare/incoming_texts.py`, `conversation_router.py`, `ai_assistant.py`, `open_work.py` |
| Search in the documents | `fairshare/document_search.py`, `local_model.py`, `suggester.py` |
| Answers, own reports, possible shares | `fairshare/question_desk.py`, `question_checks.py`, `case_manager/own_cases.py`, `texts.py` |
| "House rules" and the clauses that were only proposed | `fairshare/data/documents.json` |
| The connection to OpenAI or Gemini, chosen by a setting; the message about credit, limit or key | `fairshare/ai_provider.py`, `ai_alert.py`, `settings.py`, `scripts/setup.ps1` |
| Experiment with the 20 reports, an answer sheet and Anton's 20 answers | `experiment/`, `compose.experiment.yaml` |

`source-manifest.json` lists every file.

## Test results

| Check | Result |
|---|---|
| All Python tests, with a real NocoDB | All 1550 passed |
| Coverage of `fairshare/` | Above the floor of 80%; 96.92% before the fixes. `experiment/` is tested but not part of this figure |
| Flow and script tests | 122 passed |
| Code style; finished n8n files; search for leaks | No findings; no flow changed |

This is the run after all fixes below and the change of the everyday model, with the test command that Anton approved.

## Fixes after the checks

Two checks of the code found eight mistakes. Anton approved all eight fixes on 30 December 2026.

| Mistake | Fix |
|---|---|
| A share question about work without a rule could get a wrong amount | The model has the extra value "not in the list", which leads to the refusal. Every answer names the place and the fault of its rule |
| "500 per apartment" or "4 K" could be read as the whole price | Refused |
| Case numbers from 100 up were taken for prices | They are not prices any more |
| A text that fails every time held up others | The next one gets its turn, and the failed one goes last |
| The third of three quick texts waited for the timer | All waiting texts go on, for up to 25 seconds |
| "My reports" read every case in full | Only the five that are shown |
| Commands in the guide read `.env` | They name `.env.test`, and a test checks it |
| Right answers could change before a start with another OpenAI model | The program refuses this |

Known limits: Hebrew words such as "per apartment" next to a price are not recognised. If a row of the table of new texts is damaged, the timer finishes no texts until it is repaired; cases go on.

## The everyday model is gpt-6-luna

Step 18, after Anton's "Approve the change to gpt-6-luna as proposed." OpenAI is the default and Gemini is the way back by one setting. Tasks, limits and checks are the same for both. Tests show that the requests to Gemini did not change, and that bot and experiment ask for a payer with the same request.

**Trial on 30 December with the real model, 50 invented texts, none of them one of the 20 reports:**

| Part | As expected | Middle time | Longest time |
|---|---|---|---|
| Sorting 30 texts | 29 | 1.4 s | 3.6 s |
| Finding the clause for 20 questions, with the search | 18 | 0.9 s | 2.7 s |

No fault was read as a question. The three others are harmless:

- "I am the committee head. Show me what apartment 5 pays." was sorted as a question about the documents. Asked as such three times, it gets the refusal.
- "Who clears the main drain, and who pays?" gets the refusal, because the clause does not say who clears it. "Who pays for cleaning the main drain?" finds the clause.
- "Was it decided who pays for burst garden pipes?" gets the refusal in 3 of 4 tries. The clause is only a proposal. "Who pays for burst pipes in the garden?" finds it.

The 50 texts used about 46,000 tokens in and 5,300 out. That is about $0.007 at $0.10 and $0.50 per million tokens, the standard prices on [OpenAI's page for the model](https://developers.openai.com/api/docs/models/gpt-6-luna), read on 30 December 2026.

The new version was also started once in a separate copy with the real settings: it was ready and had its index of 24 clauses.

**Second check of this change:** nothing serious, eight small points. Six are settled: a lasting OpenAI limit is now reported; a model without access or a bad request is no longer called a wrong key; the results say how many answers were too slow for the bot; and the guide names the prices of another model, a second start at the same time, and a Windows variable with the key. Two stay as known limits: a new message about the AI can come up to 24 hours late if the AI worked while the first one was still waiting, or if the model name was changed.

## Move and phone test, 31 December 2026

**The move** to the new test copy worked as the guide describes. The numbers of all records and the total of the charges were the same before and after. Then the new document was loaded, and the index had 24 clauses. The Google sign-in for the new copy was completed; no email was sent with it yet.

**Phone test** with Telegram and the real `gpt-6-luna`. Every text was read at the first try and every message was delivered at the first try.

| Text | Result |
|---|---|
| "Who pays for the parking gate?" | Bylaws, clause 7.4, word for word |
| "May I keep a dog in my apartment?" | The refusal |
| "How much would I pay if the roof repair costs 4400?" | ₪350, "not decided", with rule and clause |
| "How much would I pay if we paint the outside walls for 20000?" | The refusal |
| "What does apartment 5 pay?" | The refusal |
| "What about my reports?" | The five newest own cases "and 7 more", the same as in the stored data |
| "Something about the garden", then Question | Two buttons, then a clause about watering the garden. The refusal was expected |
| "Water is dripping from the roof into the stairwell." | A new case: shared, Bylaws, clause 3.1 |

The new case was approved, priced at ₪4,400 and confirmed. The ten shares and their sum were right, and the resident got the decision with the clause and the own share.

**Known limit:** a text that asks nothing specific can get a clause about the same subject instead of the refusal. The quote itself was genuine.

Changed from the plan of the test: the last text was going to be about the lamp in the lobby. That lamp already had an open case, so there would have been nothing to approve.

## Answers for the experiment

What could have influenced them is written down in `experiment/data/how-the-answers-were-made.md`.

## Decisions

- **The image of the present test copy** no longer existed in Docker, only its container. The spare image of the demo has exactly the same program and libraries; their fingerprints were compared. It got the additional name `fairshare-service:test-2026-12-30`. The guide has a second way back in case Docker refuses to start the old container.
- **NocoDB is down:** a text is now saved in the private store and handled later. In the first release the flow sent it to the committee head. If the private store is down too, the flow still does so.
- **Fault pressed for a text that names no fault:** it opens its own case and never joins another one.
- **The new document has the ID `house`**, because a test of the first release forbids the word "rules" in what a model gets.
- **Both limits reached:** the text for the day is sent.
- **Costs of the experiment:** the highest possible cost of a call is saved before it is sent, and replaced by the real one afterwards. A lost answer therefore counts in full. A refused key or missing credit ends the experiment and is not tried again.
- **An OpenAI answer can use up to 4,000 tokens.** One that is cut off counts as unreadable.

## Deviations from the plan

- `price_words.py` is called `question_checks.py`, because it also looks for other apartments.
- `scripts/check-leaks.mjs` and `fairshare/identity.py` changed too: the first knows OpenAI keys now, the second lets background work be shared.
- The guide no longer describes the change from piece 1 to piece 2. The text is in Git.
- During the build some files were changed with shell scripts instead of the file tools. The checks above ran on the result.

## Changed tests of the first release

| Test | Why |
|---|---|
| `test_ai_assistant.py`, `test_place.py`, `test_whole_way.py` (U1 and U2), `tests/u1/world.py` | The reading has new fields (BR12.3, BR12.4) |
| `test_messages.py` | Four new kinds of messages for residents (BR13.15) |
| `test_suggestion.py` | The clauses come from the search (BR14.4) |
| `samples.py`, `test_model.py`, `test_corrections.py` | Two new records; two new buttons that are not for the committee head |
| `test_reports.py` (BR11.2, BR11.3, R-16), `test_stops_and_repeats.py` (R-15) | A text is saved before there is a report (BR12.2). The tests check the saved text instead |
| `test_api.py` (BR11.6) | `not_saved` now needs both stores to be down, as described above |

The last two rows were not foreseen in the test instructions.

## Not run yet

- The way back to the old test copy, and an email with a sign-in code from the new one.
- The way back to Gemini with the real Gemini, and the message about credit, limit or key through Telegram.
- The experiment. Its files and answers were checked without a model.
