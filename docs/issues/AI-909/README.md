**Class:** AI play / harness issue. Not a game issue: the trap works as it should.

## What happens

`ARFloorSMASHER01` (00025D64) is an Ayleid floor plate that rises some 660 units into the spikes of the ceiling (`ARTrapLongSpikes01`). A trigger zone over it (`TrigZoneACTORRESET01`) works it, and works it again ten seconds later for as long as somebody stands on it. So whoever stays is carried up again and again, for about 65 health each time. It rests on the floor for about a second and a half in between.

The harness does not know the plate. A walk that is carried up ends with `no_safe_route` ("No connected path down"), `rejoin_path` ends with `node_on_other_floor`, and then she waits, heals, listens or thinks where she stands.

| Session | Rides | Cost |
| --- | --- | --- |
| `batch1_good_101` t5361 to t5674 | at least 8 | up to 64.5 health each |
| `batch1_good_110` t227 to t363 (Arpenia) | 4 | 64.5, 64.5, 41.5, 64.5 |
| lab `labguide_2` (waiting on it on purpose) | 7 | 425 health, dead |

There are 20 of these plates in 14 places.

## Fix

{ID}: step off it as soon as it is down, before anything else is done there, and lead no way over it where there is one round it.

Found while testing AI-908.
