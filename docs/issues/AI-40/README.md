# ~~AI-40 — Sleep menu exposed the prompt and date as buttons~~

_Formerly H-230._

**Harness / QA Runner. Fixed locally on build 135 (`5a9f1a0`).** The sleep menu background and prompt accepted mouse hits. The clean driver saw four choices including the date and question. It now sees just the available game buttons. The prompt, duration and clock are readable text. A menu that remains open after one click does not cause a second Rest or level-up selection.

## Evidence

`QA_bed_01` was an operator-controlled, disposable branch at the Kvatch camp. The driver searched for a bed, approached the bedroll, verified the live furniture reference `00024AFB` and activated it. The game offered a [one-hour rest at 5:13 pm](before.png). After accepting it, waiting for gameplay and activating the same bed again, the [clock showed 6:13 pm](after.png). The operator cancelled and ended the branch. It failed the main quest judge as expected. No save from this branch is used for autonomous progress.

Replaying the menu samples with the revised parser gives Rest and Cancel in the selection state, only Cancel while resting. [Tests](../../../tests/test_play_bed.py) cover unavailable options, single-click behavior, furniture targeting and a different object under the crosshair. The initial save was level 1 with two advances and no pending level. This verifies sleep only. Attribute selection still needs an eligible character.
