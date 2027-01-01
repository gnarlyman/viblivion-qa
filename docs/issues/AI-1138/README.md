**Found by:** `@soak-watchdog`, raw incident #435 (`batch1_neutral_209`, "Stuck in Test of Perception"), and the death that followed at 02:02:09 UTC.

## What happened

"Through A Nightmare, Darkly", Test of Perception (`000704D3`), a walkway of blocks over a deadly pit.

**1. Death at full health (step 15237, 476 of 478 health, no enemy, no trap near).** Veyra stood on a level block 50 units beside the path and 27 below it. `footing` wanted to jump over the rubble, one step of 84 frames. `pits.mind`, which brings back whoever slips off the path over such a pit, took that for a slip, and replaced the keys by "back to the path" for the whole length of the step. She ran 575 units backwards: over the walkway, off the other side, down into the pit. For 25 steps before that the two had worked against each other on the same spot.

**2. Seven walks to a door that nobody can use from there.** The Stone Door `000706C7` is only where one comes in: two blocks (`00070741`, `0007079A`) stand right before it. The route names it as the way out, `repeated_stuck` counted to 7, and the next plan chose it again. This cost three and a half minutes. The only way out is the Element at the far end.

## Fixed: 1

`play/pits.py` is the owner of "is she slipping into a pit?":
- Whoever stands on level ground (upright 0.9 or more) no more than a step below the path does not slip.
- The way back ends at the path, however long the step was.

Replayed over nine recorded visits to this place (3,481 steps): only 13 steps change, all on such level blocks, the deadly one among them. The guard fires as before on the recorded slides down the side of the walkway.

## Open: 2

A door that was not reached several times from close by, with a wall at the crosshair, should count as no way out. It must not shut the only real exit of a place. By the game data alone such doors cannot be told apart: a survey of 3,084 indoor doors, by rays from the door to places around it, did not show this one among the 45 most hidden.

`batch1_neutral_210` went in again with the old code, took the Element of Perception at 02:08:36 and left.
