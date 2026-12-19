# AI-160 · Choosing a city gate that reaches the far end of a crossing

_Formerly H-354._

**Harness / QA Runner · fixed locally.** In `L5_terra_60`, `_63` and `_65` a route to the castle could end [under the crossing](low.png). The apparent short path from gate `00001441` to `000288F5` included a final rise of about 2,135 game units without supporting edges. Offline the other exit `00007DE3` had a 13,525-unit path on the far side to within 42 horizontal units and one vertical unit. No inferred edges or door IDs are needed by the walker.

For land travel with a significant height change, look for connected start and end points at the right elevations. Keep ordinary partial routes available on sparse graphs. Compare nearby parallel gates by the presence of a continuous route beyond the exit, then a connection on both sides, then walking distance. Retain the bounded search. Reuse the choice across options with the same onward passage and add each remaining walk separately. Door headings are excluded from distance.

`L5_terra_70` exposed [another case](steps.png) at decision 46. The player was on a landing with the closest grid point 323 units below. Its three suggestions still used the low gate or the west gate. Applying the second change to that recorded position now yields `00007DE3` for both matching doors and the cell, with distinct remaining walks of 14,759, 14,874 and 14,759. A map calculation cannot prove traversal.

`tests/test_play_exterior_height.py` failed on stacked nodes and then on the three-door sparse start. The earlier onward-distance test also caught an incompatible fallback for grids without the new method. The 42 related tests passed after correction.
