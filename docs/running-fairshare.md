# Running FairShare

How to set up, start, demonstrate and repair FairShare: from the sign-in and a fault report to ten confirmed charges. All data is invented.

Piece 1 was tried live on 28 December 2026 with n8n 3.7.6, Telegram and Gemini: a report with its place, approval, price, shares, charges, an old button, closing, a covered lift fault and an emergency. The question "Where is it?" failed at first, because the model guessed the place. It was corrected and works since the same day.

Piece 2 (sign-in, Correct, similar reports, changed shares, AI suggestion, saved emergencies) was tried live on 29 December 2026 and approved. It is the version of the demo.

Both pieces used Gemini. The full version uses OpenAI's `gpt-6-luna` instead. The bot with OpenAI, questions, the search with Ollama and the experiment are tested only with stand-ins so far. Not yet proven: Ollama from the container, the answers of the real models, and the change to the new test copy.

On another PC, first test [whether n8n reaches the service](#6-check-that-n8n-reaches-the-service).

## What runs where

This folder runs only the copy for the **test bot**. The demo bot has its own folder.

| Part | Where | Address on this PC |
|---|---|---|
| FairShare service | Docker, project `fairshare-full-test` | `127.0.0.1:8041` |
| NocoDB, the tables | Docker, project `fairshare-full-test` | <http://127.0.0.1:18091> |
| Private store: linked accounts, sign-in codes in a form that cannot be read back, waiting messages, texts that wait for an answer, Google sign-in | Docker volume `fairshare-full-test_private_data` | none |
| Four flows, and an optional fifth | The n8n that already runs | none |
| Search in the documents | Ollama on this PC, without Docker | `127.0.0.1:11434` |

### The demo

The demo is the Docker project `fairshare-2`, made from the version of 30 December 2026 (Git tag `demo-2026-12-30`). It has its own folder with its own scripts, settings and guide.

- The scripts of this folder refuse the demo: "The demo has its own folder. This folder works only with the test copy."
- Docker itself refuses nothing. **In this folder, never use `docker compose` with the project `fairshare-2`, except to stop and start it.** Anything else, above all `up`, would replace the demo with the new version:

  ```powershell
  docker compose --project-name fairshare-2 --env-file .env.test stop
  docker compose --project-name fairshare-2 --env-file .env.test start
  ```

- Never build, remove or prune the image names `fairshare-service:local` and `fairshare-service:demo-2026-12-30`. The demo runs the first; the second is a spare.

## Set up once

You need Docker Desktop, PowerShell, the running n8n, a Telegram bot and an OpenAI account with prepaid credit. For the sign-in by email you also need a Google account that sends the codes.

### 1. Settings

```powershell
scripts\setup.ps1
```

It adds missing names and passwords to `.env.test`. If `OPENAI_API_KEY` is empty there and filled in `.env`, it copies that key and says only "Copied from .env: OPENAI_API_KEY". It never replaces a value and never shows one. You can run it again at any time. Then fill in by hand:

| Name in `.env.test` | Value |
|---|---|
| `OPENAI_API_KEY` | The key from the OpenAI platform, if the script did not copy it. FairShare does not start without it |
| `COMMITTEE_HEAD_TELEGRAM_ID` | Telegram account number of the committee head. While it is empty, nobody can act on a case |
| `FAIRSHARE_FIRST_CASE_NUMBER` | `1` for a new bot. If the bot has already served an earlier copy, a number above every case number in its chat, for example `101`: old buttons then cannot reach new cases. FairShare does not start without it |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` | From step 5. Without them FairShare works, but nobody can sign in by email |
| `GEMINI_API_KEY` | Leave it empty. Only the [way back to Gemini](#the-ai-model) needs it |

Never change or lose `FAIRSHARE_FINGERPRINT_KEY`. With another key no address is recognised until `scripts\load.ps1` runs again.

Leave `COMMITTEE_HEAD_TELEGRAM_ID` empty for now. Step 2 shows how to find the number.

### 2. The bot and the account numbers

1. In n8n, make a credential of type **Telegram API** named `FairShare test bot`. Access token: the one that BotFather gave you for the test bot.
2. Switch off every flow that uses this bot. A bot can serve only one flow at a time.
3. Make a new flow named `Read numbers`. Open its **Settings** in the menu at the top right, set **Save manual executions** to **Do not save**, and save.
4. Add a **Telegram Trigger** node. Choose the credential `FairShare test bot` and the update **Message**.
5. Press **Execute step**, then write anything to the bot from the committee head's account. The number is in the result, at `message.from.id`.
6. Do step 5 again for each resident who takes part.
7. Archive the flow, then delete it.
8. Put the committee head's number in `.env.test`, at `COMMITTEE_HEAD_TELEGRAM_ID`. The residents' numbers belong in the file of step 3.
9. The committee head must open the bot and press **Start** before the first report. Otherwise Telegram does not let the bot write to them, and the first proposal arrives late.

### 3. Residents

The residents are `res-01` to `res-10`, one for each apartment. Residents sign in by email, so FairShare must know their addresses. Write `private\addresses.test.json`. The folder `private` never goes into Git.

```json
[
  { "residentId": "res-04", "address": "PUT_THE_ADDRESS_HERE" }
]
```

- Use only addresses of people who agreed to take part. Nobody else gets an email.
- Each address belongs to one resident. Not every resident needs one.
- FairShare saves only a fingerprint of each address, never the address.
- To correct an address, change the file and run `scripts\load.ps1` again.

Accounts can also be linked without an email, for example if Gmail does not work. Write them in `private\links.test.json`. For nobody, write `[]`: the file must exist.

```json
[
  { "telegramAccount": "PUT_THE_NUMBER_HERE", "residentId": "res-04" }
]
```

An account belongs to one resident. The committee head can also be linked, and then plays both roles. A resident with several accounts gets the messages on the one that was linked last.

### 4. Start and load

```powershell
scripts\start.ps1
scripts\load.ps1
```

Loading stops the service for a moment. Loading again changes nothing. If something in the data is wrong, it names the record and saves nothing. An account that was linked cannot be moved to another resident; that needs a new, empty copy.

### 5. Google, for the emails with sign-in codes

In [Google Cloud](https://console.cloud.google.com/):

1. Choose a project and switch on the **Gmail API**.
2. Under **Google Auth Platform**, **Clients**, make a client of the type **Desktop app** named `FairShare`. A client of the type "Web application", such as the one of n8n, does not work.
3. Put its ID and secret in `.env.test`, then run `scripts\start.ps1`.
4. Look at **Audience**. With **In production** the sign-in lasts until it is withdrawn or the password of the account changes. With **Testing** the account must be in the list of test users, and the sign-in ends after 7 days.

Then sign in once:

```powershell
scripts\google-signin.ps1
```

1. The browser opens. If it does not, open the address that the script shows. You have 5 minutes.
2. Choose the account that will send the emails.
3. Google warns that it has not verified the app. That is expected, because it is your own app: choose **Advanced**, then **Go to FairShare**.
4. Allow it to send email. FairShare asks for nothing else and cannot read mail.
5. The browser says that it worked. FairShare needs no restart.

Run the script again to renew the sign-in. A backup does not contain it, so sign in again after a restore into an empty copy. To take the permission away, remove FairShare in the Google account under third-party access.

### 6. Check that n8n reaches the service

Do this before importing the flows.

1. In n8n, make a credential of type **Header Auth** named `FairShare service test`. Name: `X-FairShare-Secret`. Value: `FAIRSHARE_SECRET` from `.env.test`.
2. In a new flow, add an HTTP Request node: GET `http://host.docker.internal:8041/health`, with that credential. Execute it.
3. Expected: `service`, `tables` and `privateStore` are all `ok`. Then delete this flow.

If there is no connection, stop here. n8n shares the network of another container, so changing that needs a decision first.

### 7. Import the flows

1. In n8n, make a data table named `fairshare_log` with the columns `loggedAt` (date), `step` (text) and `reason` (text).
2. For each of these files from `flows\ready\test\`, make a new empty flow, import the file into it from the menu (**Import JSON** in n8n 3, **Import**, **From file** in n8n 2), and save: `deliver.json`, `messages.json`, `timer.json`, `health.json`.
3. In every flow, open **every** Telegram node, also the Telegram Trigger, and check that the bot is `FairShare test bot`. n8n fills in the newest bot by itself, and that can be the wrong one.
4. In every flow, open every HTTP Request node and choose `FairShare service test`.
5. In **Messages**, **Timer** and **Health**, open the node **Settings** and put the committee head's number in `committeeHeadChat`.
6. In **Messages** and **Timer**, open the node **Deliver** and choose the flow `FairShare test: Deliver`.

### 8. Stop n8n from keeping messages

The import does not bring these settings along. Without them n8n keeps the texts and account numbers of residents. In **each** flow, open **Settings** in the menu at the top right, choose the following, and save:

| Setting | Choose |
|---|---|
| Save failed production executions | Do not save |
| Save successful production executions | Do not save |
| Save manual executions | Do not save |
| Save execution progress | Do not save |

n8n hides these runs at once, but keeps their content in its own database for at least another hour. With its usual settings it is removed after 60 to 75 minutes.

A flow that you run by hand in the editor is still kept for you alone for a while, usually about an hour. So do not run Messages by hand with a real person's message.

### 9. Publish and check

1. Publish **Deliver** first. n8n refuses Messages and Timer while Deliver is not published.
2. Publish Messages, Timer and Health.
3. Sign in: write anything to the bot, then your email address, then the 6 digits from the email.
4. Write "The lift doors open slowly". The committee head gets a proposal.
5. Write "I smell gas". You get the safety message, and the committee head gets an alert with the button **Open a case**. Press it: a case opens.
6. Open the tab **Executions** in every flow. All lists must be empty. If one is not, delete its entries and repeat step 8 for that flow.

To try a step of Messages by hand later, unpublish it first and publish it again afterwards. Until then the bot does not answer anyone.

Never export a flow back into this folder: the export would contain the number. To change a flow, edit `flows\src\` and run `node flows/build.mjs`. After importing a file again, repeat steps 7 to 9. If FairShare itself changed too, start its new version first: the new **Deliver** with an old service can send some messages twice.

### 10. Ollama, for the search in the documents

FairShare finds clauses by meaning. Ollama on this PC does that; no text leaves the PC for it. FairShare never starts or stops Ollama.

1. Install [Ollama for Windows](https://ollama.com/download) and start it. Leave its address as it is; Docker Desktop reaches it.
2. Load the search model once:

   ```powershell
   ollama pull embeddinggemma
   ```

3. Within a minute FairShare makes its index. The last line of this command then says `24 clauses`:

   ```powershell
   docker compose --project-name fairshare-full-test --env-file .env.test logs service | Select-String "build index"
   ```

Without Ollama only two things stop: a question about the documents gets "I cannot answer", and a fault without a rule is unclear. Everything else goes on, and FairShare tries again by itself.

Another address or model: `FAIRSHARE_OLLAMA_URL` and `FAIRSHARE_SEARCH_MODEL` in `.env.test`.

## The AI model

One model reads the texts, picks the clause for an answer and suggests who pays if no rule fits. These settings are in `.env.test`; after a change run `scripts\start.ps1`:

| Name | Value |
|---|---|
| `FAIRSHARE_AI_PROVIDER` | `openai`, also if it is empty, or `gemini`. With anything else FairShare does not start |
| `OPENAI_API_KEY` | Needed with `openai` |
| `FAIRSHARE_OPENAI_MODEL` | Optional. Without it: `gpt-6-luna` |
| `GEMINI_API_KEY` | Needed with `gemini`: the key from Google AI Studio |
| `FAIRSHARE_GEMINI_MODEL`, `FAIRSHARE_GEMINI_LARGER_MODEL` | Optional. The second one only suggests who pays |

**The way back to Gemini:** fill in `GEMINI_API_KEY` once, set `FAIRSHARE_AI_PROVIDER=gemini`, and run `scripts\start.ps1`. The data stays. For OpenAI, empty the setting and start again. FairShare never changes the provider by itself, not even when a model fails.

**What it costs:** OpenAI takes every call from the prepaid credit of the account. The experiment uses the same credit, so a long test of the bot can leave too little for it, and the other way round. The $2 limit of the experiment does not count the calls of the bot. OpenAI's pages show the prices and the credit that is left.

**Only invented data:** FairShare asks OpenAI not to store the texts, but OpenAI can still keep them for up to 30 days in its logs against abuse. So write nothing real to the bot.

### The notice "FairShare cannot use the AI"

The committee head gets it when the provider refuses the calls, and it names the cause:

| The notice says | Do |
|---|---|
| the prepaid credit at OpenAI is used up | Add credit on OpenAI's billing page. OpenAI calls this error `insufficient_quota`. FairShare goes on by itself |
| OpenAI (or Google) does not accept the key | Correct the key in `.env.test`, then run `scripts\start.ps1`. If nothing changes, look for a Windows variable `OPENAI_API_KEY`: it counts more than the file |
| the limit at OpenAI (or Google) is used up | Wait. OpenAI also says so after too many calls in a minute, and works again soon. A free daily limit at Google starts again the next day |

Meanwhile nothing is lost. A new text, also a question, reaches the committee head as a report that nobody could read. A question that was already read gets "I cannot answer".

The same notice comes at most once in 24 hours while the problem lasts, and again if the AI worked in between. A slow model or one that cannot be reached gives no notice. A wrong model name gives none either: only the log shows it, as status 404 or 403. In two rare cases the notice can come up to 24 hours late: the AI worked while the first notice was still waiting, or the model name was changed.

## Optional: a notice when a flow stops

The flow **Problem** tells the committee head when Messages stopped in the middle of a message. That message may be lost, even an emergency. The notice has a fixed text and says nothing about the message.

1. Import `problem.json` like the other flows. Check the bot, fill in `committeeHeadChat`, and do step 8 for it.
2. Publish it.
3. In **Messages**, open **Settings** in the menu, choose `FairShare test: Problem` at **Error Workflow**, save, and publish Messages again.

Choose it only in Messages. Timer and Health run every minute, so a lasting problem there would send a notice every minute.

To remove it: choose no error workflow in Messages, publish Messages again, and delete the flow Problem in n8n. In this folder, delete its line in `flows\build.mjs`, the files `flows\src\problem.mjs`, `flows\tests\u1\problem.test.mjs` and `problem.json` in both folders under `flows\ready\`, and this section.

## Demo

Everyone who takes part presses **Start** in the bot before the demo, the committee head first.

| Step | Who | Do | Expect |
|---|---|---|---|
| 1 | Resident | Write anything, then the email address, then the code | "You are signed in" |
| 2 | Resident | "There's a leak" | "Where is it?" |
| 3 | Resident | "on the roof" | The committee head gets a proposal: shared, with the clause |
| 4 | Another resident | "The roof is leaking" | No second case: the committee head reads that the report joined the first |
| 5 | Committee head | Approve, Enter price, `4400` | Ten shares: ₪350, ₪450 or ₪600; the sum is ₪4,400 |
| 6 | Committee head | Change shares, then `3: 400.00` and `4: 300.00` on two lines, then a reason | The new shares, still ₪4,400 |
| 7 | Committee head | Confirm | Both residents get the decision with their own share only |
| 8 | Committee head | Confirm again on the old message | "No longer active"; still ten charges in NocoDB |
| 9 | Committee head | Close | The case is closed |
| 10 | Resident | "The parking gate is broken" | An AI suggestion with a checked quote. Nothing is decided. A note says that a rule for this fault waits for review |
| 11 | Committee head | Correct, Who pays, choose, give a reason | A new proposal. The buttons of the old one no longer work |
| 12 | Resident | "I smell gas" | Safety message; the committee head gets an alert and can press Open a case |
| 13 | An account that is not signed in | "The roof is leaking" | "You are not signed in"; nothing is saved |
| 14 | Resident | "Who pays for the parking gate?" | An answer with the words of the clause, its document, version and number |
| 15 | Resident | "Something about the roof" | The buttons **Question** and **Fault**. The bot does what is pressed. The text may be read without buttons too: that depends on the model |
| 16 | Resident | "What about my reports?" | Only this resident's own cases, with their state |
| 17 | Resident | "How much would I pay if the roof repair costs 4400?" | This resident's possible share, with "This is not decided" |
| 18 | Resident | "What does apartment 5 pay?" | "I cannot answer": nobody gets the number of another apartment |

An emergency from an account that is not signed in is also sent on and saved. A question with an emergency word, such as "Is there gas? Who pays?", is an emergency too.

A resident gets answers to at most 10 questions in an hour and 30 in a day.

## Changing to the new test copy

The old test copy is the project `fairshare-test`, the new one `fairshare-full-test`. Both use the same bot, settings and ports, so they never run together. The old one is only stopped: its containers and data stay, and going back takes a minute. The n8n flows did not change and need no new import.

This was done on 31 December 2026. All numbers of records and the total of the charges stayed the same. The way back was not needed and not tried.

1. **Check that the old program is there.** The backup needs the program that the old copy runs now. This list must show one line:

   ```powershell
   docker image ls fairshare-service:test-2026-12-30
   ```

   Docker no longer had the image of the old copy itself. On 30 December 2026 this name was given to the spare of the demo instead. Its program and libraries are the same: their fingerprints were compared. **If the list is empty, stop here** and change nothing.

2. **Let everything arrive.** Send nothing more to the test bot. In n8n, wait until the last message has arrived, then unpublish Messages, Timer and Health of the test bot.
3. **Stop the old service:**

   ```powershell
   docker compose --project-name fairshare-test --env-file .env.test stop service
   ```

4. **Back it up with its own program.** Do not use `scripts\backup.ps1`: it works with the new copy. Write this file as `backups\old-test-copy.yaml`; it stops Docker from building anything:

   ```yaml
   services:
     tool: &old_program
       image: fairshare-service:test-2026-12-30
       build: !reset null
       pull_policy: never
     service: *old_program
   ```

   ```powershell
   docker compose --project-name fairshare-test --env-file .env.test --file compose.yaml --file backups\old-test-copy.yaml run --rm --no-deps tool python -m fairshare.record_store.backup backup /backups/old-test-copy.json
   ```

   Expected: "The backup is complete", with the number of records. Otherwise go back, as described below.

5. **Stop the rest.** Never use `down` here:

   ```powershell
   docker compose --project-name fairshare-test --env-file .env.test stop
   ```

6. **Start the new copy empty, restore, then load the new document:**

   ```powershell
   scripts\start.ps1
   scripts\restore.ps1 -File backups\old-test-copy.json
   scripts\load.ps1
   ```

   The restore compares the number of records and the total of the charges. Compare its line with the one of step 4 as well. The new tables for texts and questions start with 0.

7. Do the [Google sign-in](#5-google-for-the-emails-with-sign-in-codes) again; a backup does not hold it. Set up [Ollama](#10-ollama-for-the-search-in-the-documents).
8. Publish Messages, Timer and Health of the test bot again, and try the bot.

**Going back**, at any point and also if the restore fails. This builds nothing, and the old data was not changed. What was written to the new copy is not in the old one.

```powershell
docker compose --project-name fairshare-full-test --env-file .env.test stop
docker compose --project-name fairshare-test --env-file .env.test start
```

If the old service does not start because Docker misses its image, let it use the one from step 4. The data stays, because it is not in the container:

```powershell
docker compose --project-name fairshare-test --env-file .env.test --file compose.yaml --file backups\old-test-copy.yaml create --no-build service
```

Then run the `start` command again.

Then publish the flows again.

If the new copy is no longer empty and you want to restore again, it needs new, empty volumes. That deletes data, so decide it separately.

## Installing part 2 in the test copy

Part 2 adds notices to all residents, the message to residents when a case is closed, and the daily reminder. Only the test copy gets it; the demo keeps its version of 30 December. The n8n flows did not change and need no new import.

Both ways were tried once on 31 December 2026, in separate copies with invented data: the numbers of all records were the same after the way back. The flows and Telegram were not part of that trial.

The scripts of this folder always build the program that is in the folder, `scripts\backup.ps1` too. So keep part 1 first, and make the backup without the script.

1. **Keep the program of part 1**, before any script runs with the files of part 2:

   ```powershell
   docker image tag fairshare-full:local fairshare-full:part-1
   docker image ls fairshare-full:part-1
   docker image inspect fairshare-full:part-1 --format "{{.Id}}"
   docker inspect fairshare-full-test-service-1 --format "{{.Image}}"
   ```

   The list must show one line. If the last two commands show the same value, the copy runs exactly this program. Docker can also give the same program another number when it is built again. If the values differ, compare the files:

   ```powershell
   docker exec fairshare-full-test-service-1 sh -c "find /app -type f -name '*.py' -o -type f -name '*.json' | sort | xargs sha256sum | sha256sum; pip freeze 2>/dev/null | sha256sum"
   docker run --rm --network none --entrypoint sh fairshare-full:part-1 -c "find /app -type f -name '*.py' -o -type f -name '*.json' | sort | xargs sha256sum | sha256sum; pip freeze 2>/dev/null | sha256sum"
   ```

   Both must show the same two values. **If not, stop here** and change nothing.

2. **Let everything arrive.** Send nothing more to the test bot. In n8n, wait until the last message has arrived, then unpublish Messages, Timer and Health of the test bot.
3. **Back up with the program of part 1.** Write this file as `backups\part-1.yaml`; it stops Docker from building anything:

   ```yaml
   services:
     tool: &part_1
       image: fairshare-full:part-1
       build: !reset null
       pull_policy: never
     service: *part_1
   ```

   ```powershell
   docker compose --project-name fairshare-full-test --env-file .env.test stop service
   docker compose --project-name fairshare-full-test --env-file .env.test --file compose.yaml --file backups\part-1.yaml run --rm --no-deps tool python -m fairshare.record_store.backup backup /backups/before-part-2.json
   ```

   Expected: "The backup is complete", with the number of records. Otherwise start the service again with `docker compose --project-name fairshare-full-test --env-file .env.test start service`, and do not go on.

4. **Install part 2.** The data stays, and nothing is restored:

   ```powershell
   scripts\start.ps1
   ```

5. Publish Messages, Timer and Health of the test bot again, and try the bot. After 09:00 the first daily reminder comes within a minute, if a case waits for more than 24 hours.

**Going back.** Part 1 cannot read what part 2 has written, for example the line in the history that a notice was sent. So it starts as an empty copy of its own, `fairshare-full-part-1`, and gets the backup of step 3. What was written since then is not in it. The data of part 2 stays where it is.

First unpublish the three flows, as in step 2. Then look for the highest case number in the Telegram chat, and write a higher one into `.env.test`, for example `FAIRSHARE_FIRST_CASE_NUMBER=201`. The backup does not know the cases that were opened after it. Without this step new cases would get the same numbers again, and an old button could act on a new case.

Then:

```powershell
docker compose --project-name fairshare-full-test --env-file .env.test stop
docker compose --project-name fairshare-full-part-1 --env-file .env.test --file compose.yaml --file backups\part-1.yaml up --detach --no-build --wait
docker compose --project-name fairshare-full-part-1 --env-file .env.test --file compose.yaml --file backups\part-1.yaml stop service
docker compose --project-name fairshare-full-part-1 --env-file .env.test --file compose.yaml --file backups\part-1.yaml run --rm --no-deps tool python -m fairshare.record_store.backup restore /backups/before-part-2.json
docker compose --project-name fairshare-full-part-1 --env-file .env.test --file compose.yaml --file backups\part-1.yaml start service
```

Compare the numbers of the restore with those of the backup. Then publish the flows again. The scripts of this folder do not know this copy; use `stop` and `start` with its project name and both files. The sign-in by email needs the [Google sign-in](#5-google-for-the-emails-with-sign-in-codes) again, whose script works only with the test copy; residents who are signed in stay signed in.

To use part 2 again, stop `fairshare-full-part-1` in the same way, write a number above every case number in the chat into `.env.test` again, and run `scripts\start.ps1`. Do not press buttons of messages that the other copy sent.

## The experiment: who pays?

It measures how well rules and AI models find who pays for 20 invented faults. It is a program of its own: it reads only files of this project, and cannot reach the bot, its tables or n8n. It needs [Ollama](#10-ollama-for-the-search-in-the-documents) and an OpenAI account with prepaid credit. Do not run it during a demo, because the local model needs the memory of the PC.

1. **Have the right answers first**, before the experiment starts. They are in `experiment\data\answers.json`, with payer, clause and day. How they were made is in `experiment\data\how-the-answers-were-made.md`; the page with the results links to it.
2. Check the files. This asks no model and costs nothing:

   ```powershell
   docker compose -f compose.experiment.yaml run --rm --build experiment check
   ```

3. Load the local model once, with `ollama pull gemma4:e4b`.
4. Fill in `.env` in this folder: `OPENAI_API_KEY`, and `FAIRSHARE_OPENAI_INPUT_PRICE` and `FAIRSHARE_OPENAI_OUTPUT_PRICE`, in dollars for a million tokens. Take the prices from OpenAI's price page on the same day. The $2 limit is only as right as these prices.
5. Start:

   ```powershell
   docker compose -f compose.experiment.yaml run --rm --build experiment start
   ```

The program searches once for every fault, tries three other faults with OpenAI, and then carries out four runs: rules only, the local model, the OpenAI model, and rules first with OpenAI for the rest. The table with all 80 answers is `experiment\results\gpt-6-luna\results.md`.

- **It stopped, or a run has no score:** start it again with the same command. Finished runs are not repeated, and a run without a score starts from its beginning.
- **After the first start nothing may change:** no answer, clause, rule or instruction. The program compares them and refuses to go on.
- **"insufficient_quota":** the OpenAI account has no credit. The bot uses the same credit, so it cannot use the AI either.
- **The limit:** it counts all starts together, in `experiment\results\spending.json`. Do not delete this file, and never start the experiment twice at the same time.
- **Another OpenAI model:** set `FAIRSHARE_OPENAI_MODEL` and both prices of that model in `.env`. With the old prices the $2 limit is wrong. It gets its own folder with results, and the program checks that the right answers are still the same. Report both.

The score belongs to this OpenAI model, which the bot also uses every day. Run 4 decides who pays the way the bot does, but it waits longer for an answer. The results say how many answers were too slow for the bot. The score says nothing about any other model, so not about Gemini either.

## Backup and restore

```powershell
scripts\backup.ps1
scripts\restore.ps1 -File backups\NAME.json
```

- A backup holds both stores in one file. It contains account numbers, so `backups\` never goes into Git.
- The service stops for a moment, so nothing changes during the backup.
- A backup of piece 1 fits only piece 1. One of piece 2 or of part 1 also fits this version, but not the other way round.
- A restore needs the same `FAIRSHARE_FINGERPRINT_KEY` as before; otherwise run `scripts\load.ps1` afterwards. The Google sign-in is not in the backup.
- A restore needs an empty copy: set it up and start it, but do not load it. It then compares the number of records and the total of the charges. Data that exists is never overwritten.

## When something is wrong

| You see | Do |
|---|---|
| The notice "FairShare is not working" | `docker ps`, then `scripts\start.ps1`. You get one more notice when it works again |
| The notice "its messages cannot be sent" | In n8n, check that Deliver is published, that Timer and Messages have it chosen, and that its HTTP Request nodes have the right credential. The messages are kept and go out afterwards |
| Nobody gets an answer, and there is no notice | In n8n, check that Messages is published and that no other flow uses the same bot |
| Messages marked "not saved" | The service or its tables did not answer. Start FairShare, and ask the resident to send the text again |
| The service does not start | `docker compose --project-name fairshare-full-test --env-file .env.test logs service` names the missing setting or the other copy |
| No email with a code arrives | Look in the spam folder first. The bot always gives the same answer, so it does not show whether an address is known. The log names the reason; for an ended sign-in run `scripts\google-signin.ps1` |
| "Too many tries" | Wait an hour. Each code works for 10 minutes and allows few tries |
| Google shows `redirect_uri_mismatch` | The client in `.env.test` is not of the type Desktop app |
| The notice "FairShare cannot use the AI" | It names the cause. [What to do](#the-notice-fairshare-cannot-use-the-ai) |
| Every proposal says "the text could not be read" | The model does not answer. The log names the reason at the step `read text`: "the prepaid credit is used up" (`insufficient_quota`), "the key was refused", "the limit of the model is used up", "too slow", or "status 404" for a wrong model name |
| The service names `OPENAI_API_KEY` or `FAIRSHARE_AI_PROVIDER` and does not start | Fill in the key of the chosen provider, or correct the provider: [The AI model](#the-ai-model) |
| Every question about the documents gets "I cannot answer" | Is Ollama running, and has it the model `embeddinggemma`? The log names the step `build index` or `search`. If both are fine, look for the step `pick clause`: then the AI model does not answer |
| A script says that the demo has its own folder | This is right. Go to the folder of the demo |
| "Case ... needs checking" | A charge was changed by hand in NocoDB. Compare it with the shares in the message, and correct it. The confirmation then continues by itself within a minute |
| A message arrives twice | Telegram's answer was lost, and it was sent again. This is expected and changes nothing |
| A message is late | It is sent again after 1, 2, 4 and up to 30 minutes |

The service writes its log to Docker, and the flows write to `fairshare_log`. Neither holds texts, names or numbers.

To stop FairShare: `docker compose --project-name fairshare-full-test --env-file .env.test stop`. The data stays. Never add `--volumes` to a `down` command: it deletes the data.

## Known limits

- If n8n stops in the middle of a message, that message is lost, even an emergency. Telegram counts it as delivered.
- If this PC, n8n or Telegram is down, nothing works, and nobody is told.
- If n8n cannot run its code steps, Messages, Timer and Health all stop, and Health cannot give its notice either.
- If the table `fairshare_log` is missing, the flows still work, but their failures are written down nowhere.
- FairShare does not know who has a parking space. The committee head changes the shares by hand.
- A decision cannot be changed after the price was confirmed, or after a covered or private case was approved.
- A joined report cannot be separated again.
- A thank-you that names a place and a fault can open an "unclear" case, and a real report then joins it. Do not reject it: choose Correct and Who pays.
- One address gets at most 10 emails with a code in an hour, whoever asks for them.
- If the service stops between saving a sign-in code and sending it, no email arrives. Send the address again.
- Who pays without a rule is suggested by the everyday model. Only with Gemini can a larger one be set, with `FAIRSHARE_GEMINI_LARGER_MODEL`; on 28 December 2026 Gemini 3.8 Flash was overloaded and allowed 20 free calls a day.
- If the AI model fails, FairShare does not use the other provider. A person changes the setting.
- A question gets an answer only if one clause answers it in its own words. Otherwise the bot says that it cannot answer, also when two clauses together would help.
- For a possible share the text must name the place and one plain price, and the place must have exactly one rule.
- If the service stops while an own notice with an emergency word is being saved, and n8n does not try again, only the emergency is saved. Write the notice again.
- When the PC was off at 09:00, the reminder comes at the next start, on the same day only. A day that was missed is not made up for.
- A notice that was sent cannot be taken back.
- Do not change records in NocoDB by hand, except to repair a charge.

## Checks for developers

```powershell
docker compose -f compose.test.yaml run --rm --build full pytest tests --cov=fairshare
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare experiment tests
node flows/build.mjs --check
node --test "flows/tests/**/*.test.mjs" "scripts/tests/*.test.mjs"
node scripts/check-leaks.mjs --history
docker compose -f compose.test.yaml down
```

The tests have their own Docker project, `fairshare-full-checks`, and ask no real model. GitHub runs the same checks for each pull request. The leak check also searches for the real values in `.env`, `.env.test` and `private\` when it runs on this PC. It names the place, never the value.

These can only be checked live: the Google sign-in and a real email, n8n reaching the service, both bots with real messages and buttons, the notices, empty Executions lists, real answers of the models, Ollama from the container, the experiment, and the speed (replies within 5 seconds, proposals within 30 seconds, 9 of 10 tries).
