# Runs into the column of fire for a body that lies in it: the guard counts on a slower runner

**AI Play / harness** · `batch1_knight_072`, The Flesh Spire, turn 175, build 398, 2026-12-28. Urzara died at full health. No game bug.

**Seen**
- `loot` picked a body at (70, -191, -322). It lies in the column of fire in the middle of the tower (radius 279, 7,500 damage after resistance).
- The walk got stuck at the edge and hopped about. Then one step of 10 frames took her 95 units toward the column, to 277 from its middle. The guard dropped the key at the next step. She slid on, 217 from the middle, 348 to 223 to 0 health.

**Causes**
- **The guard's speed is out of date.** `deadly.py` (AI-788) counts on 5 units a frame. All three characters began at that. Their fastest steps are 8 to 9 now:

| Fastest 1% of walk steps | Early | Now |
| --- | --- | --- |
| Elara | 6.1 (`_018`) | 8.3 (`_074`) |
| Veyra | 6.4 (`_014`) | 8.7 (`_078`) |
| Urzara | 6.6 (`_014`) | 8.5 (`_072`) |

- **Nothing said that the body was out of reach.** Neither the choice of bodies nor the walk knew about the column.

**Fix, for every character**
- The guard uses the speed she has really made lately.
- What lies more than 60 units inside such an area is not searched, and `go_to` refuses it.

**Checked on recordings:** of 15,412 recorded steps in rooms with such an area, her real speed changes one: the step that killed her.

**Not changed:** the guards for lava and edges count on 5 units a frame too. Lava has 60 units of room on top. Edges have none on a walk.

Evidence: `E:\ViblivionQA\ai_sessions\batch1_knight_072`, `turns.jsonl.xz` rows 5328 to 5339, `edges.jsonl` last row.

## Status

Fixed in PR #128, 2026-12-28. Loaded into the careers by a restart. Live check pending.
