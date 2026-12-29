# Travel does not dive into a flooded tunnel

**Class:** AI Play issue (harness), not a game issue.

## What happens
Fort Magia (`0003CD76`), on the way to the door `0003D267`. The path runs along the floor of a flooded tunnel. The character swims on the surface and stops at `(358, -1834, -1434)`, under the edge of the arch. `travel` ends `stuck` twice, then `same_blocked_route`.

## Cause
- `_travel` never dives. Only `go_to` does (AI-381).
- `go_to` dives only when the path is more than `DIVE = 60` units below. Here the path points are 40 to 46 below, so it would not dive either.
- The tunnel's ceiling is at -1341 to -1360 and its floor at -1552 (from the meshes, `solid.surfaces`). The surface is above the ceiling, so there is no air inside.

## Evidence
| Run | Code | Result |
| :--- | :--- | :--- |
| `labplan_k2` | PR #190 | `hp_drop` after 762 frames, `stuck` after 871 |
| `labmain_k2` | `main` before #190 | the same frames |

Start node: `batch1_knight_112_t13457`, build 406.

## Fix wanted
Read from the floor map whether the way on is under water, instead of a fixed depth, in the one walker that all loops share. Mind the breath.
