# A walk gives up at followers who stand in the only way, although they give way slowly

**Class:** AI play (harness), `play/nav/walker.py`.

## What happened
`vanilla_new_evil_068`, Leafrot Hollow, steps 41 to 82 (2027-01-01 09:14:42 to 09:18:02 UTC), raw incident #528. Four Everscamps follow Veyrala because of the Staff of the Everscamp. They stood in the passage at the gate, 100 to 190 units ahead. Every walk out ended as `stuck` or `same_blocked_route` ("Someone stands in the way. Give them a moment"). Waiting did not help: a follower does not move as long as the player is near.

Veyrala got out without help on the next walk, after 3.5 minutes.

## Cause
A walk that gains less than 32 units in two steps counts as held up. After three blind jumps it is given up. Each step against the scamps brought about 3 units, and they went along. The walk that got through gained 100 units that way in 30 steps, until the passage was wider.

## Fix
When nothing else has helped and somebody peaceful stands in the way, the walk pushes on as long as ten steps bring at least 5 units.

## Open
- Somebody who does not give way at all still ends the walk.
- The staff itself: bringing it to Darkfathom Cave ends the escort (AI-796).

**2027-01-01, #473 merged.** `nav/walker.py` pushes on while ten steps bring at least 5 units. In the last 26 hours 40 walks in 5 sessions ended with "Someone stands in the way", 36 of them at the Everscamps. Not yet seen in a live career.
