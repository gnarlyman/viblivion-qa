# AI-121 · An elevated door could make the walker turn around on every step

_Formerly H-315._

**Harness / QA Runner · fixed locally** in `skills.go_to`. Build 135, `field_training`.

In `L5_terra_38` the Market District exit `0002C43A` had a pivot some 484 horizontal units away and 387 above the arrival position used when coming through it from the other direction. The walker alternated between the [stairs](stairs.png) and the [street](street.png). At t495–498 crossing the 120-unit arrival radius reversed its aim twice. Reconstructing physical turns 650–685 reproduced all 36 walk steps with the two competing targets. At t686 it was 0.18 units from its position at t648.

Prefer a connected floor node on the approach side of a separated door. Keep the short final leg on the grid and retain progress past the arrival point when there is no such node. Require the actual pick. `tests/test_play_door_approach.py` covers the oscillation, missing target, hazards and bounds.

The isolated diagnostic `QA_L5_clock_01` replayed the approach from `L5_terra_38_t00407`. Its first `go_to` reached [the matching door](picked.png) at physical turn 35. Two more calls held the pick. This was a mock control on a separate play shim and is excluded from campaign credit.
