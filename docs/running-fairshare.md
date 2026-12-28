# Running FairShare

How to set up, start, demonstrate and repair piece 1: from a fault report to ten confirmed charges. All data is invented.

Tried live on 28 December 2026 with n8n 3.7.6, Telegram and Gemini: a report with its place, approval, price, shares, charges, an old button, closing, a covered lift fault and an emergency. The question "Where is it?" failed at first, because the model guessed the place. It was corrected and works since the same day. On another PC, first test [whether n8n reaches the service](#5-check-that-n8n-reaches-the-service).

## What runs where

| Part | Where | Address on this PC |
|---|---|---|
| FairShare service | Docker, project `fairshare` | `127.0.0.1:8040` |
| NocoDB, the tables | Docker, project `fairshare` | <http://127.0.0.1:18090> |
| Private store: linked accounts, waiting messages | Docker volume `fairshare_private_data` | none |
| Four flows, and an optional fifth | The n8n that already runs | none |

There can be a second copy for the test bot, with its own data. Add `-Copy test` to any script. It uses `.env.test`, `private\links.test.json` and the ports 8041 and 18091.

## Set up once

You need Docker Desktop, PowerShell, the running n8n, a Telegram bot and a Gemini key.

### 1. Settings

```powershell
scripts\setup.ps1
```

It adds missing passwords to `.env`, and changes and shows nothing else. You can run it again at any time. Then fill in by hand:

| Name in `.env` | Value |
|---|---|
| `GEMINI_API_KEY` | The key from Google AI Studio |
| `COMMITTEE_HEAD_TELEGRAM_ID` | Telegram account number of the committee head. While it is empty, nobody can act on a case |

Leave the second one empty for now. Step 2 shows how to find the number.

### 2. The bot and the account numbers

1. In n8n, make a credential of type **Telegram API** named `FairShare bot`. Access token: the one that BotFather gave you.
2. Switch off every flow that uses this bot. A bot can serve only one flow at a time.
3. Make a new flow named `Read numbers`. Open its **Settings** in the menu at the top right, set **Save manual executions** to **Do not save**, and save.
4. Add a **Telegram Trigger** node. Choose the credential `FairShare bot` and the update **Message**.
5. Press **Execute step**, then write anything to the bot from the committee head's account. The number is in the result, at `message.from.id`.
6. Do step 5 again for each resident who takes part.
7. Archive the flow, then delete it.
8. Put the committee head's number in `.env`, at `COMMITTEE_HEAD_TELEGRAM_ID`. The residents' numbers belong in the file of step 3.
9. The committee head must open the bot and press **Start** before the first report. Otherwise Telegram does not let the bot write to them, and the first proposal arrives late.

### 3. Residents

Write `private\links.json`. This folder never goes into Git. The residents are `res-01` to `res-10`, one for each apartment.

```json
[
  { "telegramAccount": "PUT_THE_NUMBER_HERE", "residentId": "res-04" }
]
```

The list can stay empty (`[]`) at first. Add accounts later and run `scripts\load.ps1` again.

An account belongs to one resident. The committee head can also be linked, and then plays both roles.

### 4. Start and load

```powershell
scripts\start.ps1
scripts\load.ps1
```

Loading stops the service for a moment. Loading again changes nothing. If something in the data is wrong, it names the record and saves nothing. An account that was linked cannot be moved to another resident; that needs a new, empty copy.

### 5. Check that n8n reaches the service

Do this before importing the flows.

1. In n8n, make a credential of type **Header Auth** named `FairShare service`. Name: `X-FairShare-Secret`. Value: `FAIRSHARE_SECRET` from `.env`.
2. In a new flow, add an HTTP Request node: GET `http://host.docker.internal:8040/health`, with that credential. Execute it.
3. Expected: `service`, `tables` and `privateStore` are all `ok`. Then delete this flow.

If there is no connection, stop here. n8n shares the network of another container, so changing that needs a decision first.

### 6. Import the flows

1. In n8n, make a data table named `fairshare_log` with the columns `loggedAt` (date), `step` (text) and `reason` (text).
2. For each of these files from `flows\u1\demo\`, make a new empty flow, import the file into it from the menu (**Import JSON** in n8n 3, **Import**, **From file** in n8n 2), and save: `deliver.json`, `messages.json`, `timer.json`, `health.json`.
3. In every flow, open **every** Telegram node, also the Telegram Trigger, and check that the bot is `FairShare bot`. n8n fills in the newest bot by itself, and that can be the wrong one.
4. In every flow, open every HTTP Request node and choose `FairShare service`.
5. In **Messages**, **Timer** and **Health**, open the node **Settings** and put the committee head's number in `committeeHeadChat`.
6. In **Messages** and **Timer**, open the node **Deliver** and choose the flow `FairShare: Deliver`.

### 7. Stop n8n from keeping messages

The import does not bring these settings along. Without them n8n keeps the texts and account numbers of residents. In **each** flow, open **Settings** in the menu at the top right, choose the following, and save:

| Setting | Choose |
|---|---|
| Save failed production executions | Do not save |
| Save successful production executions | Do not save |
| Save manual executions | Do not save |
| Save execution progress | Do not save |

n8n hides these runs at once, but keeps their content in its own database for at least another hour. With its usual settings it is removed after 60 to 75 minutes.

A flow that you run by hand in the editor is still kept for you alone for a while, usually about an hour. So do not run Messages by hand with a real person's message.

### 8. Publish and check

1. Publish **Deliver** first. n8n refuses Messages and Timer while Deliver is not published.
2. Publish Messages, Timer and Health.
3. Write "The lift doors open slowly" to the bot from a linked account. The committee head gets a proposal.
4. Write "I smell gas". You get the safety message, and the committee head gets an alert.
5. Open the tab **Executions** in every flow. All lists must be empty. If one is not, delete its entries and repeat step 7 for that flow.

To try a step of Messages by hand later, unpublish it first and publish it again afterwards. Until then the bot does not answer anyone.

Never export a flow back into this folder: the export would contain the number. To change a flow, edit `flows\src\` and run `node flows/build.mjs`. After importing a file again, repeat steps 6 to 8.

### The second copy, for the test bot

Do steps 2 to 8 again, with these differences:

- Bot: its own Telegram credential, for example `FairShare test bot`.
- Service: its own Header Auth credential, for example `FairShare service test`, with `FAIRSHARE_SECRET` from `.env.test`. The address in step 5 has port 8041.
- Flows: the files from `flows\u1\test\`. Their names begin with `FairShare test`. In **Deliver**, choose `FairShare test: Deliver`.

## Optional: a notice when a flow stops

The flow **Problem** tells the committee head when Messages stopped in the middle of a message. That message may be lost, even an emergency. The notice has a fixed text and says nothing about the message.

1. Import `problem.json` like the other flows. Check the bot, fill in `committeeHeadChat`, and do step 7 for it.
2. Publish it.
3. In **Messages**, open **Settings** in the menu, choose `FairShare: Problem` at **Error Workflow**, save, and publish Messages again.

Choose it only in Messages. Timer and Health run every minute, so a lasting problem there would send a notice every minute.

To remove it: choose no error workflow in Messages, publish Messages again, and delete the flow Problem in n8n. In this folder, delete its line in `flows\build.mjs`, the files `flows\src\problem.mjs`, `flows\tests\u1\problem.test.mjs` and `problem.json` in both folders under `flows\u1\`, and this section.

## Demo

Everyone who takes part presses **Start** in the bot before the demo, the committee head first. A linked account gets no reply to that and no case opens; other accounts are asked to sign in.

| Step | Who | Do | Expect |
|---|---|---|---|
| 1 | Resident | "There's a leak" | "Where is it?" |
| 2 | Resident | "on the roof" | The committee head gets a proposal: shared, with the clause |
| 3 | Committee head | Approve, Enter price, `4400` | Ten shares: ₪350, ₪450 or ₪600; the sum is ₪4,400 |
| 4 | Committee head | Confirm | The resident gets the decision with their own share only |
| 5 | Committee head | Confirm again on the old message | "No longer active"; still ten charges in NocoDB |
| 6 | Committee head | Close | The case is closed |
| 7 | Resident | "The lift doors open slowly" | Covered by the lift contract; no price |
| 8 | Anyone | "I smell gas" | Safety message, and an alert to the committee head |
| 9 | An account that is not linked | "The roof is leaking" | "Please sign in"; nothing is saved |

## Backup and restore

```powershell
scripts\backup.ps1
scripts\restore.ps1 -File backups\NAME.json -Copy test
```

- A backup holds both stores in one file. It contains account numbers, so `backups\` never goes into Git.
- The service stops for a moment, so nothing changes during the backup.
- A restore needs an empty copy: set it up and start it, but do not load it. It then compares the number of records and the total of the charges. Data that exists is never overwritten.

## When something is wrong

| You see | Do |
|---|---|
| The notice "FairShare is not working" | `docker ps`, then `scripts\start.ps1`. You get one more notice when it works again |
| The notice "its messages cannot be sent" | In n8n, check that Deliver is published, that Timer and Messages have it chosen, and that its HTTP Request nodes have the right credential. The messages are kept and go out afterwards |
| Nobody gets an answer, and there is no notice | In n8n, check that Messages is published and that no other flow uses the same bot |
| Messages marked "not saved" | The service or its tables did not answer. Start FairShare, and ask the resident to send the text again |
| The service does not start | `docker compose --project-name fairshare logs service` names the missing setting or the other copy |
| Every proposal says "the text could not be read" | The Gemini key is wrong or its free limit is used up. The log says which |
| "Case ... needs checking" | A charge was changed by hand in NocoDB. Compare it with the shares in the message, and correct it. The confirmation then continues by itself within a minute |
| A message arrives twice | Telegram's answer was lost, and it was sent again. This is expected and changes nothing |
| A message is late | It is sent again after 1, 2, 4 and up to 30 minutes |

The service writes its log to Docker, and the flows write to `fairshare_log`. Neither holds texts, names or numbers.

To stop FairShare: `docker compose --project-name fairshare stop`. The data stays. Never add `--volumes` to a `down` command: it deletes the data.

## Known limits of piece 1

- If n8n stops in the middle of a message, that message is lost, even an emergency. Telegram counts it as delivered.
- If this PC, n8n or Telegram is down, nothing works, and nobody is told.
- If n8n cannot run its code steps, Messages, Timer and Health all stop, and Health cannot give its notice either.
- If the table `fairshare_log` is missing, the flows still work, but their failures are written down nowhere.
- An "unclear" case can only be rejected. Choosing the place and fault, joining equal reports and the sign-in come with piece 2.
- Emergencies are sent on, but not saved.
- A resident with several linked accounts gets the messages on the account that was linked first.
- Do not change records in NocoDB by hand, except to repair a charge.

## Checks for developers

```powershell
docker compose -f compose.test.yaml run --rm --build full pytest tests/u1 --cov=fairshare
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare tests/u1
node flows/build.mjs --check
node --test "flows/tests/u1/*.test.mjs"
node scripts/check-leaks.mjs --history
docker compose -f compose.test.yaml down
```

GitHub runs the same checks for each pull request. The leak check also searches for the real values in `.env` and `private\` when it runs on this PC. It names the place, never the value.

These can only be checked live: n8n reaching the service, both bots with real messages and buttons, the notices, empty Executions lists, real answers of the model, and the speed (replies within 5 seconds, proposals within 30 seconds, 9 of 10 tries).
