# ~~AI-41 — Scenery threats missing from AI observations~~

_Formerly H-231._

**Harness / QA Runner. Fixed locally on build 135 (`5a9f1a0`).** The driver could query hostile actors. It lacked information about scripted traps, trigger volumes and damaging plants. The following evidence comes from two different incidents.

## Rockslide on a road

`MQ03_terra_02` turn 545 recorded 100 → 90 HP, followed by a fall of 365 vertical units during a healing attempt. No live actor was marked hostile. The [object under the crosshair](impact.png) was reference `0008DAB5`. Its game data identifies an avalanche trap, with a linked player trigger `0008DD92` just crossed, 10 damage and knockback. Nearby Blood Grass has no damage script. The nearest attacking Harrada was over 1,200 units away. These observations support a rockslide. The shim does not report the source of a hit.

The [fall into lava](fall.png) ended in [death](lava.png) after a backward move held for 180 frames. Automatic retry `20261215_192751_3e2f` walked through the [same spot](retry.png) with 100 HP. Both passed through (−6036, 8019, 324) before their outcomes diverged. This retry preceded the hazard changes.

## Moving trap during combat

In `MQ03_supply_02` turn 1342, the [crosshair](moving.png) picked a second avalanche object (`0008DAB4`, base `0008DAB3`). The reference origin was 1,387 units away in 3D. The chase continued forward and HP dropped from 94 to 84 on the next step. The player [lost the path](slope.png) under three ten-point hits and [stalled below it](below.png). A scamp was hostile too. The individual hit sources remain unknown.

Replaying that observation against the cached script catalog now detects the pick before the first HP loss. Travel and combat return control on first sight of a known damaging activator under the crosshair. The warning omits an unreliable distance. A repeat decision while the same object remains visible can proceed, since the effect may have ended. [Checks](../../../tests/test_play_combat_magic.py) exclude unknown and mismatched records, missing bases, trigger volumes, legacy sessions and repeated picks.

## Repeated hits beside a plant

In `MQ03_terra_03` turn 207 the [live pick](plant.png) was Harrada Root `0006A9B7`, 137 units away in 3D. Its script checks for the player within 250 units and specifies 5 damage. The nearest flagged hostile was a scamp 1,203 units away including elevation. Repeated five-point losses are consistent with the plant. On turn 210 the new movement checks yielded at 30 of the requested 180 frames after a five-point loss.

## Verification and limits

On the armored branch `20261215_201230_e1ff`, turn 692 [stopped the approach](trigger.png) 379 units from trigger `0008DD92`, reporting its link to avalanche `0008DAB5`. Terra chose forward movement. At turn 704 a [boulder appeared ahead](boulder.png) and the player took 10 damage. The warning establishes detection. The choice to continue still exposed the character to an impact.

In live session `MQ03_terra_04` turn 220, [travel stopped before contact](warning.png) at 100 HP. The driver received `hazard_near` with Harrada Root `0006A9B7`, distance 350, proximity check 250, bearing 55 degrees and relative height −48. Two other live plants were in the observation. The driver chose short lateral and forward moves, and still had 100 HP at turn 228. Its view came from the game data without driver screenshots.

Replaying both observations through the [hazard catalog](../../../src/vibqa/play/hazards.py) yields the linked trigger and avalanche in the first case and nearby Harrada plants in the second. The parser recognizes a subset of explicit damage assignments, trap casts and linked player triggers. The driver sees up to three nearby warnings or can query `survey hazards`. A live reference and base must agree. The script may already be inactive. Missing warnings are no guarantee of safety. [Controls](../../../tests/test_play_world.py) include harmless plants, a trigger for a harmless object, disabled damage and mismatched live data.

Walking yields on approaching a new hazard. The route planner prefers paths clear of close-range damaging plants. A fatal fall after an impact adds a temporary cost to the approach for that checkpoint's retry. In an offline replay of turn 545 the revised graph chose a route through a neighboring point 124 units east of the impact. The [tests](../../../tests/test_play_falls.py) keep a sole passage usable and exclude unrelated attempts, bad provenance, ordinary swimming and recovered falls. [Raw movement checks](../../../tests/test_play_move_safety.py) use short key holds while swimming or recently hurt. They cannot guarantee escape.
