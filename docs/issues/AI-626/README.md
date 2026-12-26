# AI-626: She walked at the same wall for four minutes, though a door led round

**AI Play** · fixed, seen in `rt_life_14` · seen in `rt_life_13`, turns 11420 to 12803

A door from the Catacombs of Sancre Tor opens onto a pool in the Entry Hall. The paths of the hall end 1,100 units from there. Mazgra walked straight at them again and again, left by the door, came back and did it again. The Catacombs have a second door, to the dry part of the same hall.

**Cause:** the hall has only one path, so everything on that level counted as joined to it (AI-586). The door planner saw no need for a way round.

**Fix, for any place without paths:** when a walk gets stuck where no path is near, and doors do lead round to the goal, that place is a floor of its own from then on (`floorroute.pocket`). The walk then ends with the doors to take. If no doors lead round, nothing changes.

Replay from the place she stood: `000341FD` to the Catacombs, `00033CA8` to the Hall of Judgement, `000344B2` to the upper floor of the hall. The first version chose a door nobody can open, see [AI-629](../AI-629/README.md).

**For all characters:** a place is the same for everybody. Such a dead end goes into one file next to the sessions, `_places/dead_ends.jsonl`, and every character knows it from then on.

Test: `tests/test_play_floorroute.py` (`test_out_of_a_place_without_paths_by_the_doors_once_the_walk_has_failed`).
