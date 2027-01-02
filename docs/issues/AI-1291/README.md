**Classification:** AI Play issue. Not a game bug.

## What happened
Brienne (`vanilla_new_good_071`, incident #794) went to the locked Dementia Entrance (`00016FE5`) at the end of a tunnel in The Fringe. On the way out the Gatekeeper (`000435B8`) came. `retreat` ran back to the end of the tunnel, and it followed. About 27 steps went by between walks that ended "stuck" or "same_blocked_route" and fights that ended "hopeless". The session ended as stalled. `vanilla_new_good_072` began inside the tunnel and did the same again, until Brienne killed the Gatekeeper at step 19 with style tactical.

## Cause
1. `getaway._spot` takes the point farthest from the enemies. It does not ask whether a way leads on from there. At all four recorded positions the answer was the tunnel's end (-31805, -1648).
2. There is no room to pass. Brienne got at most about 97 to 109 units to the side of it, and the two bodies never came closer than 122.

## Measured (442 flights in 90 sessions, replayed on the path map)
| Where the flight led | Rid of the enemy |
| :-- | :-- |
| Way leads on for 3,000 units or more, first at every point | 176 of 272 |
| Closed pocket | 22 of 72 |
| Only past an enemy a step ahead (`PAST` = 300), open behind it | 5 of 36 |
| The same, closed pocket behind it | 2 of 17 |

So "run past them instead of into the pocket" is not the cure: those flights did worse. These are recorded outcomes, not a controlled comparison.

Fights that ended "hopeless": 13 of 3,571 in 110 sessions. About three of them were being won by the numbers. Not worth a rule so far.

## Open
- No code changed. A flight into a pocket could be left out when health is full, so that the character fights or goes on in the open. That needs a lab first.
- A walk that ends at a body in a passage too narrow to pass says only "stuck". It should say who stands there and that there is no room.
