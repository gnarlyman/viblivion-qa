# AI-97 · A shelf could send the walker directly below an item

_Formerly H-291._

**Harness / QA Runner. Fixed locally.** In `L5_terra_21` on build 135 the first three approaches to a guild book ended in `arrived_no_target` at turns 42, 95 and 159. [First miss](miss.png). The actor stood at height 6,647 under an item at 6,997. The upper pathgrid passes 95 horizontal units away at height 6,868. Routing to the book's origin placed it 129 above that floor. The pathgrid accepts a goal up to 110 above the floor, so it fell back to the direct segment. Terra eventually reached it from upstairs on a fourth approach.

The [walker](../../../src/vibqa/play/skills.py) and survey use the same reachable landing for elevated items as for controls. The actual crosshair must still find the requested reference. A nearby item on another storey cannot trigger early aiming because its horizontal distance is small. The [two-storey control](../../../tests/test_play_vision.py) aimed from below before the change and now walks the stairs. It also checks a different item category and ordinary low objects.

From `L5_terra_18_t00702`, `L5_terra_22` arrived on the first attempt at turn 39 with [the book under the crosshair](shelf.png) at height 6,867. The live crime warning was false. The [next capture](notice.png) shows the skill notice during a fade. The [saved gain](../AI-96/README.md) was the same as on the longer route. Two more first approaches from the same start, `L5_terra_23` and `L5_terra_24`, both resulted in a verified approach checkpoint at turn 40.
