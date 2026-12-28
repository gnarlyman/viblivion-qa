# She stands still for seconds among enemies while the harness looks for a way round

**AI Play / harness** · build 398, 2026-12-28. No game bug.

**Seen**
- Urzara (`batch1_knight_070`, turn 216, The Flesh Spire) ran for the way out with a Clannfear and a Daedroth behind. The walk was held up near the door, 372 units from it.
- The search for a way round (`footing.past`, `solid.way`) took **4.09 s** and found nothing (`footings.jsonl`, seq 12684). The game runs on in that time: the next step covers 292 frames instead of 48.
- She stood on the spot for it: health 109 to 37. She died a second later.

**Size** (110 career sessions, `footings.jsonl`)

| | |
| --- | --- |
| Searches in all career sessions | 4,747 |
| Time | median 0.47 s, 1 in 10 over 2 s, longest 15.8 s |
| With an enemy within 1500 units (110 sessions) | 92, of which 47 took over 1 s |

**Cause**
The map is quick to make (0.1 to 1.3 s). The search over it is plain Python, spot by spot: 3.9 s of the 4.1 s here, 14.5 s of 15.8 s in the longest one. When there is no way, it goes over the whole map, twice (1000 and 2000 units to each side).

**Not the cause of the whole death**
Six enemies had her in the Wastes before that (348 to 96 health, turns 172 to 174), and she then went to and fro between two rooms with enemies in both (AI-819).

**Not a fix:** a time limit. Of the 47 long searches with an enemy near, 43 did find a way.

Evidence: `E:\ViblivionQA\ai_sessions\batch1_knight_070`, `turns.jsonl.xz` rows 12869 to 12876.

## Fix (PR #127, 2026-12-28)

All steps of the map are worked out at once, and jumps and drops are only looked for where the ground is uneven. 50 recorded searches repeated offline give the same way and the same cost: 158 s before, 21 s now, the slowest 16.1 s before and 2.2 s now. The one that cost Urzara 72 health: 3.9 s before, about 0.3 s now, plus 0.5 s to make the map.

**Still open:** a search over a big open map can take 2 to 3 s with its map. Live check pending.
