# Intent Capture & Framing — Clarifying Questions

## Sources

- [desc] Initial description: "Build the first release of FairShare described in docs/vision.md, due 13 January 2027: one fault from a Telegram report to an approved decision and a correct cost split. Later milestones are out of scope."
- [scope] Workflow-selected scope: `mvp`.
- [memory:M1] `aidlc/spaces/default/memory/project.md#Way of Working`: "Project: FairShare, a building committee assistant. The business intent is `docs/vision.md`; the tools and limits are `docs/technical-environment.md`."

---

## Q1. [Product owner] What problem the first release solves

`docs/vision.md` frames the problem as answers buried in documents nobody rereads. Which framing should the intent statement carry?

A. Every fault raises the same questions — shared property or the resident's own, warranty, service contract, how the cost divides — and the answers sit in bylaws, contracts and minutes nobody rereads, so decisions are slow, arguments follow and the wrong apartments get charged.
B. Mainly the arithmetic: dividing a bill correctly across apartments with the bylaws' exceptions, rather than finding the rule.
C. Mainly the record: having one written, justified decision per fault that holds up when a resident disputes it later.
D. Not yet defined.
X. Other (please specify)

[Answer]: A. Every fault raises the same questions — shared property or the resident's own, warranty, service contract, how the cost divides — and the answers sit in bylaws, contracts and minutes nobody rereads, so decisions are slow, arguments follow and the wrong apartments get charged.

---

## Q2. [Product owner] Who benefits in this first release, and what each needs

