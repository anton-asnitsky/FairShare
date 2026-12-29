# Running FairShare

How to set up, start, demonstrate and repair FairShare: from the sign-in and a fault report to ten confirmed charges. All data is invented.

Piece 1 was tried live on 28 December 2026 with n8n 3.7.6, Telegram and Gemini: a report with its place, approval, price, shares, charges, an old button, closing, a covered lift fault and an emergency. The question "Where is it?" failed at first, because the model guessed the place. It was corrected and works since the same day.

Piece 2 (sign-in, Correct, similar reports, changed shares, AI suggestion, saved emergencies) is tested only with stand-ins so far. Not yet proven: the Google sign-in, the emails, 12 buttons in the real n8n, and "Open a case" with the real Telegram.

On another PC, first test [whether n8n reaches the service](#6-check-that-n8n-reaches-the-service).

## What runs where

| Part | Where | Address on this PC |
|---|---|---|
| FairShare service | Docker, project `fairshare-2` | `127.0.0.1:8040` |
| NocoDB, the tables | Docker, project `fairshare-2` | <http://127.0.0.1:18090> |
| Private store: linked accounts, sign-in codes in a form that cannot be read back, waiting messages, Google sign-in | Docker volume `fairshare-2_private_data` | none |
| Four flows, and an optional fifth | The n8n that already runs | none |

There can be a second copy for the test bot, with its own data. Add `-Copy test` to any script. It uses `.env.test`, `private\links.test.json`, `private\addresses.test.json` and the ports 8041 and 18091.

Piece 1 ran in the project `fairshare`. Piece 2 has its own project, so the data of piece 1 stays untouched. [Changing from piece 1 to piece 2](#changing-from-piece-1-to-piece-2) shows the order.

## Set up once

You need Docker Desktop, PowerShell, the running n8n, a Telegram bot and a Gemini key. For the sign-in by email you also need a Google account that sends the codes.

### 1. Settings

```powershell
scripts\setup.ps1
```

It adds missing passwords to `.env`, and changes and shows nothing else. You can run it again at any time. Then fill in by hand:

| Name in `.env` | Value |
|---|---|
| `GEMINI_API_KEY` | The key from Google AI Studio |
| `COMMITTEE_HEAD_TELEGRAM_ID` | Telegram account number of the committee head. While it is empty, nobody can act on a case |
| `FAIRSHARE_FIRST_CASE_NUMBER` | `1` for a new bot. If the bot has already served an earlier copy, a number above every case number in its chat, for example `101`: old buttons then cannot reach new cases. FairShare does not start without it |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` | From step 5. Without them FairShare works, but nobody can sign in by email |

Never change or lose `FAIRSHARE_FINGERPRINT_KEY`. With another key no address is recognised until `scripts\load.ps1` runs again.

Leave `COMMITTEE_HEAD_TELEGRAM_ID` empty for now. Step 2 shows how to find the number.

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

The residents are `res-01` to `res-10`, one for each apartment. Residents sign in by email, so FairShare must know their addresses. Write `private\addresses.json`. The folder `private` never goes into Git.

```json
[
  { "residentId": "res-04", "address": "PUT_THE_ADDRESS_HERE" }
]
```

- Use only addresses of people who agreed to take part. Nobody else gets an email.
- Each address belongs to one resident. Not every resident needs one.
- FairShare saves only a fingerprint of each address, never the address.
- To correct an address, change the file and run `scripts\load.ps1` again.

Accounts can also be linked without an email, for example if Gmail does not work. Write them in `private\links.json`. For nobody, write `[]`: the file must exist.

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
3. Put its ID and secret in `.env`, then run `scripts\start.ps1`.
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

1. In n8n, make a credential of type **Header Auth** named `FairShare service`. Name: `X-FairShare-Secret`. Value: `FAIRSHARE_SECRET` from `.env`.
2. In a new flow, add an HTTP Request node: GET `http://host.docker.internal:8040/health`, with that credential. Execute it.
3. Expected: `service`, `tables` and `privateStore` are all `ok`. Then delete this flow.

If there is no connection, stop here. n8n shares the network of another container, so changing that needs a decision first.

### 7. Import the flows

1. In n8n, make a data table named `fairshare_log` with the columns `loggedAt` (date), `step` (text) and `reason` (text).
2. For each of these files from `flows\ready\demo\`, make a new empty flow, import the file into it from the menu (**Import JSON** in n8n 3, **Import**, **From file** in n8n 2), and save: `deliver.json`, `messages.json`, `timer.json`, `health.json`.
3. In every flow, open **every** Telegram node, also the Telegram Trigger, and check that the bot is `FairShare bot`. n8n fills in the newest bot by itself, and that can be the wrong one.
4. In every flow, open every HTTP Request node and choose `FairShare service`.
5. In **Messages**, **Timer** and **Health**, open the node **Settings** and put the committee head's number in `committeeHeadChat`.
6. In **Messages** and **Timer**, open the node **Deliver** and choose the flow `FairShare: Deliver`.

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

### The second copy, for the test bot

Do steps 2 to 9 again, with these differences:

- Bot: its own Telegram credential, for example `FairShare test bot`.
- Service: its own Header Auth credential, for example `FairShare service test`, with `FAIRSHARE_SECRET` from `.env.test`. The address in step 6 has port 8041.
- Flows: the files from `flows\ready\test\`. Their names begin with `FairShare test`. In **Deliver**, choose `FairShare test: Deliver`.

## Optional: a notice when a flow stops

The flow **Problem** tells the committee head when Messages stopped in the middle of a message. That message may be lost, even an emergency. The notice has a fixed text and says nothing about the message.

1. Import `problem.json` like the other flows. Check the bot, fill in `committeeHeadChat`, and do step 8 for it.
2. Publish it.
3. In **Messages**, open **Settings** in the menu, choose `FairShare: Problem` at **Error Workflow**, save, and publish Messages again.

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

An emergency from an account that is not signed in is also sent on and saved.

## Changing from piece 1 to piece 2

Piece 2 starts with empty tables. The data of piece 1 stays in its own Docker project and in a backup. Going back takes a few minutes.

1. Back up piece 1 with its own code, the Git tag `piece-1`. Piece 2 cannot back up or restore its data. Commit your own changes first; the second `git switch` returns to the branch you came from.

   ```powershell
   git switch --detach piece-1
   ```

   ```powershell
   scripts\backup.ps1
   ```

   ```powershell
   git switch -
   ```

2. Run `scripts\setup.ps1`. It adds what is missing in `.env`.
3. Set `FAIRSHARE_FIRST_CASE_NUMBER` in `.env` above every case number of piece 1.
4. In n8n, unpublish Messages, Timer and Health, so that nobody writes to a service that is changing. Add `(piece 1)` to the names of all old flows. The new ones have the same names, and choosing the old Deliver by mistake would hold back messages.
5. Stop piece 1. Its data stays:

   ```powershell
   docker compose --project-name fairshare stop
   ```

6. Do [steps 3 to 5](#3-residents) of the setup. Both copies use the same ports, so piece 2 starts only after piece 1 has stopped.
7. Import the new flows ([steps 7 to 9](#7-import-the-flows)), **Deliver first**. The old Deliver cannot send more than three buttons and would hold back all later messages.

Keep the old flows in n8n, unpublished, until piece 2 has proved itself.

**Going back:** unpublish the new flows, then stop piece 2 and start piece 1 again. This starts the old containers as they were, with their data, and builds nothing. Then publish the old flows, Deliver first.

```powershell
docker compose --project-name fairshare-2 stop
```

```powershell
docker compose --project-name fairshare start
```

Never delete the containers of `fairshare` before then. If they are gone, go to the tag `piece-1` and run `scripts\start.ps1`; the data is in the Docker volumes.

## Backup and restore

```powershell
scripts\backup.ps1
scripts\restore.ps1 -File backups\NAME.json -Copy test
```

- A backup holds both stores in one file. It contains account numbers, so `backups\` never goes into Git.
- The service stops for a moment, so nothing changes during the backup.
- A backup of piece 1 fits only piece 1, and one of piece 2 only piece 2.
- A restore needs the same `FAIRSHARE_FINGERPRINT_KEY` as before; otherwise run `scripts\load.ps1` afterwards. The Google sign-in is not in the backup.
- A restore needs an empty copy: set it up and start it, but do not load it. It then compares the number of records and the total of the charges. Data that exists is never overwritten.

## When something is wrong

| You see | Do |
|---|---|
| The notice "FairShare is not working" | `docker ps`, then `scripts\start.ps1`. You get one more notice when it works again |
| The notice "its messages cannot be sent" | In n8n, check that Deliver is published, that Timer and Messages have it chosen, and that its HTTP Request nodes have the right credential. The messages are kept and go out afterwards |
| Nobody gets an answer, and there is no notice | In n8n, check that Messages is published and that no other flow uses the same bot |
| Messages marked "not saved" | The service or its tables did not answer. Start FairShare, and ask the resident to send the text again |
| The service does not start | `docker compose --project-name fairshare-2 logs service` names the missing setting or the other copy |
| No email with a code arrives | Look in the spam folder first. The bot always gives the same answer, so it does not show whether an address is known. The log names the reason; for an ended sign-in run `scripts\google-signin.ps1` |
| "Too many tries" | Wait an hour. Each code works for 10 minutes and allows few tries |
| Google shows `redirect_uri_mismatch` | The client in `.env` is not of the type Desktop app |
| Every proposal says "the text could not be read" | The Gemini key is wrong or its free limit is used up. The log says which |
| "Case ... needs checking" | A charge was changed by hand in NocoDB. Compare it with the shares in the message, and correct it. The confirmation then continues by itself within a minute |
| A message arrives twice | Telegram's answer was lost, and it was sent again. This is expected and changes nothing |
| A message is late | It is sent again after 1, 2, 4 and up to 30 minutes |

The service writes its log to Docker, and the flows write to `fairshare_log`. Neither holds texts, names or numbers.

To stop FairShare: `docker compose --project-name fairshare-2 stop`. The data stays. Never add `--volumes` to a `down` command: it deletes the data.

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
- Who pays without a rule is suggested by the everyday model. The setting `FAIRSHARE_GEMINI_LARGER_MODEL` can name a larger one; on 28 December 2026 Gemini 3.8 Flash was overloaded and allowed 20 free calls a day.
- Do not change records in NocoDB by hand, except to repair a charge.

## Checks for developers

```powershell
docker compose -f compose.test.yaml run --rm --build full pytest tests --cov=fairshare
docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare tests
node flows/build.mjs --check
node --test "flows/tests/**/*.test.mjs"
node scripts/check-leaks.mjs --history
docker compose -f compose.test.yaml down
```

GitHub runs the same checks for each pull request. The leak check also searches for the real values in `.env` and `private\` when it runs on this PC. It names the place, never the value.

These can only be checked live: the Google sign-in and a real email, n8n reaching the service, both bots with real messages and buttons, the notices, empty Executions lists, real answers of the model, and the speed (replies within 5 seconds, proposals within 30 seconds, 9 of 10 tries).
