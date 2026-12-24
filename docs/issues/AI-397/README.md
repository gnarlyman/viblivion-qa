# AI-397: Cancel at the bed with a level earned

**Status: FIXED on 2026-12-24 in tests.** Not yet seen live.

## Seen

`onward_try_021` had a level earned. It fought two attackers beside a bedroll, found it blocked, and took the map to its guild
hall. At the bed it pressed Cancel five times, and wrote "no bonuses are confirmed ready".

The goal to sleep had been set aside after twelve decisions without progress, like any goal that does not move. So the cards
at the bed no longer named it.

## Fix

- The goal `level_up` is never set aside (`tracker.NEVER_PARKED`).
- At a bed with a level earned she rests without a question (`onward._rest`).
