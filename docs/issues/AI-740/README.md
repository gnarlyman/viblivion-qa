# AI-740: She could not search what was left of a Will-o-the-Wisp

**Type:** AI Play / Looting. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_59`.

**Seen:** Azura asks for Glow Dust. Shara killed two wisps for it. At the first one she looked for the body 40 times from the same spot, and nothing came under the crosshair. She left, and went to a shop for the dust.

**Cause:** Only some drops are left on the ground. What the game draws for the body includes its glow, and the middle of that hangs above them. Shara stood 95 units from this middle and about 190 from the drops. One reaches 150.

**Fix, for every body, every character and both drivers:** `skills.rummage` was made for bodies that came apart ([AI-488](../AI-488/README.md)). It walks up to the place where the game says the body is, and to the middle, and looks over the ground there. It is used now for any dead body she was asked to search and could not aim at.

**Tests:** `tests/test_play_strewn.py`.
