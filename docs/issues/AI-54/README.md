# AI-54 · Dead actors hid the last living match

_Formerly H-244._

**Harness / QA Runner. Fixed locally on build 135.**

`FG_mine_02` turn 1320, [Desolate Mine](room.png). The query `path to Savage Goblin` returned the eight nearest bodies. The complete nearby sample contained 111 entries. Reference `000027D9` at (4413, 2585, −702) was alive with 45 HP, but inactive in combat. It was absent from the compact nearby view and correctly absent from the hostile-only search. The driver started walking back to the exit while the contract was still at stage 30.

Named searches now place living actors first before taking the first eight results and computing a route preview. A `living` qualifier restricts the results to observed living actors. Hostility stays separate. Explicit corpse, loot and reference searches still work. The same turn now returns `000027D9` first. A [control with nine bodies and one live creature](../../../tests/test_play_vision.py) failed before the change and passes after it. Removing the survivor gives an empty living search.

`FG_mine_03` resumed from `FG_mine_02_t01192`. Turn 41 asked for `path to living Savage Goblin` and received the living, non-hostile reference with its path. The driver approached, fought after it became hostile and the [journal confirmed clearance](cleared.png) at stage 40 on turn 338.
