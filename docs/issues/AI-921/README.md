**Classification:** AI Play Issue (arbiter / menus). Regression from #207 (with the guard of #204). **Fixed by #215** (`e69c825f`).

### What happened
Every quest update, chapel blessing and Yes/No question ended a career session as `stalled`. The three soak careers met it within a minute of starting (`batch1_neutral_122`, `_123`, `batch1_good_116`, `_117`, `batch1_knight_114`, `_115`).

### Cause
- The arbiter pressed Tab at every message box (menus 1001 and 1011). Tab closes none of them: 22 of 22 stayed open. A click on an answer closed all 697 recorded ones.
- `DialogueOwner.guard` let only a one-button "Ok" through, and treated the tile `message_text`, which every message box has, as a hijack.
- Its patterns for a load prompt matched none of the game's own texts (`sLoadWhilePlaying`, `sReturnToMainMenu`).
- The pack, magic, map and character pages (`top_menu` 1) were closed as a hijack too, for instance while dropping things.

### Fix
Whoever decides answers the box. Only a box that leaves the running game is turned down, with its "No".

### Evidence
Recorded tile layouts in `tests/test_rt_play_arbiter.py`; a sweep over 21 recorded sessions cancels no screen a decision was made on. Picture: `ai_sessions/batch1_neutral_122/frames/t0012.webp`.
