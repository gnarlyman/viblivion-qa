# AI-27 Losing track of a local gate on a route to a distant exit

_Formerly H-216._

**Harness / QA Runner and Scripts. Fixed locally on build 135, game revision `5a9f1a0`.** Two [breadcrumb trials](../AI-25/README.md) reached the sewer gate at approximately (375, 1697) and failed to get through. Both had selected the correct exterior door. The obstruction is a local door, distinct from the destination and the nearby activators. [AI-18](../AI-18/README.md) covered a different path lookup problem.

## Reproduction evidence

Inspect `turns.jsonl` under `E:\ViblivionQA\ai_sessions\<session>` in physical `turn` order. Model turns below are zero-based. Check the exact reference under the crosshair before the delivered activation, including inputs internal to a movement skill. Check displacement on the next route attempt.

| Session | Local gate `00066686` | Next movement toward City Isle `0004BED7` |
| --- | --- | --- |
| `NG_full_03` | Movement skill activated it at physical turn 2572 | From (375, 1697) to (2773, 2052) on model turn 208 |
| `NG_crumb_01` | Driver activated it at model turn 289 | From (334, 1628) to (2724, 2052) on 290 |
| `20261215_092043_c570`, control recovery | Driver activated it on 200 | From (375, 1696) to (2860, 2051) on 201 |
| `20261215_093635_436e`, second trial recovery | Movement skill activated it at physical turn 1505 during model turn 95 | Inspected and searched for a lever. Stalled without another walk through the gate |
| `NG_crumb_03` | Movement skill activated it at physical turn 3091 during model turn 382. Driver activated it again at 390 | Travel on 392 stopped at (377, 1699), about two units from its start. Turn 393 rejected the same route. The session used all 400 decisions |

![Second trial recovery at the local gate](gate-02.png)

![Third trial, travel blocked after the second activation](gate-03.png)

The turn 382 result gave the model the total distance moved and a timeout. It did not say that the skill had activated a local gate. The observation still carried an earlier “This gate is sealed.” message in recent history. That message had arrived at physical turn 2960, well before this activation. The second trial also saw that message earlier while interacting with a different reference, `0006B9E8`. No fresh sealed message followed the recorded activation of `00066686`. The shim cannot establish the open state, so a second toggle closing the door remains a hypothesis.

## Harness change

The clean driver can choose any exit in the world index. Both `go_to` and `travel` remember that choice across short interruptions. When forward progress stops, the walker checks the live crosshair and nearby door record, the loaded map, the current lock prompt, the heading and nearby hostiles. It can try a confirmed local obstruction once, then it continues along the same route. It leaves the chosen target and doors between areas to the driver. A new area clears this context. No marker, sewer ID, location name, quest step or scripted route participates.

The model sees the attempted interaction, its source, input delivery and fresh notices. The walk result preserves this evidence even after walking around the next corner. `advanced` requires a live, valid sample at least 160 units ahead of contact in the direction of travel. That measures motion. Only the offline verifier uses the sewer geometry to establish the crossing.

### Stair approach

In `NG_nav_gate_02`, the first three requests to approach the local gate ended at (574, 392), (-586, 316) and (572, 393), all on the lower floor. The path planner could join a step overhead and then skip ahead using horizontal distance. The waypoint on the return flight sent the walker back down the hall.

The planner now prefers a nearby level connection to the pathgrid, while retaining higher links when the grid is sparse. Indoor walkers check elevation before dropping a waypoint and approach the landing before turning onto a steep segment. The synthetic switchback test failed on the old planner. Its disconnected variant checks that a necessary higher link remains available.

From the same checkpoint, both the four-decision external control `NG_nav_stairs_probe01` and autonomous `NG_nav_gate_03` ended the first two requests at (869, 486, 6539) and (350, 1578, 6875). The second request reached the gate. The external probe used inspection commands for its last two decisions and correctly failed autonomous grading. It cannot vote on breadcrumbs.

| Foot of the stairs | Climbing to the upper landing |
| --- | --- |
| ![Facing the stairs](stairs.png) | ![Reaching the landing](landing.png) |

## Checkpoint results

