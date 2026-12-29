# Runs from a pack to a gate that the game data has as locked

**Classification:** AI Play Issue / escape options. Not a game issue. Seen on build 399. Low priority.

## What happened
`batch1_neutral_097` (Veyra), Morimath, decision 10: two Dread Zombies and a Headless Zombie close by. The option "Approach P1 (Gate (1230u, -113°)) to funnel or disengage" led to gate `00024E76`. That gate has a Very Hard lock, but its row said "shut: activate it once, then walk through". The run ended after a few steps with a timeout among the zombies: 414 to 277 health. The next run, to the door to Sel Vanua, 157 m off, was stopped at once: 277 to 206.

## Cause
A lock is known only after the character has looked at the door (AI-677, AI-873). This session had not been there yet. `esm_names.py` reads the lock (`XLOC`) of each door, but keeps it only for doors nobody can ever open.

## How much it matters
All `batch1_*` sessions, `go_to` a door with an enemy within 600 units:

| Door | Runs | Arrived | Mean health lost by the next decision |
|---|---|---|---|
| to another place | 451 | 226 (50%) | 3.4 |
| in the room, open | 93 | 49 (53%) | 8.9 |
| in the room, shut | 40 | 13 (33%) | -7.7 (gained) |

Shut doors are reached less often, but the 40 cases show no loss of health. So there is no ground for a rule against shut doors in general.

## Possible fix
Keep the lock level of every door in the names index. Leave a door out of the escape options while its record has a lock, unless it was seen open, or the character has the key or the skill for it. That needs a new index version, so all careers read the map data again at their next start.

## Seen again (review of 2026-12-28)
`batch1_good_094`, decision 70: on the way to Maro Rufus, travel stopped at the locked basement door `0004BA76` inside The Main Ingredient; Elara chose the front door instead. One move lost. Same cause: the lock is in the game data, and the route does not read it.
