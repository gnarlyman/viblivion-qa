**Harness / QA issue (AI play), found through incident #315 in `batch1_knight_196`.**

Urzara had to raise Ajum-Kajin's disposition ("Information Gathering", needs 70 and then 90). Ten `charm` actions in a row ended `target_changed`, although Ajum-Kajin sat still right before Urzara and was the target each time. One of eleven worked.

**Cause:** the game starts a short screen fade some frames *after* the magic menu has closed. `care.charm` waits for a fade before the look (there was none yet), then turns to the person (6 frames) and took the fade that had begun meanwhile for a changed person. Recorded steps 1602-1603, 2056-2057, 3369-3370: `fade_lock` 0, 1, and 0 again about 15 frames later.

**Fix:** a fade after the look no longer ends the action. The sample one second later still has to show a clear screen and the same person under the crosshair.

**Seen in:** build 410, sessions `batch1_knight_196` t1600-t3371.

Seen live in `batch1_knight_197`, step 25 (17:36:31 UTC): `charm` on seated Ajum-Kajin ended `cast`.
