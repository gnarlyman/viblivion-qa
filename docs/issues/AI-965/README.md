# "Someone stands in the way" is said of people beside or behind, and a closed gate is not named

**Class:** AI Play / Harness. Not a game issue.

**Seen:** `batch1_good_157`, turns 1497-1916, at the gate of Castle Anvil. Elara wanted to go to Smuggler's Cave, on the shore south of the castle. The walk led against the closed "Door to Anvil Castle Courtyard" (frames t0556, t0599). Six trips ended "stuck", each with "Someone stands in the way. Give them a moment". The guard meant by this stood 45 units off, on the side away from the walk. Elara waited, talked to the companion, and came back to the same spot. About two and a half minutes were lost until the planner took the map to the dock gate.

**Causes**
1. `skills._go_to` (`done`) and `Walker._bar` take anybody within `IN_THE_WAY` as the reason, whatever side they are on. The failed walk then does not count, so the door is never set aside.
2. No path point lies within 3000 units of the cave's door. The walk is then a straight line, priced at twice its length (`Walks.off`), and it goes through the castle. The first visit worked by swimming from the marker Dunbarrow Cove.

**Fix for 1:** only who stands between them and the next point of the walk is in the way.

**Open, 2:** the map should know for a door like this from which stop of the map a walk is possible at all.
