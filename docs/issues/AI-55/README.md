# AI-55 · The player could toggle sneak without sensing the resulting stance

_Formerly H-245._

**Harness / QA Shim and QA Runner. Fixed locally on build 135.**

The action already existed, but the body observation omitted the stance. This made it possible to stay crouched after a fight or unknowingly toggle sneak on when resuming a save. `body.sneaking` now follows the game's current player movement state. It is independent of detection by other actors. The [driver](../../../src/vibqa/play/prompts/driver_clean.txt) chooses whether to change stance. Older DLLs and unavailable samples omit this field.

## Verification

* `FG_sneak_sample_01` from `FG_mine_01_t00611` used a diagnostic DLL to compare the movement flags before and after two toggles. The value changed from `0` to `0x400`, persisted during a walk and returned to `0`. The [crouched HUD](on.png) and [standing HUD](off.png) matched. This diagnostic ended under the stall guard while repeating the same inputs.
* `FG_stance_01` used the separate `play_stance` DLL. The driver received false, true, true, true and true for wait, toggle, wait, move and wait respectively. `FG_stance_save` saved in sneak at `FG_stance_save_t00002`.
* `FG_stance_reload` received true in the initial model observation before a single keypress. The [first wait](loaded.png) retained it. The next toggle turned it off. It [stayed off](standing.png) through the following wait and movement. A 500 ms move covered 26 units crouched in the first trial and 38 standing in the second.

These fixed inputs tested sensing only. The controls stopped at their decision limits and their assisted lineage was kept separate from autonomous quest play. See the [missing and invalid flag controls](../../../tests/test_play_v3.py). The default DLL was left untouched.

## Autonomous use

`FG_mine_02` toggled sneak at turn 973. The saved stance survived a reload, the rest of the mine, fast travel and a return to the guild. With the older DLL, `FG_mine_03` tried to talk to a sleeping guild member. Activating him while crouched opened [his inventory](pockets.png) at turn 1666. The driver closed the menu without taking anything. That attempt was stopped.

`FG_mine_04` loaded the clean guild entrance checkpoint `FG_mine_03_t01073`. The first observation said `body.sneaking=true`. Terra chose to stand on its first decision and the next observation said false. The same actor now offered [conversation](talk.png). The prompt explains how stance affects interactions. No script issues the toggle for the driver.
