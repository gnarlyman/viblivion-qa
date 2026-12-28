# Under water a heal is refused, with a hint that is not true

**AI Play Issue**, harness code. Not a game bug.

**Seen:** `batch1_neutral_077` (build 398) asked for a heal under water at turns 3018 and 4690, the second time with 147 of 398 health and 14 seconds of air. Both were refused with "You are swimming, and nobody can rest or cast like that. Go to where you can stand first." The plan then read "Reach solid ground where Restoration works". `batch1_knight_070` got the same words twice (turns 1413 and 1414) at the surface, right after a bite.

**Cause:** a spell does work in the water, with the head out and nothing hurting her (AI-859). The heal does not come up by itself, and the hint was written for resting.

**Fix:** a heal asked for under water comes up for air first and then casts. If that is not possible, or something has just hurt her, the hint says so. Nearly dead and with a potion she still drinks at once, without coming up.

## Fixed 2026-12-28 (PR #125)
Unit tests only. Six replays did not bring her under water wounded, so this needs a career to confirm it. The old hint blocked `batch1_neutral_077` twice more (model turns 130 and 132, 131 of 398 health).
