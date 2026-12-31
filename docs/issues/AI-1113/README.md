# Sessions that start from the stored catalogs know no great gate, no floors and no crossings

**Domain:** Harness / AI play (`play/floorroute.py`, `play/session.py`). Not a game issue.
**Found by:** soak incident #381, `vanilla_new_knight_032` (Mograsha), Leyawiin's gate plane (worldspace 0004A99F).

## What happened
Mograsha used the Gate Control 0004F672 in Blood Well. War Gate 0004F66B stood open and the road to The Tower Portal 0004BD3D was free. `travel` left the road, went north over the rocks and got stuck behind the opened gate wing, again and again. The session ended "stalled".

## Cause
`floorroute` kept three kinds of facts in a module table by object id: the great gates of the planes, the true floors of rooms, and the crossings found on the ground of planes and towns. Since #343 (2026-12-31 01:24) the prepared catalogs are stored with pickle and read back by every session after the first one. The table is not part of that file. So these sessions had:

| | first session after a code change | every later session |
|---|---|---|
| great gates | 17 | 0 |
| rooms with their true floors | 1,688 | 0 |
| lands with their crossings | 32 | 0 |

An open gate therefore did not join the paths on both sides of it, a shut one did not part them, "which floor is this" fell back to the nearest path point, and planes were pieced together by guesswork.

## Fix
The facts are kept on the path grids themselves (`NavGrid.facts`), and are stored with them. The derived lookups stay in the table.

## Evidence
- Offline, the same route with the gate open: without the gate list it goes over the rocks (as she did, point for point); with it, through the gateway 68592,64616 and along the road to the portal.
- A bundle really stored and read back: 17 gates, 1,688 floors, 32 crossings; 202 MB instead of 164 MB, read in 1.3 s.
- `test_a_stored_plane_still_has_its_gates_floors_and_crossings`.

## Open
Not yet seen in a career. Probably had a part in other rows about planes and floors since 01:24 on 2026-12-31 (AI-1099, `wrong_floor`, `node_on_other_floor`): look at them again once sessions run with this fix.

## 2026-12-31: merged (#415), lab
Lab `lab_gate1` from Mograsha's save `vanilla_new_knight_032_t26337`, loaded from the stored bundle: through the open War Gate to The Tower Portal 0004BD3D, arrived. Not yet seen in a career.
