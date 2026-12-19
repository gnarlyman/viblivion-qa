# AI-170 · Preserve a crossing across side searches and equivalent routes

_Formerly H-364._

**Harness / QA Runner · fixed locally on recorded observations.** In `L5_terra_83` (build 135, from `L5_terra_72_t00884`), Terra followed the [crossing](../AI-165/README.md) through `000277F8` into the [lodge](lodge.png). The next leg at decision 6 was `0002B612`. A lookup for a living actor returned no hits. Repeating the original merchant query offered the [door back](back.png) (`0002B613`) and Terra returned to the [same balcony](balcony.png). Decisions 15 and 36 both ended within a unit of (-69950, 1918, 6973). Stopped at 43 decisions in 441 seconds.

Now the selected route survives a side lookup for the same visit and destination. A change of cell clears that memory. Check access again before reusing it. Replayed the earned ancestry, physical observations and real atlas with the empty search. At decisions 9 and 10 the route still named `0002B612`. The first failing test previously chose the entrance in reverse.

`L5_terra_85` took another route from the same save. The first County Hall result showed the crossing. The third (the room itself) retained a shorter straight-line estimate and a different first leg to `00007DE0`, 1,116 units below. Terra chose the third and [hit the railing](rail.png). Stopped at 20 decisions in 306 seconds.

When the alternatives share an onward junction, the survey now reuses the crossing cost up to that point while keeping each final walk separate. All seven County Hall results on the same observation used the same entrance. The first and third estimated 29,560 units while the second estimated 29,675. A door already within approach distance prompts an actual targeting check. Controls in `test_play_world.py` include a separate destination and a warning about the selected exit.

In `L5_terra_86` (52 decisions, 527 seconds) a refinement from potion merchant to the path to the merchant changed the destination from the actor to his cellar. Both shared the same onward junction `0002BA8D`. The old planner lost the crossing. The revised planner keeps the chosen exit across that refinement. Replaying decisions 11–13 returned `0002B612`. Changes of junction still invalidate the recommendation.

`L5_terra_88` started at the same save with the changes. At decisions 5 and 7 it entered `000277F8` and used the [other exit](exit.png), `0002B612`. After one travel timeout it reached West Weald Inn at 10, the cellar at 12 and [the merchant](merchant.png) at 14. It opened dialogue at 15. This run confirms the route. The refinement case above is a recorded-input test.
