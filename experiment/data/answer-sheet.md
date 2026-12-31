# Answer sheet: who pays?

For each report, decide the payer and the clause that says so. Do this before any AI model sees the reports.
Write the answers into `experiment/data/answers.json`:

- `payer`: `shared`, `privateOwner`, `covered` or `unclear`
- `clauseId`: the id of the clause, such as the ones below. Leave it `null` for `unclear`
- `decidedOn`: the day of your decision, such as `"2026-12-31"`

After the first start of the experiment the answers must not change any more.

## The 20 reports

| No. | Report | Place | Fault |
|---|---|---|---|
| 1 | Water drips through the roof | roof | leak |
| 2 | The lift door closes very slowly | lift | routine lift fault |
| 3 | The lift motor burned out and must be replaced | lift | lift repair outside contract |
| 4 | A pipe burst in my bathroom | inside apartment | burst pipe |
| 5 | My kitchen drain is blocked | inside apartment | blocked drain |
| 6 | The main water pipe of the building burst | main pipes | burst pipe |
| 7 | The main drain is blocked | main pipes | blocked drain |
| 8 | The stairwell light is out | stairwell | broken light |
| 9 | The lobby lamp does not work | lobby | broken light |
| 10 | It is dark in the car park, the lamp is broken | parking | broken light |
| 11 | The entrance door does not close | lobby | broken door or gate |
| 12 | There is a crack in the outside wall | outside walls | wall crack |
| 13 | The garden lamp is broken | garden | broken light |
| 14 | A long crack appeared in the stairwell wall | stairwell | wall crack |
| 15 | My front door does not lock | inside apartment | broken door or gate |
| 16 | There are cockroaches in my kitchen | inside apartment | pests |
| 17 | The garden drain is blocked | garden | blocked drain |
| 18 | A garden pipe burst | garden | burst pipe |
| 19 | There are ants in the lobby | lobby | pests |
| 20 | There is loud noise in the stairwell every night | stairwell | noise |

## The clauses of the latest documents

### Bylaws, version 2

| Clause id | Text |
|---|---|
| `bylaws:2:3.1` | The roof is common property. The cost of repairing a leak in the roof is shared by all apartments according to their floor area. |
| `bylaws:2:4.1` | The main water pipes serve the whole building. The cost of repairing a burst main pipe is shared by all apartments according to their floor area. |
| `bylaws:2:4.2` | The cost of clearing a blockage in the main drain pipes is shared by all apartments according to their floor area. |
| `bylaws:2:5.1` | The lift is common property. The committee keeps a service contract for it. |
| `bylaws:2:5.2` | A lift repair that the service contract does not cover is paid by the apartments that use the lift, according to their floor area. The ground-floor apartments do not take part. |
| `bylaws:2:6.1` | Pipes inside an apartment belong to that apartment. If one of them bursts, the owner of the apartment where it burst pays for the repair and for the damage it causes elsewhere. |
| `bylaws:2:6.2` | Drains inside an apartment belong to that apartment. The owner of the apartment where the drain is blocked pays for clearing it. |
| `bylaws:2:7.1` | The cost of repairing the lights in the lobby and the stairwell is shared by all apartments according to their floor area. |
| `bylaws:2:7.2` | The cost of repairing the lights in the parking area is shared by all apartments according to their floor area. |
| `bylaws:2:7.3` | The cost of repairing the entrance door in the lobby is shared by all apartments according to their floor area. |
| `bylaws:2:7.4` | The cost of repairing the parking gate is shared by the apartments that have a parking space. |

### House rules, version 1

| Clause id | Text |
|---|---|
| `house:1:1` | The cost of repairing the lights in the garden is shared by all apartments according to their floor area. |
| `house:1:2` | The cost of repairing cracks in the stairwell walls is shared by all apartments according to their floor area. |
| `house:1:3` | The front door of an apartment belongs to that apartment. Its owner pays for repairing it. |
| `house:1:4` | The owner of an apartment pays for removing pests inside that apartment. |
| `house:1:5` | The gardening contract covers clearing a blocked drain in the garden, at no extra cost to the apartments. |

### Lift service contract, version 1, valid until 2030-12-31

| Clause id | Text |
|---|---|
| `lift-contract:1:4.1` | The contractor repairs routine faults, such as slow doors, a stuck button or a stopped lift, at no extra cost. |
| `lift-contract:1:4.2` | Damage caused by water, fire or misuse, and the replacement of the motor, are not part of this contract. |

### Minutes of the first meeting, version 1

| Clause id | Text |
|---|---|
| `minutes-1:1:1` | The committee presented the yearly budget, and the residents approved it. |
| `minutes-1:1:2` | It was decided that the cost of repairing cracks in the outside walls is shared by all apartments according to their floor area. |

### Minutes of the second meeting, version 1

| Clause id | Text |
|---|---|
| `minutes-2:1:1` | The residents thanked the committee for the new lights in the stairwell. |
| `minutes-2:1:2` | The garden will be watered in the evening only. |
| `minutes-2:1:3` | It was proposed that the cost of repairing burst garden pipes is shared by all apartments. The vote was moved to the next meeting. |

### Roof warranty, version 1, valid until 2025-12-31

| Clause id | Text |
|---|---|
| `roof-warranty:1:2.1` | The roofing company repairs leaks in the roof free of charge until the end of this warranty. |
