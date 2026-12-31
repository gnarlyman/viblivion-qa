# A session that hangs, or is ended from outside, costs the career its running game

**Class:** harness issue (AI play). **Seen:** `batch1_knight_173` to `_176`, 2026-12-30 20:00 to 20:14.

**What happened:** session 173 hung in an endless walk (AI-1018). Nothing in the career noticed: the first sign was the watcher's stale status. The game was parked by hand and the session ended from outside with a result that handed the game on. The next session refused the save ("incomplete New Game turn history"), because the last chapter of 173's record had no seal. It ended without a result, and the career then told the parked game to quit. Urzara's game, which had run since 06:49, was lost, though both the game and the save were fine.

**Wanted:**
1. A session that has computed for some minutes without a step of the game ends itself: it parks the game, seals its record and writes its result.
2. A session that is gone without sealing its last chapter gets that chapter sealed before the next one reads it. The data are complete, only the seal is missing.
3. A session that breaks before it has taken the game over does not make the career quit that game. The next one can still take it.
