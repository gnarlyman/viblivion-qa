# The gate on the way to a door is not found when the door hangs between two floors

**Class:** AI Play Issue (harness), not a game issue.

**Seen:** `batch1_good_137` (Elara, build 407), Priory of the Nine `01002277`, turns 157-325 and 862-999. The way to
the basement door `01002281` leads down the stairs that Sir Amiel's Ring opens (`0100227D`, Knights of the Nine Symbol).
Elara carried the ring, walked back and forth over the symbol for 2000 frames twice (`stuck`), got `no_safe_route` for the
symbol itself, and then left for another quest. The Cuirass quest cannot go on without this.

**Cause:**
1. `skills.go_to` tells the trip the place of the door itself (-406, -839, -596). It hangs 74 over the lower floor and 66
   from its path, `_Floor.spot` knows no path point there, so `levers.known_shut` says that nothing is shut. For the spot
   in front of the door (-414, -773, -670) it names the symbol.
2. The symbol's own position is that of the foot of the stairs (-866). The place to use it is the floor over it
   (`Switch.pos`, -476), which `travel` and `go_to` do not ask for.

**Not a cause:** no wrong note about the gate is in the saves.

## Fixed by PR #242 (`7e60c9ae`)

- The walk names the spot in front of the door, not the door itself, so the gate on the way is found.
- For stairs under a lid in the floor, the height tells which side of the gate one is on. By the horizontal distance,
  everything on the lid counted as behind the gate.
- The symbol is used where it lies in the floor, not at the foot of the stairs (its own place).

**Checked:** `lab944_d`, from `batch1_good_137_t00307`: symbol used in 184 frames, stairs open, door reached, basement
entered. Before (`lab944_b`): `stuck` after 1,855 frames. Still to see live: `batch1_knight`.
