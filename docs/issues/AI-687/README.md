# AI-687: No way into the rooms of a guild she belongs to

**AI Play / Navigation** · fixed, seen working in the game · found on 2026-12-26 in `rt_shara_46`

`travel` to Delmar in the Chironasium ended with `no_route`. The doors of the Arcane University need a key in the game's data, so the route search took them for shut. In truth they open for members.

**Fix**, for every character and guild: a locked door whose lock the game's own scripts open for members counts as open for a member (`esm_names.sealed_doors`, `world.py`).

Seen working in `rt_shara_47`: she found Delmar and ordered her staff.

Test: `tests/test_play_world.py`.