`docs/vision.md` lists three users — committee head, resident, admin — but places the committee page (the admin's view of open cases and costs) in the 20 January milestone, outside this release.

A. All three: committee head (decides, approves, enters prices), resident (reports faults, wants a quick clear answer), admin (sees open cases and costs).
B. Committee head and resident only in this release; the admin role arrives with the committee page on 20 January.
C. Committee head only; residents are a source of reports, not a served user, until notices exist.
D. Not yet defined.
X. Other (please specify)

[Answer]: B. Committee head and resident only in this release; the admin role arrives with the committee page on 20 January. In addition: the committee head and resident are roles played in the course demo with invented data; no real residents use it.

---

## Q3. [Product owner] What success looks like, measurably, on 13 January 2027

`docs/vision.md` gives 15 success criteria for this release, a definition of done, and separately a 16-of-20 accuracy target tied to the 20 January LLM experiment.

A. The 15 success criteria pass, one case runs from report to approved split in a live demo, and the product owner signs off.
B. A, plus the 16-of-20 accuracy target on the invented fault reports.
C. Only the live demo of one complete case; the detailed criteria are guidance, not a gate.
D. Not yet defined.
X. Other (please specify)

[Answer]: A. The 15 success criteria pass, one case runs from report to approved split in a live demo, and the product owner signs off.

---

## Q4. [Product owner] Why now — what triggers this initiative

A. A course project with fixed presentation dates (25 and 27 January 2027), for a volunteer committee head who has little time.
B. Mainly a real committee's unmet need; the course is the occasion that funds the time.
C. Mainly a technical learning exercise; the building committee is the vehicle for it.
D. Not applicable.
X. Other (please specify)

[Answer]: A. A course project with fixed presentation dates (25 and 27 January 2027), for a volunteer committee head who has little time. In addition: it is a graded course project, the score depends on 13 January, and nothing is really deployed.

---

## Q5. [Product owner] Who decides and who approves in this release

`docs/vision.md` leaves this open: Telegram approvals work for one fixed account, while the committee page would allow any admin.

A. One committee head decides and approves everything in this release; several admins become possible only with the committee page on 20 January.
B. Several approved admins may decide and approve from the start.
C. The committee head approves the decision; a second person approves the price.
D. Not yet decided.
X. Other (please specify)

[Answer]: A. One committee head decides and approves everything in this release; several admins become possible only with the committee page on 20 January.

---

## Q6. [Product owner] Who else has a stake, and what each cares about

Beyond the users in Q2, who should the stakeholder map name?

A. Anton as product owner (approves each stage and answers the workflow's questions), and the course examiners (the 15-minute presentation on 25 and 27 January).
B. A, plus a legal reviewer for the assumption that cost is shared by floor area unless the bylaws say otherwise (section 58 of the Land Law, as cited in the proposal) — an assumption no lawyer has checked.
C. A, plus the owner of the external accounts the system depends on (Telegram, Gmail, Gemini, Lovable), whose readiness is not confirmed.
D. No stakeholders beyond the users already named.
X. Other (please specify)

[Answer]: A. Anton as product owner (approves each stage and answers the workflow's questions), and the course examiners (the 15-minute presentation on 25 and 27 January).

---

## Q7. [Product owner] How progress is reported

A. No formal reporting: Anton answers the workflow's approval questions in this conversation, and the milestone dates are the checkpoints.
B. A, plus a short written status at each milestone date for the course.
C. A daily check-in while the dates are this tight.
D. None.
X. Other (please specify)

[Answer]: A. No formal reporting: Anton answers the workflow's approval questions in this conversation, and the milestone dates are the checkpoints.

---

## Q8. [Product owner] What this first version deliberately leaves out

`docs/vision.md` names an out-of-scope list. Which boundary should the intent statement record as confirmed?

A. Exactly that list: question agent, drafted notices, automatic rule drafting, daily reminder, committee page and the LLM experiment (20 January); setup script, slides and final documentation (24 January); collecting payments, comparing contractors' quotes, Hebrew documents and real residents' data (not planned).
B. A, and also leave out the who-pays suggestion for faults no rule covers — the typed rules alone decide in this release.
C. A, and also leave out emergency handling.
D. Nothing beyond what the workflow already excludes.
X. Other (please specify)

[Answer]: A. Exactly that list: question agent, drafted notices, automatic rule drafting, daily reminder, committee page and the LLM experiment (20 January); setup script, slides and final documentation (24 January); collecting payments, comparing contractors' quotes, Hebrew documents and real residents' data (not planned).

---

## Q9. [Product owner] Whether 13 January 2027 stands as the first-release date

`docs/vision.md` raises this itself: the first milestone fell two days after the proposal, and this work starts on 27 December 2026.

A. 13 January 2027 stands; it is the fixed commitment, and scope is cut if needed in the order `docs/vision.md` names (automatic rule drafting first, then the daily reminder, then the committee page).
B. The content stands and the date may slip; only the 24 January readiness date and the presentations are fixed.
C. Move the first release date now, to a date I will name.
D. Not yet decided.
X. Other (please specify)

[Answer]: A. 13 January 2027 stands; it is the fixed commitment, and scope is cut if needed in the order `docs/vision.md` names (automatic rule drafting first, then the daily reminder, then the committee page). In addition: 13 January 2027 is a hard deadline tied to the course score, so scope is what gives.

---

## Consolidated Summary Confirmation

- **Problem (Q1):** every fault raises the same questions, and the answers sit in bylaws, contracts and minutes nobody rereads, so decisions are slow, arguments follow and the wrong apartments get charged.
- **Who benefits (Q2):** the committee head and the resident, as roles played in the course demo with invented data. No real residents use it. The admin role arrives with the committee page on 20 January.
- **Success (Q3):** the 15 success criteria pass, one case runs from report to approved split in a live demo, and the product owner signs off.
- **Why now (Q4):** a graded course project with presentations on 25 and 27 January 2027. The score depends on 13 January, and nothing is really deployed.
- **Who decides (Q5):** one committee head decides and approves everything in this release.
- **Other stakeholders (Q6):** Anton as product owner, and the course examiners.
- **Progress reports (Q7):** none beyond the approval questions and the milestone dates.
- **Left out (Q8):** exactly the out-of-scope list in the vision document. The who-pays suggestion and emergency handling stay in.
- **Date (Q9):** 13 January 2027 is a hard deadline, so scope is what gives.

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
