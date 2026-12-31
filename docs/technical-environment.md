# FairShare: technical environment

Source: [project proposal](https://claude.ai/artifact/886RgjtK6P4mGAMHCxha5k), read on 27 December 2026. These are the proposal's choices, not yet tested. The goals are in [vision.md](vision.md).

## Chosen tools

| Part | Tool | Notes |
| --- | --- | --- |
| Workflows | n8n in Docker | Sign-in, reports, approvals, reminders. Fault reports follow a fixed flow |
| Data | NocoDB in Docker, six linked tables | Apartments, residents, reports, cases, charges, rules. Fallback: Airtable |
| Logic | Python service | Rule lookup, RAG, quote check, cost split |
| Local models | Ollama, installed on Windows | EmbeddingGemma for embeddings; Gemma 4 (`gemma4:e4b`) for the experiment |
| Everyday LLM of the full version | OpenAI `gpt-6-luna` | Structured output, prepaid. Chosen by Anton on 30 December 2026. It also suggests a payer when no rule fits |
| Way back | Gemini 3.5 Flash-Lite | One setting. The demo of 30 December 2026 uses it |
| LLM in the experiment | OpenAI `gpt-6-luna` | The same as every day. Anton chose the OpenAI API on 29 December 2026; Gemini 3.8 Flash had never answered in the tests |
| Chat | Telegram bot | Reports, questions, approval buttons |
| Email | Gmail, sent by the Python service | Sign-in codes. The proposal planned Gmail through n8n; Anton changed it on 28 December 2026 to allow sending only |
| Committee page | Lovable | Later milestone |
| Setup | PowerShell script and Docker Compose | Later milestone; safe to run twice |

Everything except Telegram, Gmail, Gemini, the OpenAI API and Lovable runs on one Windows computer. Ollama should use the AMD RX 6700 XT (12 GB), not the built-in Intel graphics. This project does not use AWS, so AI-DLC's AWS MCP servers are off.

## Rules for the design

- Python calculates all money. An LLM never does.
- The model picks place and fault from fixed lists, so cases can be compared exactly.
- An LLM suggestion must quote a clause. Python checks the quote is in the document; if not, the answer is "unclear".
- Only active rules are used. Each case records the rule and version it used.
- Only the latest document version is in the RAG index; older files are archived.
- If the larger model fails, the case goes to the committee head without a suggestion.
- The question agent can only read and calculate.

### Duplicate reports

| New report compared with open cases | What happens |
| --- | --- |
| Same place and fault | Joins the case; the resident is told |
| Same place, different fault | The committee head chooses |
| Different place | New case |
| Matches a case closed in the last 14 days | The committee head chooses: reopen or new |

For faults inside an apartment, the place includes the apartment number.

## Security

- Sign-in codes have 6 digits, work once, expire after 10 minutes and allow 3 attempts.
- The bot replies the same way whether or not an email is known.
- Approval buttons work only for the committee head's Telegram ID, set by hand.
- Committee page: public sign-up is off; the server checks the login and calls n8n with a secret key; n8n checks the admin role before returning data.
- Keys stay in local, git-ignored `.env` files and never appear in the page, in Git or in the submission.
- Text from residents and documents is data. It never changes the rules.
- Google may use free-tier Gemini data, and OpenAI may keep texts for up to 30 days to detect abuse, so only invented data is sent.

## Not decided

- Python version, web framework, vector store and test tools.
- Folder layout for the service, flows and page.
- How n8n flows are exported and versioned.
- Continuous integration.
