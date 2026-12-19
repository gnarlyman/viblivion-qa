# AI-236 · Distinguish floor changes inside a single interior

_Formerly H-430._

**Harness / QA Runner, build 135.** In Castle Chorrol West Tower the Unusual Painting was 46 units away horizontally but about 421 below. The pathgrid gave no route. At decisions 51 and 104 Terra tried to reach the ladder from above. The area name at both ends of the crossing was identical.

In the unmodified run Terra found the [correct hatch](hatch.png) at decision 107. Activating it at 108 changed the height from 524.3 to −14.8 without changing cell `00026059`. From the [landing](landing.png) the character reached [the painting](painting.png). Its activation did not produce a journal advance. At 117 an exit on the floor above returned `wrong_floor`. Terra reached [the return ladder](ladder.png) at 123.

When the first live survey result has a large height gap, show one possible crossing with an entrance on the current floor and a landing near the destination. Require a loaded door, reciprocal links, known landing coordinates and the same interior on both sides. Skip the suggestion when the path query already returned a route. Label the height change on the door. No claim of access or automatic activation. Travel still targets the requested object.

The old projection failed the missing-crossing test. Tests cover both directions, another cell, exteriors, missing or unpaired doors and same-floor destinations. Replaying the recorded surveys with the real pathgrid suggests `00027854` at decisions 49 and 103 (−539, then 252 horizontal units), no crossing at 109, and `000277EC` at 118 (+549 from the current position, then 249 horizontal units). The live descent independently confirms the mapping. No speedup is claimed.
