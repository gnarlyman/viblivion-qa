# AI-644: No way down through a hole in the floor

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_17`

Outside Cheydinhal, the way from the gate to Farwil Indarys leads through two caves. The first has three floors, one above the other. The path data does not join them, so no chain of doors was found. Mazgra looked for a way over the open rocks instead and got wedged between them.

**Cause:** these caves are built from pieces, and one of them has a hole in its upper floor, 130 units wide. The player jumps down, 312 units, which hurts nobody. The path data only knows ways to walk.

**Fix, for every place built like this:** `holes.py` lists the two kinds of pieces with such a hole, with its middle and both floors, as their shapes have them. `levers.load` finds where they stand (63 interiors), and `navgrid._add_holes` leads the way through the middle of the hole, downward only. That happens only where the floors are not joined already. Doors in 12 interiors have a way between them now that had none, among them The Bowels.

Checked on her state in `rt_life_16`: first cave, two holes down, out on the middle ledge, second cave, one hole down, and out right beside Farwil.

**Open:** in 116 interiors some doors still stand on parts with no known way between them. Many are meant to be apart, such as houses with two entrances.

Tests: `tests/test_play_holes.py`.
