# {ID}: Two bridges stand extended, the harness has them drawn back: the keep with the Sigil Stone is never reached

**Class:** AI Play / nav (harness), owner `play/levers.py`.

**Seen:** Urzara, `batch1_knight_102` to `_125`, the plane `0002C5E4` behind the gate at Skingrad. The Sigil Stone is in The Brooding Fortress. She has been in the plane in eight sessions, up and down both side towers, and never in the fortress. A search for "Sigil Stone" at the top of a tower (`_125` turn 2233) led back out of the plane.

**Cause:** the two levers `0004D3B2` and `0004D606` bring the bridges `0003036C` and `00032434` to the fortress. Both were used ("Bridges have been extended.", `_102` turn 2677). Her memory has both levers as used and both bridges as drawn back, and nothing ever looks at that again.

**The save knows:** `batch1_knight_125_t03373` has `bridgeExtend` = 1 for the lever and both bridges as extended.

**Wanted:** as for gates (AI-931): the levers of bridges are read from every save, and the bridges follow from them.
