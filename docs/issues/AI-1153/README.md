**AI Play Issue.** Raw incident #482, `vanilla_new_evil_060` (Veyrala), turns 130-247: about 110 decisions around Castle Anvil without reaching Smuggler's Cave (door `0002C385`), the way to Dunbarrow Cove.

## Cause
1. **No way over land from paving.** Before the castle gate the paving lies 37-39 units above the bare land. The overland planner (`play/nav/near.py`) then says the start is not on the land and returns no points ("no grid route confirmed"). The walk goes straight at the castle wall: 6 times, "stuck" at (-186583, -38607).
2. **A door ruled out from every side.** After two failed walks a door is left out of every way (`vision.no_go`). At t186 Veyrala swam 4,489 units (about 64 m) from the cave door, and was sent back round the castle because of the walks that had failed on its other side.

## Fix
- `near.py`: where a way cannot begin on the land and the straight line is not clear, it starts along the path network and goes over the land from the best point of it.
- `skills.failed_from_here`, used by `vision.no_go`: under the open sky a failed walk counts only in the cell where it ended. Indoors nothing changes.

## Evidence
- Offline, with the recorded position: before no points, after a way of 21 points round the west side.
- Game lab `lab_cas2` (build 407, from `batch1_neutral_213_t09984`): from the same spot before the gate one `travel` arrived at the cave door, 2,499 frames, unstuck 0.
