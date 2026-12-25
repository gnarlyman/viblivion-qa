# H-517: crash dumps of play sessions were left in the rotating folder

**Harness / QA Runner / Crash dumps** · fixed in `src/vibqa/crash_dumps.py`, `src/vibqa/play/session.py` and
`src/vibqa/play/career.py`

## What happened

- Since the storage cleanup of 2026-12-22 the dumps folder is on `F:`. `E:\ViblivionQA\dumps` is a junction to it.
- A play session moves its dump into `<session>\crash\` on `E:` with a rename. Windows refuses that across drives
  (`WinError 17`).
- The code caught the error, kept the old path in `result.json` and left an empty `crash` folder behind.
- Windows keeps only 100 dumps there and deletes the oldest. The folder was full.
- [G-198](../G-198/README.md) was written up as "no dump", because its `crash` folder was empty.
- Six more sessions of 2026-12-24 crashed while quitting ([G-154](../G-154/README.md)). Their career record only said
  "stopped", so nobody noticed.

No dump was lost. All seven sessions' dumps were still there and are now in `F:\ViblivionQA\dumps\kept\<session>\`.

## Fix

- `keep_dump` moves the dump and its numbered second copies into the session. Where that is on another drive, they go to
  `<dumps>\kept\<session>\`, which Windows does not count. `<session>\crash\where.txt` names the place.
- If nothing can be moved, `where.txt` still names the dump. An empty `crash` folder is not left behind.
- A career's record has a `crash` entry with the code, whether it was in play or on quit, and the dump.
- Tests: `tests/test_crash_dumps.py`, `tests/test_play_crash_dump.py`, `tests/test_play_career.py`.

## Still open

- `run-viblivion` and sweeps only link the dump in the rotating folder. Their dumps go when 100 newer ones have come.
- `HKCU\...\Windows Error Reporting\Disabled` is 1 on this host. Dumps are written all the same.
