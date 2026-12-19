# AI-29 Dialogue advice expires before the conversation

_Formerly H-218._

**Harness / QA Runner and Scripts. Fixed in the harness on build 135, game revision `5a9f1a0`.** See [v4 live checks](#v4-live-checks) for the limits of live verification. On every visit to the Sanctum in the v3 repeatability experiment, the driver received the Baurus suggestion on its first decision in the area. The conversation it was supposed to trigger came later. The three visits include one checkpoint recovery. No game defect or Retail difference is claimed.

## How to check

Use the `turns.jsonl` journals under `E:\ViblivionQA\ai_sessions\<id>`. For each model turn, check `model_obs.nearby` for the Emperor's and Baurus's life states, `breadcrumb` for suggestion `16bad7874f12779b`, `breadcrumb_events` for its outcome and `model_obs_after.menu` for dialogue with Baurus. All turn numbers are zero-based.

In the [v3 source](../AI-27/NG_nav_full_02_v3.json), `NG_nav_full_02` turn 226, the Emperor was already dead. Approaching Baurus opened dialogue on that same decision. In the three new visits, both characters were alive when the suggestion arrived.

| Attempt | Offered | Window closed | First Baurus dialogue | Turns after offer |
| --- | ---: | --- | ---: | ---: |
| `NG_v3_02` | 163 | 175, ignored | 190 | 27 |
| `NG_v3_03` | 180 | 192, followed but inconclusive | 198 | 18 |
| `20261215_113312_572a` recovering `NG_v3_01` | 55 | 67, followed but inconclusive | 69 | 14 |

| Suggestion shown on turn 163 of NG_v3_02 | Conversation with Baurus on turn 190 |
| --- | --- |
| ![The Emperor is still speaking](early.png) | ![Baurus speaking after the Emperor's death](dialogue.png) |

The v3 [matcher](../../../src/vibqa/play/breadcrumbs.py) checks the living speaker and area. The mined rule has no other scene prerequisite. It can be offered once per context and has a 12-turn observation window. The effect check correctly withheld credit for later dialogue. The issue was when the suggestion was offered. A single source trace cannot establish which change was necessary.

## Repeatability results

Three concurrent New Game starts on build 135 used Sonnet 5.5 with [the frozen v3 snapshot](../AI-27/NG_nav_full_02_v3.json), the same shim, prompt, walkthrough and ten active suggestions. Each started at the title with zero saves and had 400 decisions, 45 minutes of game time, one hour of wall time and one automatic recovery within those limits. **Two of three finished continuously. All three finished with recovery allowed.** All three exited alive with ten valid exterior samples. No human input or quest marker action was recorded.

| Start | Outcome | Decisions | Wall time | Cost | Exterior HP |
| --- | --- | ---: | ---: | ---: | ---: |
| `NG_v3_01` | [Died in Natural Caverns](caverns.png), [recovered and exited](recovered.png) | 134 + 108 | 22m 42s | $3.754870 | 98 |
| `NG_v3_02` | [Continuous](exit-02.png) | 246 | 23m 51s | $3.865151 | 110 |
| `NG_v3_03` | [Continuous](exit-03.png) | 265 | 25m 11s | $4.251476 | 110 |

The [opening check](../AI-21/check_opening.py) verified passage on model turns 25, 18 and 18 at 80 HP. Recovery `20261215_113312_572a` loaded `NG_v3_01_t01197` with matching save hash and position within 0.7 units. It received the original failure context with 266 decisions left. [Replaying the local gate and exit checks](verification.json) showed one activation of the local gate in each finishing attempt and a crossing three physical turns later. Run 02 crossed while walking toward a nearby activator. The other two crossed while heading to the exterior door.

The original starts cost $11.871497 including recovery. All four processes exited cleanly and the runner removed their sandboxes. This small batch has no matched control for the effect of advice.

### Review

The reviewer replayed all three original journals after [correcting the treatment of a failed driver launch](../AI-30/README.md). Of 25 suggestions, 21 had the expected effect, two were ignored and two were inconclusive. The recovery did not vote. The Sanctum suggestion remains unproven at 50%. The [next snapshot](NG_v3_review_v4.json) contains eight permanent entries, four candidates and one retired entry. The v4 trials used the timed revision below.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli play breadcrumbs learn NG_v3_01 NG_v3_02 NG_v3_03 --base docs\issues\AI-27\NG_nav_full_02_v3.json --out E:\ViblivionQA\ai_sessions\_breadcrumbs\NG_v3_review_v4.json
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
.\.venv\Scripts\python.exe docs\issues\AI-29\check_timing.py E:\ViblivionQA\ai_sessions NG_nav_full_02 NG_v3_02 NG_v3_03 20261215_113312_572a NG_full_03
```

## V4 live checks

All three Sonnet 5.5 starts began at the title with zero saves on build 135. They used the same frozen timed v4 (`3edd6cb1`) with one automatic recovery each. **No fresh attempt reached the Sanctum.** Two attempts ended after both lives were lost and the third recovery was stopped on request. The batch has zero recorded exits and one interrupted recovery. It cannot establish an effect of dialogue timing on completion.

| Start | First stop | Recovery session and outcome | Total decisions | Cost including recovery |
| --- | --- | --- | ---: | ---: |
| `NG_v4_01` | [Natural Caverns, dead](../AI-32/caverns.png) | `20261215_133823_0ff4` died in the same area | 137 + 14 | $2.320424 |
| `NG_v4_02` | [Imperial Subterrane, dead](subterrane.png) | `20261215_134004_4fa2` died in the same area | 174 + 22 | $2.968648 |
| `NG_v4_03` | [Natural Caverns, Load screen](../AI-32/load.png) | `20261215_133647_ef28` stopped in Imperial Subterrane | 124 + 65 | $2.837734 |

[AI-32](../AI-32/README.md) records two false danger readings during sustained damage. Replaying the three original journals found 13 verified effects and four inconclusive offers. The recoveries did not vote.

### Focused Sanctum check

`NG_v4_sanctum_01` loaded verified checkpoint `NG_nav_full_02_t02631` within 0.65 units of its save position. It ran eight decisions before the requested stop ($0.107182). Both actors were alive on decisions 0–5. The original v4 would have offered the suggestion on decision 0. Timed v4 withheld it. On decision 6 the Emperor was dead, but a living hostile was 118 units away. The driver attacked and Baurus opened dialogue during the action. There was no safe turn to give the advice. This confirms suppression live. Positive delivery in a safe window is verified by recorded-input replay and tests only. No checkpoint counts as an independent completion.

![Baurus opens dialogue during the focused check](probe.png)

The total for all seven sessions was $8.233988. All seven results recorded sandbox removal. The host had zero game processes, active AI sessions, running runs or batches after shutdown.

### Compatibility and counterevidence

The archived trial snapshot uses the initial schema 1 encoding. Current review writes schema 2 when timing metadata is present so older readers reject it. Rebuilding the v3 batch with the current learner gave the same contents except for the schema number and checksum. Use this PR's reader for the archived trial snapshot. A fresh review directory preserves the original reports.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli play breadcrumbs learn NG_v3_01 NG_v3_02 NG_v3_03 --base docs\issues\AI-27\NG_nav_full_02_v3.json --out .\timed-v4.json --review-dir .\timed-v4-review
```

A direct conversation while the proposed actor is still alive invalidates that delay. Review checks the dialogue frame across the batch, including audited attempts that failed later. It remembers the counterexample so future votes cannot reinstate that condition. Another variant for the same encounter shares the timing check. Ambiguous observations never establish a delay.
