# In a big window every small button is missed: the game shrinks its window and the harness does not notice

**Class:** harness issue (AI play). **Seen:** `batch1_knight_177` and `_178`, 2026-12-30 20:16.

**What happened:** Urzara is the career chosen for the Twitch stream, so a new game for that career is ordered with 1440 x 1080. Both sessions got stuck in the repair window: Exit was missed each time, and they ended as stalled after 12 decisions. The next session could not take the running game over either, as its clicks in the load menu missed too, so each session started a new game.

**Cause:** the desktop has 1920 x 1080. The game makes a window smaller that does not fit with its frame, here to 1388 x 1041 (`PlatformSDL.cpp`, as intended). The harness went on calculating with 1440 x 1080, which put the pointer 42 x 34 pixels off.

**Fix:** the session and the hand-over ask the window for the size it really draws. The ordered size is kept for starting the game and for the question whether the next session can go on in it.

**Evidence:** `frames/t0011` to `t0020` of session 177 show the pointer beside Exit. The live window measured 1388 x 1041.

**Verified live (2026-12-30, `batch1_knight_180`):** in the 1388 x 1041 window menus and dialogue answers are hit, and the session plays on. The repair window and the hand-over to the next session have not come up yet.
