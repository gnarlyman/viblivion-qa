# AI-58 · The driver could not account for a person's daily schedule

_Formerly H-248._

**Harness / QA Runner. Fixed locally on build 135.**

`MG_join_01` looked for Falcar repeatedly in the same room. Turn 135 returned a hint to inspect a surface. A missing actor in a live sample does not establish that the actor is dead. [Search](../../../src/vibqa/play/vision.py) now suggests checking adjacent areas and working hours when a search for a living actor comes back empty.

The driver can open Wait with `press wait_menu` using the sandbox's normal T binding. The [duration control](../../../src/vibqa/play/skills.py) sends arrow taps while the slider is available. It checks the displayed hours and allows one correction if the initial tap only focused the control. It never confirms a wait. The player reads the duration and can confirm or cancel. The same slider can be adjusted when resting in a bed.

## Verification

Scripted controls from `MG_join_01_t00129` in Cheydinhal, without moving the player, started at [1:38 am](night.png). These controls ended at their decision limit or the end of a fixed list. They contribute no quest credit.

* `MG_wait_01` waited one hour and found no matching living actor at turn 6.
* `MG_wait_02` requested eight hours by dragging and [landed on nine](miss.png). The readback rejected it. `MG_wait_03` first sent two arrow taps but only advanced one hour. A later selection successfully reached eight.
* `MG_wait_04` set 3, 1, then [8 hours](eight.png). All three requests matched the displayed value. The driver then confirmed Wait and let the countdown finish. Turn 16 found living Falcar (`0002E547`, 116 units away) in the same hall. The player was still at (1385, 3582, 8095).

See the [validation and negative controls](../../../tests/test_play_bed.py). Presence still depends on the live sample. Schedules, names and coordinates are absent from the general wait control.

`MG_join_02` started from the same checkpoint with Terra. On turns 36, 39 and 41 it chose to open the menu, set an eight-hour wait and confirm. After the countdown it targeted living Falcar at turn 53. The [guild handoff](../../reports/main_quest/README.md#guild-preparation-branch) succeeded on the autonomous branch.
