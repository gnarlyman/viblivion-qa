# s_wave2_magic_vampire_shrine selects the player with a click when the view is third person, disables them and crashes the game

| Field | Value |
| --- | --- |
| **Domain** | Harness / QA Issue (scenario) |
| **Status** | Open, low |
| **Run** | `V#15302` (build 393), 1 of 155 viblivion runs; `V#15449` (build 399) passes |

## What happens

- The scenario places a creature, clicks at a fixed spot of the console to select it, and types `SetPos`, `SetAngle` and later `disable`.
- In `V#15302` the view was third person. The click hit the player: `vib_f13807.png` shows "oiaehjwdoiha" (`00000014`) as the selected reference. In the clean run `V#15449` it is "Skeleton" (`ff000903`) in first person.
- An earlier `disable` (frame 12677) went to the same selection. Seven frames after the console closed the game read a null pointer: `Oblivion64.exe+0x2c4e47`, `HUDMainMenu.cpp:891`, `pPlayer->GetCurrentAIProcess()` is null.

No game issue: only a player disabled by the console has no process there.

## Not known

Why this one run was in third person. About 240 runs went through the machine in that half hour.

## Fix

Set the view first, or select by reference (`prid`) instead of by a click.

### Correction

That the `disable` at frame 12677 hit the player is inferred, not seen: it belongs to an earlier click than the one in `vib_f13807.png`. The view was third person before it as well (`vib_f12666.png`), and nothing else in the script takes the player's process away.
