# {ID}: Stands before a door with somebody in the crosshair, and takes the door for unreachable

**Class:** AI Play / nav (harness). Raw incidents #47 and #48.

**Seen:** `batch1_good_103` turns 108 to 291 and 2647 to 2771, `batch1_good_107` turns 2571 to 2656, at the Stone Door to Arpenia (`000175AB`).

The walk to the door ended `arrived_no_target` ten times. Each time Modryn Oreyn (`00023510`), who follows her, was in the crosshair. From the same spot the door was reached about 30 other times. The planner read it as "the door is 140 (664) units above her" and looked for another entrance.

**Cause:** `skills.go_to` looks for somebody in the way only when a walk ends `stuck`. For `arrived_no_target` nobody is named, and the next try stops at the same spot.

**Wanted:** when the crosshair holds a living person who is nearer than the thing she came for, the walk says who stands there and takes another spot before the door (or waits a moment). Test on the recorded stops above.
