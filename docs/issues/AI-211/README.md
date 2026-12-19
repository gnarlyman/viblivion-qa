# AI-211 · Rejoin a path behind the player and keep it through shallows

_Formerly H-405._

**Harness / QA Runner, build 135.** After decision 128, `L5_terra_117` spent 131 more decisions within a 276 by 130 unit area in Leyawiin. Manual moves still delivered input. The route to several destinations kept starting across the same obstacle. All six nearest pathgrid points at the final save lay on that side. A connected path led away in the opposite direction.

When repeated forward attempts fail, remember up to six blocked directions for nearby retries across targets. Discard distant, stale, different-floor and different-cell observations. Clear the history after crossing areas or interacting. At most once per walk, look for a connected approach starting in a different direction. Restrict only the first leg, keeping the full graph usable beyond the obstruction. Follow those turns closely. Keep existing checks for gates, threats, hazards and swimming. In confirmed shallows the character can still walk. Retain the path when the water flag is set and both swimming and underwater are explicitly false.

All controls used disposable `mock:fixed_list` continuations of `L5_terra_117_t01539` without checkpoint creation. They earn no campaign credit.

* `L5_nav405_base` alternated between the same actor and a door. Four walks ended [stuck](blocked.png) within two horizontal units of the starting point, despite 89 movement samples.
* `L5_nav405_route` with only the alternate path moved 564 units away. Samples 24–26, then 30–32 detected water while still walking. Discarding the route on entry reversed the walker toward the blocked approach every few steps.
* `L5_nav405_wade` kept the same turn through the [shallows](shallow.png). The first walk reached its time budget 2,154 units from the NPC. The next walk reached [door 00033E26](door.png), 83 units away. It was locked and stayed closed. The last requested door retry was correctly rejected after the actor approach took the door outside the nearby list.
* `L5_nav405_actor` repeated the first leg and continued to [Ra'Jahirr](arrived.png). The raw target was `000359BE` at sequence 94, 136 units away.

Synthetic actor and coordinate walks initially failed behind a counter. They now reach the other side. Tests also check stale directions, floor and cell changes, disconnected nodes, a known blocked gate, true swimming, submersion and missing water flags. This isolates a navigation problem in the harness. No game defect was established.
