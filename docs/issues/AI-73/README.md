# AI-73 · Nearby service providers lost to distant placements with fewer doors

_Formerly H-264._

**Harness / QA Runner. Fixed locally on build 135.** A service query in `L5_terra_07` returned Norbert Lelles, a living actor with the merchant capability. The [dialogue while the job was active](dialogue.png) had no barter button. The first three alternatives had one doorway but estimated walks of 48,543 to 128,336 units. The inn nearby required two doorways. The list omitted the Anvil Mages Guild entirely.

[Service search](../../../src/vibqa/play/world.py) keeps living, non-hostile contacts first. It ranks static placements by the sum of within-area distances along a minimum-door route, then by door count. It reports these estimates and the placement's cell name when known. They establish neither current location nor willingness to trade.

On the same turn 237 observation the first three alternatives are now Maenlorn at The Flowing Bowl (2,307 units), Wilbur at The Count's Arms (7,181) and Felen Relas at Anvil Mages Guild (9,213). The [test](../../../tests/test_play_world.py) put a merchant 50,000 units away ahead of one 1,050 units away before the change, including when the more distant merchant shared the same worldspace. No live transaction is claimed from the replay.
