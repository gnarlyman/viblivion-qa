**Classification:** AI Play Issue (harness, not the game).

**Seen:** `batch1_knight_181`, 2026-12-30 22:37. In the battle for Bruma Martin was killed, and the game was lost while Urzara was alive (`load_menu`). The career went on from `batch1_knight_181_t00049`, the first of 59 saves of that session: over an hour of play and two finished quests would have been played again. It was stopped by hand and started from `t15439`, just before the battle.

**Cause:** `career._after_loss` took the first save of the session for every loss while alive. That rule (AI-692) was made for quests with a time limit, when sessions were short.

**Fix:** the newest save first. Each further loss like it in a row goes twice as far back (0, 1, 3, 7 saves), so a save with too little time left costs little.

**Note:** a running career keeps the old rule until its own process starts again.
