# AI-57 · The player could not see a red interaction warning

_Formerly H-247._

**Harness / QA Shim and QA Runner. Fixed locally on build 135.**

A nearby object's name does not establish whether the current player can take it. The dedicated `play_guild` DLL reads the game's current interaction warning. The [shim](../../../tools/vib_shim/vib_sdl2_shim.cpp) locates the target reticle through the build's optional PDB member and reads the crime flag on the named child from `hud_reticle.xml`. Another child is the sneak eye. Child order is insufficient to tell them apart.

The [clean driver observation](../../../src/vibqa/play/v3.py) reports `target.crime_warning` for a valid target. A warning applies to the current interaction. No warning on a container does not establish permission to take every item inside it. Missing data, including a missing offset on an older build, leaves the field absent. There is no permanent ownership label on a map result. The driver decides whether to interact.

## Verification

* `MG_join_01`, turn 167. Before joining, the [Novice Mortar & Pestle](mortar-red.png) (`00090411`) had the red hand and `crime_warning=true`. Terra consulted the guide and looked for the guild leader. The item count stayed zero.
* `MG_join_02`, turns 99–100. After Falcar admitted the character, the [same mortar](mortar-member.png) showed a white hand and `crime_warning=false`. Activating it increased `000105E3` from zero to one and left gold unchanged at 202. Both quest runs used normal input. They started at different places on the same save branch.
* `MG_chest_pre`, turns 57–58. The [barrel](barrel-red.png) (`000A3B9B`) had a red container icon and `crime_warning=true` before and after a wait. This was a bounded survey and approach. No container was opened. `MG_chest_before` rejected out-of-view references and did not test the warning.
* `MG_chest_post` ran out of walking time on the stairs. `MG_barrel_post` continued from that control and reached [the same barrel after joining](barrel-member.png). At turns 21–22 the container icon was white and `crime_warning=false`. Neither control opened it. These comparisons document the observed permissions on this branch. Time of day also differed.
* `FG_mine_04`, turn 43. The [standing player targeting Burz](burz.png) saw `crime_warning=false`. The ensuing interaction entered dialogue. A [crouched approach](../AI-56/arrived.png) showed a different symbol.
* [Observation controls](../../../tests/test_play_vision.py) reject non-booleans and limit the field to the current pick. [Symbol controls](../../../tests/test_play_belongings_symbols.py) cover absence of the optional offset.
