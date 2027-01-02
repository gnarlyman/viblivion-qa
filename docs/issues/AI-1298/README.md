# The floor map leaps through walls that run aslant

**Class:** AI Play Issue (navigation, `play/solid.py`)

Brienne (`vanilla_new_good_072`, steps 815-842) spent 28 steps in a yard in Bliss (cell `000122F8`, x 41134..42430, y 22729..23000, z 3024), 250 under the square. Every walk to Uungor or Fimmion ended `timeout`/`stuck`. Brienne jumped at the same wall again and again and got away by the map in the end. They had dropped into the yard from the place where they talked with Amiable Fanriene (turn 37819: z 3381 to 3167).

**Cause.** `Surfaces._leaps` named a way out by a jump onto the side of the stair (42159,22938,3133), through a wall that goes from z 3100 to 3315. That wall runs aslant: its columns on the map touch at a corner only. A diagonal leap passed between two of them. It also never asked whether there is room, in front of the ledge, at the height of the ledge.

**Measured** on leaps from all recorded floor looks (900 that went well, 900 that failed, drawn by lot; the old rule still names 747 of them): the new rule drops 176 of 396 failed ones (44 %) and 4 of 351 good ones (1 %).

**Fix.** Every column a leap passes, and one of the two beside each diagonal step, needs room at the height of the landing. The same for drops. `solid.VERSION` 5: crossings, ledges, outdoor and room tables are built anew, as they use the same rule.

**Open.** No way on foot is known out of this yard. Only the map leads out; nothing says so at once. Seen once in 96 sessions of this kind, so no rule for it.