All three used Sonnet 5.5 and the [same 12-entry snapshot](../AI-25/NG_full_03_v2.json) on build 135 without recovery. [AI-28](../AI-28/README.md) subsequently superseded this advice because one source run had reloaded. The two checkpoint histories independently passed the corrected audit. The first two runs tested the gate change. The third also tested the stairs. The two starting nodes came from the failed attempts above.

| Session | Starting node | Gate activation → crossing, physical turns | Decisions | Outdoor samples | Cost |
| --- | --- | --- | ---: | ---: | ---: |
| `NG_nav_gate_01` | `NG_crumb_03_t03132` | Walk 6 → 9 | 10 | 10/10 | $0.1344 |
| `NG_nav_gate_02` | `20261215_093635_436e_t01157` | Walk 315 → 318 | 15 | 10/10 | $0.2185 |
| `NG_nav_gate_03` | `20261215_093635_436e_t01157` | Driver 78 → 86 | 10 | 10/10 | $0.1127 |

The first two walks reported 197 and 164 units of forward motion in the next prompt. In the third, the driver activated the gate, looked up the exit and chose onward travel. One delivered activation sufficed in each case. These are checkpoint tests. Only a fresh start can supply an independent breadcrumb vote.

| Before activation | After activation | After leaving the sewers |
| --- | --- | --- |
| ![Gate under the crosshair](closed.png) | ![Open doorway](opened.png) | ![Outdoor sample from the stairs checkpoint](checkpoint-outside.png) |

[Recorded checks](verification.json) include the two failing controls. [The verifier](check_passage.py) checks the crosshair, delivered input, contiguous observations, movement through the hall on the far side, the destination selected for that movement and the independent exit judge. Run it from the repo root with retained sessions.

```powershell
.\.venv\Scripts\python.exe docs\issues\AI-27\check_passage.py E:\ViblivionQA\ai_sessions 20261215_093635_436e NG_crumb_03 NG_nav_gate_01 NG_nav_gate_02 NG_nav_gate_03 NG_nav_full_01 NG_nav_full_02
```

## Fresh title starts

`NG_nav_full_01` encountered a fresh sealed message at the unrelated activator `0006B9E8` on model decision 212. It later selected the City Isle door. During that walk the skill activated the local gate once on physical turn 2616, crossed at 2619 and reported 160 forward units. This verifies the local navigation behavior. The [earlier in-game load](../AI-28/README.md#the-diagnostic-title-start) disqualifies the continuous run.

**`NG_nav_full_02` passed continuously.** Sonnet 5.5 used the [corrected snapshot](../AI-28/NG_full_03_v2_audited.json), with nine active entries. No human input, reload, marker travel or recovery occurred. The title opening check placed the guard inside at decision 37, the end of dialogue at 45 and passage at 49. In the sewers, the driver selected City Isle, handled interruptions and climbed the stairs. On decision 262 the walker activated the local gate at physical turn 3167 and crossed at 3170. It reported 161 forward units even though the movement budget ended before reaching the destination. The next walk arrived. The final exit at turn 3238 led to ten valid outdoor samples at 110 HP.

| Gate under crosshair | After the single activation | Verified exterior |
| --- | --- | --- |
| ![Closed gate](before.png) | ![Gate opens](after.png) | ![City Isle](outside.png) |

The continuous pass took 267 decisions and 1,308.5 seconds and cost $3.930563. Total recorded model cost across both title starts and the three checkpoint tests was $7.848885. Cleanup removed the sandboxes. The separate controlled probe had no model cost.

### Next breadcrumb snapshot

The offline reviewer matched all nine offered suggestions to verified effects. This does not establish that the hints caused the pass. The [next snapshot](NG_nav_full_02_v3.json) contains five permanent entries, five candidates including an approach to Baurus in the Sanctum from decision 226, and one retired entry. [Three further title starts](../AI-29/README.md#repeatability-results) tested this snapshot. Reproduce from the retained journal with a fresh output name.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli play breadcrumbs learn NG_nav_full_02 --base docs\issues\AI-28\NG_full_03_v2_audited.json --out E:\ViblivionQA\ai_sessions\_breadcrumbs\NG_nav_full_02_v3.json
```

Verification included 735 passing tests, Ruff and a replay of the failed and successful gate traces. This is a harness fix. These results establish neither an engine defect nor a Retail difference.
