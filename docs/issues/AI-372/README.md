# AI-372: the harness's own Python crashed once at the start of a session

**Status: OPEN. Seen once; cause unknown.**

- **Seen:** `wu_road_old_r4` (2026-12-23 17:48), a scripted test session, eight at a time. Exit 139 (segmentation fault)
  right after the session took its game slot. No game was started, and no sandbox was left behind.
- **Not the symbol lookup:** it had already finished, and 96 lookups in eight processes at once ran without a crash.
- **Not the new thread settings:** this session ran the old ones.
- **Next time:** `vibqa` now turns on `faulthandler`, so a crash in native code prints where every thread was.
