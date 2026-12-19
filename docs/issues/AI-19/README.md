# AI-19 An outdoor quest notification interrupted the exit check

_Formerly H-208._

**Harness / QA Runner. Build 135, game revision 5a9f1a0.** Preserve the first outdoor crossing and distinguish it from a verified run.

## First outdoor crossing

The model-only save lineage ran from `NG_guide_01` through `NG_guide_04`, `NG_reference_01`, `NG_reference_02`, `NG_reference_03` and `NG_reference_05`. A human selected restart points between sessions during development. No external or mock actions were part of the saved lineage. [AI-17](../AI-17/README.md) documents the grate into the Sewers. [AI-18](../AI-18/README.md) documents the unnecessary wall detour.

In `NG_reference_05`, turn 33 reached the Gate to City Isle. Sonnet activated it on turn 34, selected Finished on turn 35, and activated the gate again on turn 36. Physical turn 489 changed from interior `000272F2` to exterior `00005E3D` at 80 HP. The next sample opened a Repairing the Orrery notification. The remaining passive waits stayed in the menu.

![Target before the exit](exit.png)

![Confirmation choices](confirm.png)

![City Isle behind the notification, frame 471](notice.png)

The first crossing is **unverified** under the sustained-play requirement. The old check lost the activation. Running the corrected judge on the unchanged records retains turn 489 and identifies a pending notification, with zero consecutive valid gameplay samples after the interruption. No credit was added to the old result.

## Verification rule

When a listed notification interrupts a new exterior arrival, give the driver its ordinary menu turn. Require a physical click linked to a model menu selection and a fresh sequence of ten valid, live exterior samples. A different cell, death, unrelated menu, missing click, discontinuity or nine samples cannot pass. `tests/test_play_exit_transition.py` checks these controls. Menu IDs and the expected transition are private goal data.

## First verified continuous exit

**Passed.** `NG_full_03` ran on build 135 (`5a9f1a04a55175054060f31393f57e5cf2d162c3`) with Sonnet 5.5, senses 3 and the dedicated `play_new_game` shim. The first sample was the title menu with zero saves. There was no seed, parent, external action, fallback, interruption, forced stop, reload or recovery. All 213 driver decisions came from the model. The trace contains 2,401 skill records and 41 harness records. No decision contained a compass observation or marker action. The four screenshot requests on decisions 10, 19, 107 and 142 contained no visible quest pointer. The driver received walkthrough text on 24 decisions, four from explicit requests. The run took 1,023.4 wall seconds and cost $3.006637.

| Decision | Observed outcome | HP |
| ---: | --- | ---: |
| 4 | Character created, in play in Imperial Prison | 80 |
| 17 | Beyond the secret passage after the audience | 80 |
| 56 | Entered Imperial Substructure | 80 |
| 86 | Entered Natural Caverns | 76 |
| 104 | Entered Imperial Subterrane | 55.08 |
| 153 | Entered The Sanctum | 80 |
| 188 | Entered the Sewers | 80 |
| 212 | Entered City Isle and remained in play | 80 |

All 16 checkpoint saves passed their recorded hash checks. The final checkpoint `NG_full_03_t02462` had unassisted ancestry. The driver did not load any checkpoint. The live run left a useful item behind ([AI-22](../AI-22/README.md#a-second-equipment-case)) and accepted The Apprentice after an unsuccessful selection of The Warrior ([AI-24](../AI-24/README.md)). The later loot cue and menu fix were absent from the run. This is one complete playthrough, with no claim of Retail parity or a whole-tutorial success rate.

![Decision 209 reached the Gate to City Isle](city-isle-gate.png)

![Decision 210 opened the final character review](finish-choice.png)

The model selected Finished on decision 211 and activated the targeted gate `0004BED7` on decision 212. Physical record 2645 shows one key down and one key up, a change from `000272F2` to `00005E3D` and 80 HP. Records 2645 through 2654 give ten consecutive valid gameplay samples, sequences 2459 through 2468. Removing the final sample in memory yields **unverified** with nine samples. Removing the activation also yields **unverified**. The original trace is unchanged. This crossing did not encounter the intermittent exterior notification. The earlier notification case remains covered by replay and automated controls.

![Tenth live exterior sample on City Isle](outside.png)

The host artifacts are under `E:\ViblivionQA\ai_sessions\NG_full_03`. Preserve `manifest.json`, `driver_io.jsonl`, `turns.jsonl`, `events.jsonl`, `result.json`, frames and the corresponding save tree. The game exited and the sandbox was removed.
