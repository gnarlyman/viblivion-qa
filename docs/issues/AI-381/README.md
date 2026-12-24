# AI-381: a flooded passage stops her

**Status: OPEN**, worked around by going somewhere else.

- **Seen:** `onward_try_003`, decisions 39 to 46, Undertow Cavern. `go_to` the door `0003FDC8` to "Hold-Your-Breath" swam to
  (1471, -4007, -107) and ended `stuck`, 2,450 units short. The door lies at z -99, behind a passage that is under water.
- **What she did:** seven moves by hand on the surface, then she gave the door up and left the cave.
- **Cause, not checked further:** the walker swims at the surface and never dives. The path network goes on under the rock.
- **Idea:** when she is stuck while swimming and the next leg of the route goes on at the same depth, look down and swim on for a few
  seconds, with the same breath limit as in a fight under water.
