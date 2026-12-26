# AI-759: A chest left locked was not tried again with new lockpicks

**Type:** AI Play / Looting. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `start_01_001`: "She skipped some locked chests, any idea why?"

**Seen:** Elara came to a chest with a Very Easy lock (`00159857`) without a lockpick. A moment later she found six on the skeleton beside it. She never went back to the chest.

**Cause:** What could not be opened is left alone for 24 game hours. That is right for a place she can't reach. For a lock it is only right as long as she has no more to open it with.

**Fix, for every character:** For a chest left locked, the harness keeps how hard the lock is, and the lockpicks, the Security and the key she had then (`locks.left_shut`). When she has more of it, and it is now enough for this lock, the chest counts again (`locks.worth_another_look`). That also goes for chests passed on a walk and for searched rooms in town. The list is kept with the storage state, so it outlives a session.

**Not changed:** Which locks are worth their picks. An Average lock opens at about 1 try in 17 at Security 5, so it still stays shut.

**Tests:** `tests/test_play_locks.py`, `tests/test_play_loot.py`.
