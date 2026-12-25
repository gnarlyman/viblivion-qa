# H-517: crash dumps were lost in four ways

**Harness / QA Runner / Crash dumps** · fixed in `src/vibqa/crash_dumps.py`, used by `play/session.py`,
`runners/viblivion_runner.py`, `runners/cross_save.py` and `runners/micro_fuzz.py`. New command: `vibqa crashes`

On 2026-12-24 the database had 210 crashed Viblivion runs. 5 still had their dump, 154 had lost it to Windows' rotation
and 51 never had one.

## 1. No dump at all when the game was started from Git Bash

- A process hands its error mode on to what it starts. Git Bash hands on `0x3`, which includes "no crash reports"
  (`SEM_NOGPFAULTERRORBOX`). PowerShell hands on `0x8001`, which does not.
- A game started from Git Bash dies of an access violation without a dump and without a line in the event log.
- Found by the crash test below: `crash_lab_1` ended with `0xC0000005` and left nothing.
- **Fix:** `report_crashes()` clears that flag before every start of the game, so it no longer matters who starts it.

## 2. Dumps of play sessions stayed in the rotating folder

- Since the storage cleanup of 2026-12-22 the dumps folder is on `F:`. `E:\ViblivionQA\dumps` is a junction to it.
- A play session moves its dump into `<session>\crash\` on `E:` with a rename. Windows refuses that across drives
  (`WinError 17`). The code caught the error and left an empty `crash` folder behind.
- Windows keeps only 100 dumps there and deletes the oldest. The folder was full.
- [G-198](../G-198/README.md) was written up as "no dump" for that reason. Six more sessions of 2026-12-24 crashed while
  quitting ([G-154](../G-154/README.md)), and their career record only said "stopped".
- **Fix:** `keep_dump` moves the dump and its numbered second copies into the session, or to
  `<dumps>\kept\<session>\` where that is on another drive. Windows does not count that folder.
  `<session>\crash\where.txt` names the place.
- No dump of these seven sessions was lost. They are in `F:\ViblivionQA\dumps\kept\<session>\` now.

## 3. Dumps of `run-viblivion` and sweeps were only linked

- **Fix:** they are kept in the same way, under `<dumps>\kept\vib_run_<id>\`, with
  `artifacts\vib_run_<id>\crash\where.txt` as the pointer.
- A dump is about 1 GB. Of a crash at the same place in the same build, five are kept. Further ones stay in the rotating
  folder and are still linked.

## 4. Dumps nobody asked for were not listed

- The user asked "any other dumps we missed?". 75 dumps (305 GB) lay in the folder and `vibqa crashes` did not show them.
  It read one database, and its games were not the only ones.
- 64 are from the static audit (own root and database: `D:\StaticAudit\vibqa`). Its 67 crashed runs are repros
  made on purpose for [G-184](../G-184/README.md) to [G-193](../G-193/README.md).
- Six are from games started directly in a sandbox (`g197_repro_smoke`, `repro_wave2_verify`, `w2`), all with
  test builds of the user's other session, linked minutes before.
- Five are cut off and cannot be read. They were written at the times of static audit runs.
- **Fix:** every dump in the folder is listed. One that no run or session names shows the place it was started from.
- Not found: the dumps of four static audit crashes of 2026-12-23, 13:29 to 13:34. Windows logged them.

## Finding a crash

`vibqa crashes` lists the newest first: when, which run or session, build, place (`Oblivion64.exe+0x6b1bc`), the issue
whose page names that place, in play or on quit, and the dump. `--limit N` shows more, `--json` prints all.

- The place is read from the dump's head and also written to the result (`crash_at`), so it survives the dump.
- A career's record has a `crash` entry with the code, the place, in play or on quit, and the dump.
- For the call stack: `tools/symbolize_dmp.py <dump> <pdb>`.

## Crash test (2026-12-24, build 359)

A thread was started at address 0 inside the running game, which is a real access violation. All three were started from
Git Bash.

| Test | Before or after | Dump | `where.txt` | In `vibqa crashes` |
|---|---|---|---|---|
| Play session `crash_lab_1` | before the fix of 1 | none | none | `[none]` |
| Play session `crash_lab_2` | after | `kept\crash_lab_2\Oblivion64.exe.12292.dmp` | yes | `0x0`, in play, kept |
| `run-viblivion s_look_around --shim` (own scratch root) | after | `kept\vib_run_1\Oblivion64.exe.13712.dmp` | yes | `0x0`, kept |

Sweeps start their games through the same function as `run-viblivion`. No sweep was crashed on purpose.

Tests: `tests/test_crash_dumps.py`, `tests/test_crashes.py`, `tests/test_play_crash_dump.py`, `tests/test_play_career.py`.

## Limits

- Servers, workers and sessions that were already running use the old code until they are started again.
- Retail (`Oblivion.exe`) has no dump folder configured on this host.
