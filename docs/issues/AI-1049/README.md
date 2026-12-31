## What happens
Two faults around the start of a session, both seen on 2026-12-31 after #343:

1. **A start can take longer than a parked game waits.** #343 changed `compare/ess_diff.py` and `play/checkpoints.py`. Both are part of the key of the history cache, so every career read its whole history again at the handover of 01:36. The three long careers have about 4,000 saves each and need 18 to 20 minutes. The shim ends a parked game after 20 minutes (`kParkTimeoutMs`). All three were on course to lose their games between 01:56:52 and 01:57:33.
2. **The cache forgets careers that have not started for a while.** Since #343 `clean_progress` remembers a result for every save, and `_trim` keeps the newest 256 files of all careers together. A session leaves about 40 saves, so six or seven starts of other careers push out everything of a career whose session runs for hours. Its next start then reads everything again, without any change of the code.

## Evidence
- At 01:45:20 `batch1_knight_189` had read 1,896 of 4,124 saves after 8.5 minutes, `batch1_neutral_192` 1,589 of 3,833, `batch1_good_187` 1,603 of 4,165.
- `_cache/clean_progress` held 577 files at 01:42 and 1,667 at 01:46.

## What was done by hand
The three games were taken over and parked again at once, with an own mailbox. That starts the 20 minutes anew (shim log: `TURN adopted ... parked_ms=584141`, then `TURN parked`).

## What it needs
- A session that is still reading renews the wait of its parked game by the same steps.
- `_trim` keeps the newest results of each career, not of all together.
- `checkpoints.py` is itself part of the key. The change needs a step that carries the old results over to the new keys, or it causes fault 1 again.
