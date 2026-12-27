# AI-783: Shut in behind a hanging root in Cursed Mine

**Type:** AI Play / Navigation. **Status:** open, cause narrowed down. Found on 2026-12-26 in `batch1_neutral_023`.

**Seen:** Veyra went south through a passage in Cursed Mine and could not get back north. Every way out and every way on leads through it. She got stuck at (-533, -1401) on four trips, wandered about for the rest of the session, and it ended as stalled. In the next session, from a save south of the same spot, she walked straight through, 50 units farther to the left (`batch1_neutral_024`).

**What stands there:** a root hangs from the ceiling (`root08.nif`). The map of solid objects (`solid.py`) leaves 123 to 124 units between the floor and its tip, and counts everything above 112 (`BODY`) as high enough for her. 50 units to the left there are 290.

**Likely cause:** she needs more room above her feet than 112. The way round is on the map, but the walker sees no reason to take it.

**Next step:** measure from recorded walks how low a ceiling she has really passed under, then set `BODY` by that. And a walk that got stuck at a spot should try the other side of the passage before it gives up.
