# H-218 Dialogue advice expires before the conversation

**Harness / QA Runner and Scripts. Open on build 135, game revision `5a9f1a0`.** On every visit to the Sanctum in the v3 repeatability experiment, the driver received the Baurus suggestion on its first decision in the area. The conversation it was supposed to trigger came later. The three visits include one checkpoint recovery. No game defect or Retail difference is claimed.

## How to check

Use the `turns.jsonl` journals under `E:\ViblivionQA\ai_sessions\<id>`. For each model turn, check `model_obs.nearby` for the Emperor's and Baurus's life states, `breadcrumb` for suggestion `16bad7874f12779b`, `breadcrumb_events` for its outcome and `model_obs_after.menu` for dialogue with Baurus. All turn numbers are zero-based.

In the [v3 source](../H-216/NG_nav_full_02_v3.json), `NG_nav_full_02` turn 226, the Emperor was already dead. Approaching Baurus opened dialogue on that same decision. In the three new visits, both characters were alive when the suggestion arrived.

| Attempt | Offered | Window closed | First Baurus dialogue | Turns after offer |
| --- | ---: | --- | ---: | ---: |
| `NG_v3_02` | 163 | 175, ignored | 190 | 27 |
| `NG_v3_03` | 180 | 192, followed but inconclusive | 198 | 18 |
| `20261215_113312_572a` recovering `NG_v3_01` | 55 | 67, followed but inconclusive | 69 | 14 |

| Suggestion shown on turn 163 of NG_v3_02 | Conversation with Baurus on turn 190 |
| --- | --- |
| ![The Emperor is still speaking](early.png) | ![Baurus speaking after the Emperor's death](dialogue.png) |

The [matcher](../../../src/vibqa/play/breadcrumbs.py) checks the living speaker and area. The mined rule has no other scene prerequisite. It can be offered once per context and has a 12-turn observation window. The effect check correctly withheld credit for later dialogue. The open issue is when the suggestion is offered. Investigate evidence of a change in the relevant scene or actors before proposing a general rule. A single source trace cannot establish which change was necessary.

## Repeatability results

Three concurrent New Game starts on build 135 used Sonnet 5.5 with [the frozen v3 snapshot](../H-216/NG_nav_full_02_v3.json), the same shim, prompt, walkthrough and ten active suggestions. Each started at the title with zero saves and had 400 decisions, 45 minutes of game time, one hour of wall time and one automatic recovery within those limits. **Two of three finished continuously. All three finished with recovery allowed.** All three exited alive with ten valid exterior samples. No human input or quest marker action was recorded.

| Start | Outcome | Decisions | Wall time | Cost | Exterior HP |
| --- | --- | ---: | ---: | ---: | ---: |
| `NG_v3_01` | [Died in Natural Caverns](caverns.png), [recovered and exited](recovered.png) | 134 + 108 | 22m 42s | $3.754870 | 98 |
| `NG_v3_02` | [Continuous](exit-02.png) | 246 | 23m 51s | $3.865151 | 110 |
| `NG_v3_03` | [Continuous](exit-03.png) | 265 | 25m 11s | $4.251476 | 110 |

The [opening check](../H-210/check_opening.py) verified passage on model turns 25, 18 and 18 at 80 HP. Recovery `20261215_113312_572a` loaded `NG_v3_01_t01197` with matching save hash and position within 0.7 units. It received the original failure context with 266 decisions left. [Replaying the local gate and exit checks](verification.json) showed one activation of the local gate in each finishing attempt and a crossing three physical turns later. Run 02 crossed while walking toward a nearby activator. The other two crossed while heading to the exterior door.

The original starts cost $11.871497 including recovery. All four processes exited cleanly and the runner removed their sandboxes. This small batch has no matched control for the effect of advice.

### Review

The reviewer replayed all three original journals after [correcting the treatment of a failed driver launch](../H-219/README.md). Of 25 suggestions, 21 had the expected effect, two were ignored and two were inconclusive. The recovery did not vote. The Sanctum suggestion remains unproven at 50%. The [next snapshot](NG_v3_review_v4.json) contains eight permanent entries, four candidates and one retired entry. It was generated after the batch and has not been tested live.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli play breadcrumbs learn NG_v3_01 NG_v3_02 NG_v3_03 --base docs\issues\H-216\NG_nav_full_02_v3.json --out E:\ViblivionQA\ai_sessions\_breadcrumbs\NG_v3_review_v4.json
```

## Learning when to offer a conversation

The [offline learner](../../../src/vibqa/play/breadcrumbs.py) reviews a missed or inconclusive approach when the same player later reaches the intended dialogue in the same visit. It requires a delivered approach or activation and the correct speaker on a visible dialogue tile. It looks back at the earlier offer for living, nonhostile actors who spoke to the player earlier. A name must identify one nearby actor. Of those candidates, exactly one other actor must be explicitly dead before the later approach. This avoids inferring a condition from every nearby casualty.

Two independently audited completions must agree on the actor. In `NG_v3_02` and `NG_v3_03`, the only qualifying speaker was Emperor Uriel Septim (`00032A18`). The recovery supplied no vote. The [timed v4 snapshot](NG_v3_review_v4_timed.json) adds this evidence to the [original v4](NG_v3_review_v4.json). All 13 entries, the 12 available suggestions, scores, history and parent are identical. No names, quest IDs, markers, coordinates or turn numbers were added to the runtime logic or driver instructions.

The matcher waits for an explicit death observation and a living, friendly target in a playable state with enough health and no nearby threat. Unknown state or a missing body defers the hint. It does not consume the opportunity. The driver can still approach anyone independently. The normal 12-decision window starts only on delivery.

### Same-input check

[Replay](check_timing.py) applies both snapshots to the recorded inputs. These projections measure delivery timing on fixed observations. They do not change historical scores or predict what a driver would have done with different advice.

| Trace | Original v4 offer | Timed v4 offer | Observed dialogue |
| --- | ---: | ---: | ---: |
| `NG_v3_02` | 163 | 190 | 190 |
| `NG_v3_03` | 180 | 196 | 198 |
| `20261215_113312_572a` (recovery) | 55 | 68 | 69 |
| `NG_nav_full_02` | 211 | 226 | 226 |
| `NG_full_03` | 154 | Withheld | 165 |

The last trace shows a trade-off. Combat left no safe opportunity between the observed death and dialogue. The original hint would have fit its window there. A delayed hint may never appear.

```powershell
.\.venv\Scripts\python.exe docs\issues\H-218\check_timing.py E:\ViblivionQA\ai_sessions NG_nav_full_02 NG_v3_02 NG_v3_03 20261215_113312_572a NG_full_03
```
