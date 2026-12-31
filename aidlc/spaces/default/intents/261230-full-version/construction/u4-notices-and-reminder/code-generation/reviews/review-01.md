## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-31T13:21:07Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Minor | docs/running-fairshare.md > Installing part 2 in the test copy > Going back | The restored part 1 copy knows only the cases in the backup, and numbers new cases from the highest one there (`next_case_number`, fairshare/case_manager/files.py). A case opened under part 2 after the backup, for example case 7, leaves buttons in the Telegram chat. A new case opened in part 1 gets number 7 again, so an old "Approve", "Reject" or "Close" of the earlier case 7 can act on the new one. `compose.yaml` already warns about this for FAIRSHARE_FIRST_CASE_NUMBER. The same can happen when going forward to part 2 again. The guide says nothing about it. | Add one step to "Going back": set FAIRSHARE_FIRST_CASE_NUMBER in `.env.test` above the last case number that part 2 used, or say clearly not to press any button of an earlier message. | New |
| R-02 | Minor | fairshare/notice_checks.py > REFUSED_WORDS and draft_problem | The word list is exactly the one in the design, but it lets through drafts about money. Run in the test container, these were all accepted: "We are paying for the repair and residents will be billed.", "The fee is five hundred, from the building fund and the insurance.", "The tenant upstairs is responsible for the expense.", "residents must reimburse the money". The requirements say an AI draft with an amount is not offered and that before the decision it names no payer. Only the model's instructions and your reading of the preview stop these. | Decide at approval: accept this, or add words such as paying, bill, billed, fee, fees, money, expense, insurance, tenant, reimburse, hundred and thousand. Read for this when the ten real drafts are tried. | New |
| R-03 | Minor | fairshare/notice_checks.py > COUNTED_APARTMENT, with fairshare/ai_assistant.py > NOTICE_PLACES (INSIDE_APARTMENT) | Some harmless drafts are refused. "There is a leak in one apartment. The committee is dealing with it." is refused as "it names an apartment". The model is told the place is "one of the apartments", so "one apartment" is a likely wording for this kind of case. "The committee will share an update soon." is refused as a word about who pays. You then get "there is no draft" and must type the notice. | When the ten real drafts are tried, include a case inside an apartment. If drafts are refused, tell the model not to write "one apartment" and not to use the word "share". | New |
| R-04 | Minor | fairshare/notices.py > own_text, with fairshare/conversation_router.py > save_emergency | The wait for a notice text goes on after Send, as designed. It does so when "Write my own" was pressed and then Send on the older preview. If within 30 minutes you send a real emergency text, the alert goes out and the emergency is saved, but you also read "This notice was already sent. Your text was not used." That can sound as if the emergency was lost. A plain fault report in that time gets the same answer and is not recorded, and you must send it again. This follows from BR17.9 and BR17.16. | Keep it as designed, or change the answer so it says the text was not used as a notice, and that a fault must be sent again. | New |
| R-05 | Minor | aidlc/spaces/default/intents/261230-full-version/construction/u4-notices-and-reminder/functional-design/functional-spec.md > own text, step 4 (and rules.md BR17.16) | The design still says the emergency and the new notice version are saved in one step, "both or neither". The code saves them one after the other. The code summary and the guide say so. I find the difference acceptable: nothing is sent in either case, the emergency (the important part) is saved first, and a retry from n8n adds the notice. If both tries fail after the first save, the flow's "not saved yet" message is wrong about the emergency. | Accept the difference at approval, and correct the sentence in BR17.16 and in step 4 of the design so that they match the code. | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `docker compose -f compose.test.yaml run --rm --build fast pytest tests/u4 -m "not nocodb"` (I added `-p no:cacheprovider`) | 326 passed, 3 deselected, 1 warning, 81.60s | All pass. The warning is a library deprecation notice. |
| `docker compose -f compose.test.yaml run --rm --build full pytest tests/u4 -m nocodb` | 3 passed, 326 deselected, 1 warning, 31.45s | All pass with a real NocoDB. |
| `node --test "flows/tests/u4/*.test.mjs"` | 12 pass, 0 fail | All pass. |
| `docker compose -f compose.test.yaml run --rm --build fast ruff check fairshare tests/u4` | All checks passed | No style findings. |
| `docker compose config` of the guide's `part-1.yaml` over `compose.yaml`, with a made-up settings file (nothing started) | `service` and `tool` use `fairshare-full:part-1`, have no build, and `pull_policy: never` | The override in the guide works as written. |
| Full suite | Not run by me. The lead reports 1883 passed and 97.10% coverage at 13:20 UTC | The 329 U4 tests I ran match the number in the code summary. |

### Summary

I found no path that sends a notice without your Send, sends it twice, or sends other words than the preview showed. Closing changes no charge, older closed cases stay silent, the reminder handles Israel time and clock changes, and the changes to earlier tests follow from the new behaviour. The open points are small: one missing warning in the way back, the limits of the draft word check (not yet tried with the real model), and one design sentence that no longer matches the code.
