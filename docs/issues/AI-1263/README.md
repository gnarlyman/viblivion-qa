# She runs under swinging blades in Ayleid ruins

**Classification:** AI Play Issue (the walk's rule for swinging blades, `play/swings.py`).

## Seen
Veyra, `batch1_neutral_231`, Vahtacen, steps 326-331, three blades in a row (`00014BDA`, `00014BD9`, `00014BDB`, about 120 units apart):
- turn 10379: 538 -> 464 health, thrown into the next blade, turn 10382: 464 -> 236.
- turn 10511: 538 -> 464 health.

## Cause
1. A look older than 45 frames (`FRESH`) tells nothing about which way a blade moves. One wait lasts up to 40 frames plus the step, and here the looks lay 47 frames apart. A blade in full swing (48 units aside, on its way down) then counted as one that hangs still at its side, and she "runs through behind it", right under it.
2. A blade is taken to touch 60 units before and behind its plane (`LANE`). Between two blades 120 units apart there is then no safe spot: she counts as standing in one already and runs on without looking. At 55 units from a blade that swept past she was not touched.
