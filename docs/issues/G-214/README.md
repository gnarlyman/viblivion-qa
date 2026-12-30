# Muurine survives the execution, and "The Lady of Paranoia" can't be finished

**Class:** Game issue. Probably also in the original game: UESP's page on Muurine lists "will not be killed by the execution", which makes the quest impossible to complete. That was read from a search result only (the page refuses automated reads). **Not checked on Retail yet.**

**Seen:** build 407, `batch1_neutral_152`, turns 1097-1133 (10:47 UTC 2026-12-30), about six hours into one game process. Incidents 101 and 102.

## What happens
Quest SE05, stage 130. Syl speaks, presses the button (`SE05SwitchRef`), and three markers cast `SE05ShockSpell` (300 shock damage, on target) at Muurine in the cage. Muurine's own script kills them when `IsSpellTarget SE05ShockSpell == 1`, and Syl then ends the quest.

In the bad run:
- `SESylRef.Speech` is -1 in the next save. Only the button script sets that, right after the three casts. So the casts were ordered.
- Muurine stands in the cage at (307, -3070, -1183), alive, 163 of 163 health, for the rest of the visit and in later ones.
- Nothing starts the casts again. Leaving and coming back or waiting for hours does not help. The quest stays at 130.

## How often
Four replays from the save just before (`batch1_neutral_152_t00963`), each in a fresh game, build 407: `labsyl_a` ended before the button was pressed. `labsyl_b`, `labsyl_c` and `labsyl_d` all worked: Muurine died, and Syl gave Ruin's Edge. In c and d the player talked to Syl in between, as in the bad run. So talking is not the cause, and the fault is not on every run.

## Not known
- Whether the bolts were fired and missed, or were never fired.
- Whether the long uptime or the many loads in one process matter.

## Steps to try in the game alone
1. `coc SENSHouseofDementia`, `setstage SE05 130`, go down to the torture chamber and stay by Syl.
2. Good: lightning hits Muurine, Syl talks to you. Bad: Syl goes to the button and back, and Muurine stays alive.

These steps have not been run yet. The save above is the proven start.

## Way out for a player
Muurine is no longer essential after the button (`SetEssential SEMuurine 0`), and Syl's script waits only for Muurine's death. By the scripts, killing Muurine through the bars should end the quest. Not tested.
