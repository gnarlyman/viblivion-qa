# Backing off in a fight goes over a ledge, and the crack below has no way out

**Domain:** Harness / AI play (fight steps, `duel_recover`; recovery from a wedged spot). Not shown to be a game issue.
**Found by:** soak incident #387, `batch1_neutral_205` (Veyra), Dunroot Burrow.

## What happened
Veyra fought an Elytra Matron and backed off. `duel_recover` went over a ledge, from height 5760 down to 5404 at (4202, 12040). While casting, Veyra climbed part of the way back and got wedged between roots at (4386, 12277, 5461). From there every `travel` ended `no_safe_route` or `stuck`, `rejoin_path` ended `node_on_other_floor`, and `repair` was refused with a hostile near. The session ended "stalled" after 18 decisions. Session 206 went on from an earlier save.

## Two gaps
1. Steps backwards in a fight do not look for a drop behind.
2. Wedged with no step possible: same class as AI-1106. The way out is to load an earlier save in the same game process.

## State
Not fixed. Gap 1 belongs to the fight layer plan (AI-1082, AI-1083).

## 2026-12-31: what the records say, and the first half of the fix (#437)

171 falls of 120 units or more in 582 sessions with a fight trace. 72 of them, from 45 sessions, were replayed through the guard (`edges.mind`):

| what led to the fall | falls |
|---|---|
| forward, with a known way back up (allowed) | 23 |
| ground too steep to be a floor: the guard knew nothing and left every key free | about 28 |
| the guard stops it by now, or she was falling already | 10 |
| no key at all, or none that led over an edge: a blow threw her off | 11 |

- **Fixed in #437:** on ground too steep to be a floor the surface itself counts. This was the fall of 1,300 units in the same session (`batch1_neutral_205`, step 6541).
- **Correction to gap 1 above:** in Dunroot Burrow the guard did let go of the key (steps 9261 to 9275). Veyra stood on the lip with the drop behind, and a blow pushed them over it. "Steps backwards do not look for a drop" was wrong.
- **Still open:** not to stand with the back to an edge. And the older guess inside `duel.py` (`_ledges`, by the paths, and three guards with fixed places): on 10,751 ordinary fight steps indoors it forbade a direction in 17 % of them, and in 98 % of those cases the ground went on level. It saw 42 of 342 real edges. It should ask `edges` instead.
