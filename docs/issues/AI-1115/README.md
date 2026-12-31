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
