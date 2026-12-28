<!-- INVARIANT: examples are single-line HTML comments so a fresh template parses to total=0 (MEMORY_EMPTY). Do NOT un-comment or split across lines. t100 guards this. -->
> This file is kept up to date automatically while the stage runs.

## Interpretations
<!-- example: 2026-05-29T10:14:32Z — chose REST over GraphQL; the consuming team only needs CRUD, revisit if subscriptions land -->
- 2026-12-28T10:21:00Z — Anton approved all fixes including the fifth flow, and confirmed the emergency numbers 102, 101 and 100; the notes below that say not confirmed are settled
- 2026-12-28T10:40:00Z — a linked account that presses Start gets no reply and no case opens; the design does not mention it

## Deviations
<!-- example: 2026-05-29T10:14:32Z — skipped the optional caching layer the stage prose suggested; the dataset is small enough that it adds risk -->
- 2026-12-28T10:40:00Z — fixed the review's four findings and the two leads' findings after the review; Claude decided this while Anton was away, and Anton has not confirmed it. The plan and the code summary still describe the reviewed version. A copy of the code before the fixes is in the ignored folder backups
- 2026-12-28T10:40:00Z — added a fifth flow, FairShare: Problem, which is not in the approved plan; it is kept separate so that it can be removed; Anton has not confirmed it
- 2026-12-28T10:40:00Z — a button press with nothing saved now ends as not saved, as workflow 9 says; the last sentence of R-13 in the plan (the timer does the same) no longer holds for such a press; Anton has not confirmed it

## Tradeoffs
<!-- example: 2026-05-29T10:14:32Z — picked TDD over BDD this run; the team is unit-first and the domain is well-understood -->

## Open questions
<!-- example: 2026-05-29T10:14:32Z — confirm the retention window with compliance before the next stage hardens the schema -->
- 2026-12-28T10:40:00Z — the emergency numbers 102, 101 and 100 were chosen by Claude; Anton has to check them
- 2026-12-28T10:40:00Z — Gemini 3.8 Flash gave no answer in four live tries; 3.5 Flash-Lite read two invented reports correctly in under a second each
