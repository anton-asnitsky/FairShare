# FairShare agent teams

Ten leads and 13 senior specialists, defined as Claude Code agents in `.claude/agents/`. Development has two departments, Backend and Frontend, each with its own lead.

| Team | Lead | Senior specialists |
| --- | --- | --- |
| Development / Backend | [Backend Team Lead](../.claude/agents/fairshare-backend-tl.md) | [Senior Python Engineer](../.claude/agents/fairshare-backend-senior-python.md) |
| Development / Frontend | [Frontend Team Lead](../.claude/agents/fairshare-frontend-tl.md) | [Senior Frontend Engineer](../.claude/agents/fairshare-frontend-senior-web.md) |
| Product | [Product Team Lead](../.claude/agents/fairshare-product-tl.md) | [Senior Product Analyst](../.claude/agents/fairshare-product-senior-analyst.md) |
| UI/UX | [UI/UX Team Lead](../.claude/agents/fairshare-uiux-tl.md) | [Senior Conversation Designer](../.claude/agents/fairshare-uiux-senior-conversation.md), [Senior Interface Designer](../.claude/agents/fairshare-uiux-senior-interface.md) |
| DevOps | [DevOps Team Lead](../.claude/agents/fairshare-devops-tl.md) | [Senior Platform Engineer](../.claude/agents/fairshare-devops-senior-platform.md) |
| SecOps | [SecOps Team Lead](../.claude/agents/fairshare-secops-tl.md) | [Senior Application Security Engineer](../.claude/agents/fairshare-secops-senior-appsec.md) |
| AI-DLC governance | [AI-DLC Steward](../.claude/agents/fairshare-aidlc-steward.md) | [Senior AI-DLC Auditor](../.claude/agents/fairshare-aidlc-senior-auditor.md) |
| DBA | [DBA Team Lead](../.claude/agents/fairshare-dba-tl.md) | [Senior Database Engineer](../.claude/agents/fairshare-dba-senior-modeler.md) |
| AI and Data Engineering | [AI and Data Engineering Team Lead](../.claude/agents/fairshare-ai-data-tl.md) | [Senior RAG Engineer](../.claude/agents/fairshare-ai-senior-rag.md), [Senior AI Evaluation Engineer](../.claude/agents/fairshare-ai-senior-evaluation.md) |
| Integration | [Integration Team Lead](../.claude/agents/fairshare-integration-tl.md) | [Senior n8n Workflow Engineer](../.claude/agents/fairshare-integration-senior-n8n.md), [Senior Messaging and API Engineer](../.claude/agents/fairshare-integration-senior-messaging.md) |

## How they fit with AI-DLC

AI-DLC has 14 agents of its own, which lead its stages and stay unchanged so that updates work. The FairShare teams advise those stages and do the specialist work. The routing rule is in [project.md](../aidlc/spaces/default/memory/project.md), which AI-DLC loads at every stage.

General testing stays with AI-DLC's own quality agent, because no separate QA team was requested.

| Stage | Who advises |
| --- | --- |
| Intent capture | `fairshare-product-tl`, `fairshare-aidlc-steward` |
| Feasibility | `fairshare-backend-tl`, `fairshare-integration-tl`, `fairshare-ai-data-tl`, `fairshare-dba-tl`, `fairshare-devops-tl` |
| Scope definition | `fairshare-product-tl`, `fairshare-product-senior-analyst` |
| Rough and refined mockups | `fairshare-uiux-tl`, `fairshare-frontend-tl` |
| Practices discovery | `fairshare-devops-tl`, `fairshare-backend-tl`, `fairshare-secops-tl` |
| Requirements and user stories | `fairshare-product-senior-analyst`, `fairshare-uiux-tl`, `fairshare-secops-tl` |
| Domain and contract design | `fairshare-backend-tl`, `fairshare-dba-tl`, `fairshare-integration-tl`, `fairshare-ai-data-tl` |
| Units and delivery planning | `fairshare-product-tl`, the lead of each team with work in the plan |
| Functional design | the lead of the team that owns the unit |
| NFR requirements and design | `fairshare-secops-tl`, `fairshare-devops-tl`, `fairshare-ai-data-tl` |
| Infrastructure design | `fairshare-devops-tl`, `fairshare-secops-tl` |
| Code generation | the senior specialist of the team that owns the unit, reviewed by its lead |
| Build and test | `fairshare-secops-senior-appsec`, `fairshare-ai-senior-evaluation`, `fairshare-devops-senior-platform` |
| Before each approval, when records look incomplete | `fairshare-aidlc-senior-auditor` |

An agent cannot start another agent. A lead names the specialist, and the main session hands the work over. Anton answers the questions and approves every stage.

## Calling one directly

In Claude Code, mention the agent by name, for example: "Ask fairshare-dba-tl to review the table design." Start a new Claude Code session after adding or changing an agent.
