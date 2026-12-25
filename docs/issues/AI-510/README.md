# AI-510: no way through the gate of Fort Grief

**AI Play / Navigation** · fixed in `src/vibqa/play/navgrid.py` (`KNOWN_WAYS`)

## What happened

"Caught in the Hunt" begins at the boat landing of Fort Grief. The paths on the road and those in the courtyard are two separate
pieces in the game data, with the open gate between them. `onward_try_052` was told that there is no way to Aleron Loche, who
stands in the courtyard.

## Fix

Links between two pieces of a map are listed in `KNOWN_WAYS`. It had them for rooms only. Now it takes outdoor ones too, and the
gate of Fort Grief is the first.

## Checked in the game

`onward_try_053` walked through the gate to Aleron and talked to him (decisions 7 to 12).

Test: `tests/test_play_navgrid_interior.py`.
