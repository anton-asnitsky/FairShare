# Project-Level Rules

> Project-specific specialisation and corrections. Loaded after `org.md` and
> `team.md` as strict-additive guidance.
> Populated by practices-discovery and the self-learning loop.
>
> Use sparingly: most teams don't need a project layer. Reach for it
> only when this specific project needs stable, durable guidance beyond the
> team practice (for example, package-specific release checks or an additional
> regression suite for a legacy component).

## Way of Working

<!-- Project-specific specialisation. Example: -->
<!-- This monorepo requires package-scoped branch names and a package owner -->
<!-- review in addition to the team's normal merge policy. -->
<!-- A project that merges into another branch than team.md names says so on its own line, read before team.md's: -->
<!-- - **Integration branch**: develop -->

Project: FairShare, a building committee assistant. The business intent is `docs/vision.md`; the tools and limits are `docs/technical-environment.md`.

FairShare teams advise the AI-DLC stages. When a stage below runs, consult the named agents with the Task tool before writing its main document, give them the stage's inputs, and use what is relevant. Consult only those whose area the work touches. They advise only: the stage's own lead writes the document, and Anton answers questions and approves.

- **Intent capture**: `fairshare-product-tl`, `fairshare-aidlc-steward`
- **Feasibility**: `fairshare-backend-tl`, `fairshare-integration-tl`, `fairshare-ai-data-tl`, `fairshare-dba-tl`, `fairshare-devops-tl`
- **Scope definition**: `fairshare-product-tl`, `fairshare-product-senior-analyst`
- **Rough and refined mockups**: `fairshare-uiux-tl`, `fairshare-frontend-tl`
- **Practices discovery**: `fairshare-devops-tl`, `fairshare-backend-tl`, `fairshare-secops-tl`
- **Requirements and user stories**: `fairshare-product-senior-analyst`, `fairshare-uiux-tl`, `fairshare-secops-tl`
- **Domain and contract design**: `fairshare-backend-tl`, `fairshare-dba-tl`, `fairshare-integration-tl`, `fairshare-ai-data-tl`
- **Units and delivery planning**: `fairshare-product-tl`, the lead of each team with work in the plan
- **Functional design**: the lead of the team that owns the unit
- **NFR requirements and design**: `fairshare-secops-tl`, `fairshare-devops-tl`, `fairshare-ai-data-tl`
- **Infrastructure design**: `fairshare-devops-tl`, `fairshare-secops-tl`
- **Code generation**: the senior specialist of the team that owns the unit, reviewed by its lead
- **Build and test**: `fairshare-secops-senior-appsec`, `fairshare-ai-senior-evaluation`, `fairshare-devops-senior-platform`
- **Before each approval, when records look incomplete**: `fairshare-aidlc-senior-auditor`

## Walking Skeleton

<!-- Project-specific specialisation. Example: -->
<!-- The walking skeleton must exercise the legacy service adapter as well -->
<!-- as the new service boundary. -->

## Testing Posture

<!-- Project-specific specialisation. -->

## Guard Policy

<!-- Project-specific. Mode: strict, relaxed, or off. Strict here holds for every intent, whatever one person asks in chat; relaxed or off here applies to every intent whose policy came from its scope, unless the person sets another; changing this line changes it. A section under the retired Change Control heading, written by an earlier release, is still read. -->

## Deployment

<!-- Project-specific specialisation. -->

## Code Style

<!-- Project-specific specialisation. -->

## Tech Stack

<!-- Technology choices locked for this project. -->

## Decided

<!-- Decisions made in earlier stages that should not be re-asked. -->
<!-- Format: DECIDED: [decision] (Stage [slug], [date]) -->

## Scope Overrides

<!-- Custom scope rules for this project. -->

## Forbidden

<!-- Populated by practices-discovery affirmation gate. -->
<!-- Format: - NEVER [behavior] (affirmed [date]) -->
<!-- Example: - NEVER throw exceptions across service layer boundaries (affirmed 2026-05-17) -->

## Mandated

<!-- Populated by practices-discovery affirmation gate. -->
<!-- Format: - ALWAYS [behavior] (affirmed [date]) -->
<!-- Example: - ALWAYS use Result<T,E> for fallible operations in service layer (affirmed 2026-05-17) -->

## Corrections

<!-- Project-specific corrections from human feedback. -->
<!-- Format: NEVER/ALWAYS [behavior] (learned [date]) -->
