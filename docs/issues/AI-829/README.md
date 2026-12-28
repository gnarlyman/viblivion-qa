**Classification:** AI Play Issue (not a game bug). Seen on build 397.

## What happens
"Corruption and Conscience", stage 90. `batch1_knight_053` stands before the Suspicious Letter (`0003C37F`) in the Cheydinhal Castle Guard Barracks and wants to take it unseen for Garrus. Five tries (turns 33, 40, 56, 61, 65), at different hours, each end with `skipped: {"watched": 1}` and "Somebody sees you here, so you left it."

The barracks is never empty: 6 to 13 guards sleep, change shifts and walk about at every hour.

## Cause
`loot._Search.hide` crouches and waits until the sneak eye shows 0 (lost) or 1 (unseen). It refused 2 (noticed) as well as 3 (seen).

The engine (`viblivion` main `049b1832`) needs more than "noticed" for a witness:
- `Character::StealAlarm` asks `ProcessLists::SendCrimetoHighList`, which counts only actors whose stored detection level is above 0.
- `HighProcess::DetectActor` sets "seen" above `fSneakSeenMin` = 0, and "noticed" between `fSneakNoticedMin` = -20 and 0.

So at "noticed" there is no witness. The weight of the thing does not matter either: the alarm reads the stored level and does not work it out again.

## How common
All recorded `batch1_*` sessions have 19 tries to hide: 6 succeeded, 2 were really seen, and **11 failed although the eye never went above "noticed"** (`knight_051` six times, `knight_053` three times, `neutral_051` twice).

## Fix
`HIDDEN = (0, 1, 2)`: only "seen" stops her. Three readings in a row are still needed. Test: `test_noticed_is_not_seen`.

Live check pending: a theft at "noticed" must bring no bounty.
