# AI-745: She left better armor for want of four units of weight

**Type:** AI Play / Looting. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_59`.

**Seen:** A vampire in the Gutted Mine wore an Ebony Cuirass (armor 15) and Ebony Greaves (9). Shara wore an Orcish Cuirass (13.75) and Dwarven Greaves (7.5). She left both, with 23.5 of 430 free.

**Cause:** Loot never uses the last 20 units of her carry weight. A piece that takes the place of a worn one counts only by the difference ([AI-508](../AI-508/README.md)), here 7.5 each, but against the same limit.

**Fix, for every character:** For such an exchange 5 units must stay free, not 20.

**Tests:** `tests/test_play_loot.py`.
