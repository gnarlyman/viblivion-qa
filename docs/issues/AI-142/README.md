# AI-142 · Lockpicking costs and delayed results

_Formerly H-336._

**Harness / QA Runner · fixed locally** in `play/v3.py`, `skills.py` and `practice.py` on build 135. `L5_terra_47` decision 216 exposed the numeric skill as a button with lock difficulty and pick count tangled in its label. The real choices were Auto Attempt and Close. The [first](first.png) and [next](second.png) clicks each cost a pick. Offline replay of turns 2073/2075/2077 with the changed reader gives Easy, skill shown 5, and 7/6/5 picks. `t02014` (`e9991bbc314a`) to `t02079` (`b9ca9efab29d`) confirms Security 5 → 6. The displayed value had yet to update. Cost history counts actual inventory losses, and learning checks physical saves. `t02649` (`f095adae3c2b`) later confirmed Security 7 and 61 gold.

Three assisted probes from `L5_terra_47_t02079` used the same Easy lock with 5 picks. `QA_L5_lock_01` returned [unconfirmed](miss.png). Even a half-second idle before another attempt could leave the cursor at −1,0. `QA_L5_lock_02` moved the pointer before clicking. The [opening animation](pending.png) lasted beyond the ordinary settle period, so the next order could arrive while the lock was opening. `QA_L5_lock_03` rechecked the selected control and readouts after hovering, issued one click, then waited with no further input for the unchanged display. The [contents](open.png) appeared within that decision, 19 gold and one lockpick, 189 frames total. The tests stopped voluntarily and removed the sandboxes. No claim of guaranteed success on a probabilistic attempt.

`tests/test_play_lock_display.py` covers changed and hidden options, equal numeric labels, an unresolved cursor, real pick loss, delayed and absent transitions, and only one click. `tests/test_play_practice.py` checks costs and learning.
