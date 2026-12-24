# AI-395: the session page sometimes asks for a picture that is not written yet

**Harness / AI Sessions page. OPEN, cosmetic.** Found 2026-12-24.

- **Seen:** 404 for `frames/t0718.png` of `onward_try_019` and `frames/t0378.png` of `life_01_022`. Both files were on disk a moment
  later, and the next poll showed them.
- **Cause:** the page names the newest picture before the game has finished writing it.
- **Effect:** one browser error line and a missing picture until the next poll.
