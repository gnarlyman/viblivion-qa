# AI-430: Two characters stole a book, because the sign of theft came too late

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

"The Refugees" (`00181CCD`) lies on a shelf in First Edition and belongs to the shop. `life_01` and `onward_try` both took it. A guard
stopped each of them for 12 gold, and `life_01_033` stood at the prison gate after that.

## Cause

The crosshair shows whether taking a thing is a crime, but up to 14 frames late. `loot` had read the sign of the thing before.

## Fix

The game data says who owns a thing. When it belongs to someone else and the sign says it is free, she looks for 24 more frames before she
believes that. A guild member still takes what the guild gives to its members.

`loot.SIGN_LATE`. Test: `tests/test_play_books.py`.
