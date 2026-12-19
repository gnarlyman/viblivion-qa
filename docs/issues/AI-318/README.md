# AI-318: gear goals sent agents to earn gold and shop instead of looting

- **Domain:** AI Play Issue (`AI-*`), agenda (`src/vibqa/play/agenda.py`).
- **Goal:** `kvatch_gear`, build 323.

## What happened

- The user pointed out that most gear is free: bandits and marauders carry it. The agents planned around gold and shops.

## Fix (harness)

- `agenda._buys_gear(goal)` matches a short goal that is about buying weapons, armor or a shield. Its agenda row gets `BUY_GEAR_HINT`: defeat and loot armed enemies first, buy only what looting has not found, keep gold for repairs.
- The `kvatch_gear` goal text says the same.
- Test: `tests/test_play_care.py` (buys_gear).

## Status

Harness fix in place; live check pending.
