# AI-512: nine tries to get out of Haskill's chair

**AI Play / Observation** · fixed in `src/vibqa/play/onward.py` (`_scene`), `tools/vib_shim/vib_sdl2_shim.cpp`

## What happened

In "A Door in Niben Bay" she sits down opposite Haskill, and he leaves when the talk is over. `life_01_049` and `life_01_050`
then tried to get up. Walking, jumping, using and travelling did nothing for nine decisions each. Two different models did the
same.

## Cause

The game's script takes the controls (`DisablePlayerControls`) and gives them back 23 seconds later, when the room has turned
into butterflies. The harness did not show that. The game stands still while she thinks, so the seconds passed only during her
tries.

## Fix

- The shim reads `PlayerCharacter::bControlsDisabled` and reports `controls_off`.
- While it is set she waits by herself, three seconds at a time and at most a minute. After that she is asked, and told that a
  scene holds her.

## Checked in the game

`chair_lab_1`, from the save before the talk: two automatic waits, then she stood up and walked to Passwall.

Tests: `tests/test_play_onward.py`, `tests/test_play_v3.py`.
