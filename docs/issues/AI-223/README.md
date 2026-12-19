# AI-223 · Aim beside an obstructed door center at close range

_Formerly H-417._

**Harness / QA Runner.** In `L5_terra_129` decision 27 Terra was 44 units from `00030FA1`. The crosshair saw static scenery `00030F6D` throughout the failed sweep. More looks, then the same approach, failed again. Terra eventually used a different exit. The post between two panels blocks the center of the requested reference.

Used the same build 135 save `L5_terra_127_t00390` and scripted inputs with no activation or checkpoint. `L5_pick417_centre` found the door from 59 units. The two checks below added a 200 ms forward step after centering the view. Both settled at `[-543.22,381.93,-597.14]`.

| Run | Live result |
| --- | --- |
| `L5_pick417_near` | [Center post](post.png), then [scenery at the end of the sweep](before.png), 19 looks |
| `L5_pick417_side` | [Door to Leyawiin](door.png) at sequence 10, six looks. The picked reference matched `00030FA1` and no crime warning was present. |

For a door within approach range where the crosshair still sees static scenery, use the existing two outer looks to check either side at eye level. Widen the angle as distance decreases. Require the exact requested reference. No position change, automatic activation or extra input budget. The failing test previously reported `arrived_no_target`. Controls cover another door, a character in front and a book. Both live checks ended at the four-decision limit with clean sandbox and process counts.
