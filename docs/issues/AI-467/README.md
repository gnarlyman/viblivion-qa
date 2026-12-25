# AI-467: A locked door counts as the way out of a fight

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_036`, decisions 255 to 292, at Odiil Farm with four goblins on her. Four fights ended as "outnumbered" with 2, 0, 0 and 0 swings.
Each time the lockpick menu of the farmhouse was open afterwards. Her health fell from 210 to 123, with four potions drunk in between.

## Cause

When two or more are on her and the fight looks lost, the duel walks to the nearest door to another area and activates it. It never asked
whether the door is locked. `go_to` refused the same door, with the advice to fight.

## Fix

- A door she has seen locked, and has no key for, is no way out of a fight and no place to lead a foe through.
- The first time only the prompt at the door tells. Then the lock is left alone, the door is remembered, and she fights on.
- A door that is open by now is forgotten again.

`skills.shut_to_her`, `duel.py`, `engagement.py`. Tests: `tests/test_play_duel.py`.
