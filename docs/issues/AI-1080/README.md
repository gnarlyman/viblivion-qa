**AI Play Issue** (fighting, choice of the way out). Not a game bug.

## What happened
`vanilla_new_evil_031` (Veyrala), battle of Kvatch, 2026-12-31 07:56 MST. She came out of the chapel by door `0007214D` with 216 of 216 health and stood 63 from it. Seven enemies were about. "Pull & isolate" sent her to the other chapel door `0007214E`, 566 away. Two Clannfears stood nearer to that door than she did. She ran into four of them, had 55 health left, and died in the fight there. Session 030 had ended much the same way.

## Cause
`TacticalField.build_spots` put the doors in order by two guesses from the first version:
- the door she came in by got the largest deduction of all (0.85), a rule for exploring;
- a door counted as cut off only when an enemy stood in nearly the same direction and nearer to her than the door.

Neither asks who gets to the door first.

## What the records say
223 walks to a door in fights, from 656 sessions of the last five days:

| | walks | did not get there | mean loss | lost 50 or more |
|---|---|---|---|---|
| an enemy nearer to the door than she | 97 | 41 | 12.2 | 6 |
| she nearer | 126 | 20 | 1.1 | 0 |
| of these, back where she came from | 57 | 3 | 0.1 | 0 |

## Fix
One question in place of both guesses: is an enemy nearer to that door than she is (`TacticalSpot.foe_first`)? Such a door comes later in the list, says so, is no way to pull enemies apart, and does not count as an escape in the risk she is told.

## Still open
Distances are straight lines, not the walk around walls.

## Seen live
`vanilla_new_evil_035` (first Kvatch battle with #372), 2026-12-31: every walk to a door in the last 45 decisions arrived (300, 63, 734, 232 and 82 away), among them the door beside her that the old code had passed by. She died later in the open, not on the way to a door. What is still missing there is a row of its own: she walks out again before anyone has followed.
