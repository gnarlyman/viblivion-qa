# AI-141 · A raised object behind an obstacle lost its floor approach

_Formerly H-335._

**Harness / QA Runner · fixed locally** in `play/skills.py` on build 135. In `L5_terra_47` decision 105 (turn 1211), a [crate](blocked.png) blocked the approach to the Unusual Painting. Decision 116 repeated the problem, 20 steps, 296 frames, four replans. The painting origin was 118 units above the player's feet. The only two pathgrid points inside the normal pick radius were upstairs at Z 526. A usable point on the same floor was 172 horizontal units from the painting, beyond the normal 150.

For an elevated activator, item or container after a blocked off-grid leg with no other route, search once for a connected approach on the current floor out to 225. Final arrival still requires the real interaction target. `tests/test_play_offset_approach.py` shows the original route is empty and rejects disconnected floor points, actors, an existing approach and heights outside the narrow gap.

Assisted checks used `L5_terra_47_t01216` (SHA prefix `b19169b57d47`). `QA_L5_tower_01` confirmed [a manual detour](manual.png). With the change, `QA_L5_tower_02` used a survey and one approach, 16 steps in 163 frames with two replans and zero unstuck attempts, [targeting the painting](fixed.png) from 135. Both voluntarily stopped and cleaned up. No campaign credit.

Autonomous `L5_terra_51` from `L5_terra_45_t02589` explored the wrong floor first. Decision 18 reached [the painting](autonomous.png) in one approach, 17 steps, 168 frames, two replans and zero unstuck attempts, range 136, target `000348E0` with no crime warning. Decision 19 activated it. This proves access only.
