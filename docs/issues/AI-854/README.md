# She jumps off the end of a broken bridge into the lava

**AI Play** · `batch1_good_065`, Wastes of Oblivion (`0003E5AB`), turns 1174-1196, 2026-12-28

**Seen:** on the way to door `0003E746` Elara ran to the broken end of a bridge at (71130, 65556, 751), jumped twice and fell 850 units into the lava. Three tries to get out cost 207 health (357 to 151). She healed afloat and later reached the shore by herself.

**Cause:** `lava.mind` saw the lava ahead and took the forward key out of the step, but left the jump in it. She was running, so the jump alone carried her 78 units, over the edge.

**Fix:** where the guard shuts the way, the jump goes too. Test: `test_a_runner_does_not_jump_where_the_way_ahead_is_shut`.

**Still open:** the survey offered that door as the way, although the bridge to it is broken and no path leads over the gap.

## The door beyond the bridge, 2026-12-28
The path map knows no way to `0003E746`, but one to `0003E710`, the other door of the Spindle Shrine. In the planes of Oblivion such a door is now marked, and a door of the same name with a way comes first. Recorded walks: 138 of 163 arrived with a path, 1 of 8 at a door this rule marks. Standing off the path map, nothing is marked.

**False alarm, 2026-12-28:** in the Wastes `00099C15` at (-4392, -440, 4774) The Tower Portal `0009BDDC` is marked "no path is known to it from here". `batch1_knight_078` walked there without trouble (turn 1), and so did `batch1_knight_072`. The mark keeps nobody from going, so this is low priority.
