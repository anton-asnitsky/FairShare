# Functional Design: Clarifying Questions for U4

The lead for the Python service advised on these questions. Anton answered all three on cards on 31 December 2026. Everything else in the design follows `requirements.md`, `components.md`, `unit-of-work.md` and part 1.

---

## Q1. You drafted a notice, and before you press Send the case is decided or its payer is corrected. What should Send do?

A. An AI draft is refused with "The case has changed, draft again". A text you wrote yourself can still be sent. It costs one more press, but no outdated payer goes out.
B. The bot warns you and asks for a second Send. It is quicker, but an outdated payer can still go out to everyone.
C. It sends the text as shown. It is the simplest, but everyone may read a wrong payer.
X. Other (please specify)

[Answer]: A. An AI draft is refused with "The case has changed, draft again". A text you wrote yourself can still be sent. It costs one more press, but no outdated payer goes out.

---

## Q2. Where do you find the button "Draft a notice"?

A. On the messages about a case (proposal, waiting for the price, decided), and in the daily reminder for the cases that have waited longest. You also reach older cases without scrolling back.
B. Only on the messages about a case. There are fewer buttons, but for an older case you must scroll back to its last message.
C. You type a command with the case number, such as "notice 5". It works for every open case, but you must remember it.
X. Other (please specify)

[Answer]: A. On the messages about a case (proposal, waiting for the price, decided), and in the daily reminder for the cases that have waited longest. You also reach older cases without scrolling back.

---

## Q3. You press "Draft a notice" for a case that already has a notice you have not sent. What should happen?

A. The bot shows the unsent notice again. To start a new one, you press Discard first. A text you typed is never lost.
B. A new draft replaces the unsent one. It saves a press, but a text you typed is lost.
C. Both are kept. Nothing is lost, but it is easier to send the wrong one.
X. Other (please specify)

[Answer]: A. The bot shows the unsent notice again. To start a new one, you press Discard first. A text you typed is never lost.

---

## Consolidated Summary Confirmation

- **The case changed before Send (Q1):** an AI draft is refused with "The case has changed, draft again". A text you wrote yourself can still be sent.
- **The button "Draft a notice" (Q2):** on the messages about a case, and in the daily reminder.
- **An unsent notice exists (Q3):** the bot shows it again. Discard makes room for a new one.

Assumptions included in this summary:

- "Changed" means that the case was decided or its place, fault or payer was corrected. A new price alone does not stop Send, because a draft holds no amounts.
- When a case is closed, rejected or joined to another case, its unsent notice can no longer be sent, also a text you wrote yourself.
- Until the shares are confirmed, a draft names no payer and no clause. This is the same as in a resident's own reports.
- The AI writes no numbers. The program adds the clause itself. The preview tells you that the AI wrote the text and asks you to check it.
- If the program refuses a draft, for example because of a name or an amount, you can still write your own text.
- After "Write my own" the bot waits 30 minutes for your text.
- An own notice with an emergency word brings the safety message first, then the usual alert with "Open a case", and the preview up to about a minute later. No flow in n8n changes.
- A notice goes to every resident who is signed in when you press Send, also to you if you are signed in as a resident. If nobody is signed in, Send is refused.
- After a notice was sent, you can draft another one for the same case.
- You get one summary of the delivery: when all copies are finished, or after 30 minutes with the number still being tried.
- The message that a case is decided tells you that Close informs everyone who reported it. The closing message goes out right after you press Close.
- If a closing message cannot reach a resident, you get a warning. For notices, the summary only counts them.
- The daily reminder has buttons for up to 10 cases, those that have waited the longest. If the bot is updated after 09:00, that day's reminder comes right away.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
