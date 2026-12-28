# AI-740: She could not search what was left of a Will-o-the-Wisp

**Type:** AI Play / Looting. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_59`.

**Seen:** Azura asks for Glow Dust. Shara killed two wisps for it. At the first one she looked for the body 40 times from the same spot, and nothing came under the crosshair. She left, and went to a shop for the dust.

**Cause:** Only some drops are left on the ground. What the game draws for the body includes its glow, and the middle of that hangs above them. Shara stood 95 units from this middle and about 190 from the drops. One reaches 150.

**Fix, for every body, every character and both drivers:** `skills.rummage` was made for bodies that came apart ([AI-488](../AI-488/README.md)). It walks up to the place where the game says the body is, and to the middle, and looks over the ground there. It is used now for any dead body she was asked to search and could not aim at.

**Tests:** `tests/test_play_strewn.py`.

## Reopened 2026-12-27: still not found (build 397, `batch1_good_054`)
Reported by the planner (incidents #13 and #14). All four searches of two wisps failed (turns 223, 224, 226 and 228). The Glow Dust for Azura stayed behind. The last search ran 501 steps.

**Why the fix does not hold:** the remains do not stay together. What is drawn of the body spreads down the slope after death:

| Record | Middle of what is drawn | Radius |
|---|---|---|
| 8402, death of `000C5403` | (108480, 139930) | 62 |
| 8411 | (109058, 140380) | 831 |
| 8475 | (110700, 142231) | 3436 |

`skills.rummage` walks to that middle and to a ring at 0.6 of the radius, here about 2,000 units away. The body's own position does not move.

**What the record offers:** at the end of the fight (8405, 8406) `000C5403` was dead and **under the crosshair**, 40 units off. She was not asked to use it, and `loot` walked away to the middle. `000C5402` was under the crosshair in its last living steps too, at the same distance.

**Fix to make:** search a body that is under the crosshair at once, before anything is walked to. For remains that spread, search around the body's own position and not around what is drawn.

## Verified 2026-12-27
Merged in PR #110 (`7521b702`). Replay `lab_ai740_b` from `batch1_good_054_t08407`, build 398: the remains of `000C5403` were found about 7,000 units from the place of death, and the Glow Dust was taken (176 steps, 1,662 frames).

**Not proven:** the second wisp, `000C5402`. The save `batch1_good_054_t07249` was made while the remains were still sliding and loads them differently, and she did not find them. From `t08407` this wisp was not searched at all.
