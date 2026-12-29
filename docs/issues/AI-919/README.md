# Walk ends on a ledge below the door of Infested Mine

**Class:** AI Play issue (harness), not a game issue.

## What happens
Near `(-138498, 49650, 14900)` the character stands about 220 units from the door `00017545` and 250 below it. `travel` ends `stuck` (1935 frames), and again (379 frames). The steps aside, the jumps and the unstuck ladder all bring the character back to the same spot.

## Evidence
| Run | Code | Start | Result |
| :--- | :--- | :--- | :--- |
| `labplan_g2` | PR #190 | `(-139796, 48811)` | `stuck` 1935, then 379 frames |
| `labmain_g2` | `main` before #190 | the same | the same frames |
| `labplan_g1` | PR #190 | `(-135474, 53201)` | arrived |

Start node: `batch1_good_115_t02088`, build 406.

## Cause
Not known yet. To look at: where the walk leaves the path (steps 40 to 95 of `labplan_g2`), and why the floor map finds no way back up from the ledge.
