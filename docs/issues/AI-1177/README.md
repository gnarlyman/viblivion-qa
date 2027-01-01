# A trip that is to end outside a building goes in

**Class:** AI play (harness), travel. Seen in `vanilla_new_knight_048` (Mograsha), t637-t665, 2027-01-01 03:28-03:31 MST. Raw incident #542.

## What happened
Quest "Paranoia": Glarthir comes to a spot behind the chapel of Skingrad at midnight. The plan said "travel The Great Chapel of Julianos outside", so as to wait there. The trip reached the chapel's door and went on through it. Mograsha waited 17 hours inside the chapel and came out at midnight. Glarthir then stood inside the chapel's wall at (-64846, 2380) and did not move. No walk got to him, Mograsha gave up, and the quest was left.

The same had happened the night before (waited 16 hours inside, Glarthir in the wall at (-64795, 2147)). The third time Mograsha had waited out of doors. Then Glarthir came walking to the spot and all went well.

In the last 45 sessions 40 of 65 trips marked `outside` were followed by going through a door. Some of those are right (out of a house, through a town gate).

## Cause
`onward` stops an `outside` trip only if the survey row is the door itself. A row for the building or for somebody in it counted as "beyond the door", and the walk went on inside. Also, the answer said "activate it now".

## Fix
The trip stops out of doors before the door behind which the building begins that was asked for (`world.leads_into`). The answer says to stay outside.

## Open
- On the first night the decision was for "travel ... option 1" without `outside`, although the plan's step had it (`rt_play`, Team 1).
- Somebody who stands in a wall after a long wait is not recognised as such. A wait out of doors seems to bring them to the spot.

**Note:** the reference #481 in the tracker row is a slip. That PR belongs to H-535. The fix is #482.
