# AI-172 · Capture a stable approach when the crosshair is still fading

_Formerly H-366._

**Harness / QA Runner · fixed locally on build 135.** `L5_terra_87` [found a book](../AI-171/approach.png) but arrived with `fade_lock=1`. There was no eligible save before the activation. A trial wait of 100 ms in `L5_terra_90` cleared the flag but the player drifted 0.134 units. Saving there would have lost the stationary aim required by discovery.

With interaction sampling enabled, a transient fade at a matching static target can now take up to four recorded input-free waits. While fading, sample at 100 ms. Allow 500 ms for drift under one unit to stop. Abort on a change of cell, reference, rotation, health, access, safety or pending milestone. Still require an unchanged position between observations and a quiet save. No turn chooses whether to activate an object for the driver. The audit checks the exact frame count and delivered inputs. Longer waits require the preceding arrival and initial short wait. An earlier audit rejected turn 36 as an unknown phase. Tests exercise a lingering fade, wrong targets, movement, hazards and unauthorised inputs.

`L5_terra_91` repeated the approach from `20261216_080944_3917_t06666`. Turns 37 and 38 recorded identical position (562.2243, −58.4429, −420.2851) and rotation. The [start](before.png) at `t00039` (`2aacfc90c0a1`) and [outcome](after.png) at `t00043` (`b3141a96cea4`) show the same reference and pose. The save records Alteration 5 → 6 and Willpower credit 2 → 3. No change to another rank, usage, gold or book ownership.

Discovery identified one activation at turn 41. The book page was between samples. The [Exit click](../AI-171/read.png) came from `L5_terra_87` turn 36, matching executable, cell, reference, title, base, capture size and observed cursor target. This is a single candidate. Neither play recording alone supplies the whole replay.
