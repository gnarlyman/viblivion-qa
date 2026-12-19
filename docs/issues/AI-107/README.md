# AI-107 · A locked entrance blocked walking to a different door

_Formerly H-301._

**Harness / QA Runner. Fixed locally.** Build 135 `L5_terra_30` decisions 173, 175, 182, 204, 205 and 209 returned a lock on `0002D23A`. The final [Very Easy prompt](old.png) was on the reinforced door. The surveyed route went to wooden door `0002BA8D` 1,074 units away. The walk returned `locked_door` at zero steps. A bearing check had mistaken the first door for a barrier across the street.

[Walking](../../../src/vibqa/play/skills.py) uses confirmed load-door records to exclude transitions from the local gate and detour checks. It still reports the lock and never opens a locked transition automatically. Local or unclassified gates retain the previous stop. Replaying physical turn 1851 issues a walk with the master index, and zero steps without it. The [synthetic case](../../../tests/test_play_vision.py) failed before the change.

In `L5_terra_34` from earned save `L5_terra_30_t01787` (`3dcbc88e02f8`), the model independently targeted [the reinforced door](retry.png) at decision 4, selected the wooden door with the lock still visible and reached [the wooden entrance](public.png) at decision 6. The next target was `0002BA8D` with `crime_warning=false`. Terra chose activation. This verifies walking away from a known lock. It makes no claim about universal door access.
