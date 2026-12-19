# AI-103 · A restricted room remained a recommended study destination

_Formerly H-297._

**Harness / QA Runner. Fixed locally.** In `L5_terra_31` three trips ended at the [same door](restricted.png). The character targeted `000309BB` at decisions 20, 33 and 49. All three attempts showed `crime_warning=true`. The model did not trespass, but leaving the chapel restored the suggestion for the same book. We stopped this pilot at 52 decisions.

[Branch history](../../../src/vibqa/play/progress.py) retains warnings on doors and book copies until a clear live check. The [map search](../../../src/vibqa/play/vision.py) labels the warning on a direct target, a route door, or a previously restricted entrance to a destination room. This does not prove every entrance is blocked. An explicit search can still find the place, while a [passive study suggestion](../../../src/vibqa/play/opportunities.py) skips the lead. If a room opens onto one unambiguous nearby named region through reciprocal doors, books and services report it. [Tests](../../../tests/test_play_opportunities.py) cover the second search from outside and clearance on a later recheck. [Atlas tests](../../../tests/test_play_world.py) suppress a region in the presence of ambiguous, unnamed or disconnected exits.

Replaying `L5_terra_31_t00429` verified the warning from the first visit across a save. The old observation offered the restricted book outside. Now `skill book Conjuration` shows the first result in Anvil with a warning and the passive hint instead gives a partial skill estimate. No named quest, reference or town is needed for the rule.

With the updated code, `L5_terra_32` resumed that save, queried opportunities, maintained gear and left for a contract. By decision 31 Terra had reached the guild contact, and `t00231` (`35fe0af66b6c`) recorded the next job at stage 10. This one retry did not repeat the chapel loop. The older `_30` branch also encountered an owned book at a merchant, which is another reason to preserve a warning after walking away.
