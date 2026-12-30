**AI Play Issue** (resolved by PR #241, `12781a0a`). **Not a game bug.**

**Seen:** `batch1_neutral_133` (Veyra), Xedilian (`0001033A`, `00010341`). Remote gates without `PGRL` links or switches (`000405A1`, `000405A4`, `0004059D`, `000405E3`, `000774F7`) stayed missing from `levers`, unlinked static-NIF `DOOR` teleport pads (`000405A3`, `000774FA`) looked like local swinging gates, and alcove load door `00011EEB` was not marked `doors_off`.

**Fix (PR #241, `12781a0a`):**
- `levers.py`: index off-pathgrid/non-`PGRL` shut remote gates, detect `.playgroup forward` openers, mark player-inert named `ACTI`s (handling `if/elseif/else` `isActionRef player == 1`), block off-grid alcove load doors in `_behind`, and track live 3D Gamebryo `NiBound` pose in `observe_live`.
- `nifmoves.py`, `nif.py`: add keyframe `vertical_span`, `has_moving_parts`, and exact `NiBound::Merge` `rest_vertical_bound`.
- `world.py` (`v43`), `vision.py`, `session.py`, `rt_play/moves.py`: filter static non-moving unlinked non-scripted `DOOR`s (`000405A3`, `000774FA`), surface `doors_off` in `_mark_other_levels` even without `far`, and exclude `inert` `ACTI`s from moves.

**Verified:** `verify_v43_gates_and_replays.py` on `batch1_neutral_133 mt=84` (`000405A2` open, `000405A1`/`000405A4` shut `no_switch: True`, `doors_off=['00011EEB']`, `00011EF3` open, `000405A3` `unreachable: True`); `v43` world + `walks` caches pre-warmed.
