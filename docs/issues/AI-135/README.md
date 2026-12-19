# AI-135 · Stale sweep reservation after process ID reuse

_Formerly H-329._

**Harness / QA Runner · fixed locally** in `play/store.py`. At 12:54 UTC on 2026-12-16, `QA_L5_wheel_03` waited on eight reserved slots with only four active games. Batch 514 last updated at 00:58:55 UTC and its process ID 15176 now belonged to WmiPrvSE. There were no running capture rows.

SQLite compared an ISO timestamp containing T to a timestamp containing a space. On the same day this treated even an eleven-hour-old row as fresh. Normalizing the stored timestamp with `datetime` now returns zero reserved slots for the same database. The live process count, admission lock, 90-second threshold and total cap of twelve are unchanged. The old waiting diagnostic was stopped before launching a game. No other batch was edited. `tests/test_play_sweep_reservation.py` covers a stale ISO row, a fresh running pool, a dead process and a finished pool.
