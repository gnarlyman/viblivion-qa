# AI-416: With Endurance and Willpower full, a level would have waited for ten Agility gains

**Status: FIXED on 2026-12-24 in code and tests, before it happened.**

## Seen

The user: "shara has maxed out endurance, how will it handle that going forward". She was at 99 Endurance and 90 Willpower at level 8.
The planner was run on her save with Endurance at 99, at 100, and with both full:

| Endurance, Willpower | Attributes of the level | Gains it asks for |
|---|---|---|
| 99, 90 | Endurance (the last point), Strength, Willpower | Strength 9, Willpower 10 |
| 100, 90 | Strength, Willpower, Intelligence | Strength 9, Willpower 10, Intelligence 10 |
| 100, 100 | Strength, Intelligence, Agility | Strength 9, Intelligence 10, **Agility 10** |

She has no way to train Agility on purpose, so the third level from now would have been held back for it.

## Fix

An attribute that only stands in (Agility, Speed, Personality) takes the bonus that came by itself. The level waits only for those she can
train: Endurance, Strength, Willpower and Intelligence.

`_open_row` in `src/vibqa/play/leveling.py`. Tests: `tests/test_play_leveling.py`.
