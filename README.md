# FairShare

A building committee assistant. A resident reports a fault in Telegram; FairShare finds the rule that applies, says **who has to pay and why**, calculates each apartment's share, and prepares the messages. The committee head approves before anything is sent or charged.

> **Status:** project setup. No application code exists yet. The work is being planned through [AI-DLC](https://github.com/awslabs/aidlc-workflows).

FairShare supports the committee head's decision. It does not give legal advice. The project uses invented data only: no real residents' names, phone numbers or debts.

## How it will work

1. A resident writes to the Telegram bot. Emergencies such as gas get a fixed safety message straight away, without an LLM.
2. n8n sorts the message, and an LLM turns a fault report into place, fault and urgency. Repeat reports join the open case.
3. The rules table is checked first. Only when no rule fits does RAG retrieve clauses for an LLM to suggest an answer, and the quoted clause is verified.
4. The committee head approves, corrects or rejects the proposal and enters the price.
5. Python splits the cost by floor area, applying the exceptions in the bylaws.
6. The committee head approves the drafted notice, and the case stays open until the repair is confirmed.

## Planned parts

| Part | Tool | Runs |
| --- | --- | --- |
| Flows: sign-in, reports, approvals, reminders | n8n | Local, Docker |
| Cases, residents, charges and rules | NocoDB | Local, Docker |
| Rule lookup, RAG, quote check, cost split | Python service | Local |
| Embeddings and the local model | Ollama (EmbeddingGemma, Gemma 4) | Local, Windows |
| Everyday and larger LLM | Gemini | Cloud |
| Reports and approvals | Telegram bot | Cloud |
| Sign-in codes | Gmail | Cloud |
| Committee page | Lovable | Cloud |

## Where things are

| Path | What it is |
| --- | --- |
| [docs/vision.md](docs/vision.md) | The business intent: problem, users, first release, open questions |
| [docs/technical-environment.md](docs/technical-environment.md) | Chosen tools, constraints and security rules |
| [docs/team.md](docs/team.md) | The agent teams and which stage each one advises |
| `.claude/agents/fairshare-*.md` | The team leads and senior specialists |
| `aidlc/` | AI-DLC records: rules, and each piece of work with its decisions |
| `.claude/`, `aidlc.settings.json` | AI-DLC 2.12.0 for Claude Code |

The source proposal is [Building committee assistant: project proposal](https://claude.ai/artifact/886RgjtK6P4mGAMHCxha5k).

## Working on the project

You need Git, [Claude Code](https://claude.com/claude-code) and AI-DLC 2.12.0 or newer. Install AI-DLC from a normal PowerShell window, then open a new terminal:

```powershell
irm https://github.com/awslabs/aidlc-workflows/releases/latest/download/install.ps1 | iex
```

In the project folder:

```powershell
aidlc doctor
```

Then start Claude Code there and type `/aidlc` to carry on with the current piece of work. AI-DLC stops for a person's approval at every stage.

Keys for Telegram, Gemini and Gmail belong in a local `.env` file, which Git ignores.
