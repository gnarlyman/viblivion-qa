# Breaking contact leads to the nearest thing of the last search, even a flower beside the enemies

**AI Play** · death of `batch1_neutral_063`, 2026-12-27

**Seen:** Clannfear, Spiderling, Xivilai and Spider Daedra came up while Veyra gathered herbs near an Oblivion Gate.

| Turn | Action | Health | Nearest enemy |
|---|---|---|---|
| 47 | break contact to a Lady's Mantle, 1,075 units off | 368 | 537 |
| 48 | pick the Lady's Mantle | 341 | 307 |
| 49 | break contact to another one, 292 units off | 295 | 99 |
| 51 | run for Anvil, 15,930 units | 241 | 86 |
| 54 | turn and fight | 153 | 72 |

**Cause:** `escape_via_travel` in `situation_v1/options.py` takes the first row of the last survey, whatever it is and however near. The last survey had been for herbs.

**Measured** in the last 28 sessions of each career, 46 such escapes:

| Distance | Escapes | No enemy within 1,500 units afterwards |
|---|---|---|
| under 2,000 units | 18 | 1 |
| 2,000 and more | 27 | 6 |
| not known | 1 | 0 |

**Fix to make:** as an escape counts only a door, or a place at least 2,000 units away. With neither, the way to a town is looked for, as it is without any survey. And nothing is picked with enemies that near.

Related: AI-848 (the same option led into a dungeon).

## Fix 2026-12-28
Merged in PR #114. An escape goes only through a door or to a place at least 2,000 units away, else the way to a town is looked for. No plant is offered with an enemy within 1,500 units. Covered by `tests/test_situation_v1.py`, not replayed in the game.
