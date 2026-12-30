# Sunken doors are never reached

**Class:** AI Play Issue (movement). Not a game fault.
**Seen:** `batch1_good_163`, soak-watchdog incident #109 (18 decisions at the underwater door of Deepscorn Hollow, `0A001319`, 640 below the surface).

## What went wrong
1. **Water Walking on.** A worn Necklace of Seawalking (`WAWA` active) held Elara on the surface. Five walks (turns 297, 483, 586, 721, 832) ended `timeout`. The planner found the cause itself and dropped the necklace.
2. **No dive outdoors.** Within 110 units sideways but at another height, `go_to` and `travel` ended `wrong_floor` (turns 963, 981, 1078, 1127, 1130). In water that is no other floor, only another depth.

## Fix
- `breath.sink`: before a walk to a place below the water, what gives Water Walking and is worn comes off.
- `go_to` and `travel`: a swimmer over (or under) the goal goes straight down or up to its depth, once per walk, from the surface too.
