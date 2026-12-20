# G-154: Crash 0xC0000005 on load and quit (candidate)

_Numbered G-137 locally until 2026-12-19; renumbered on merge because main already used G-137._

_May be the same crash as [G-137](../G-137/README.md) (quitting while Rest/Wait counts hours)._

**Classification:** Candidate Game Issue (`viblivion`) or QA Shim (`vib_sdl2_shim`). Unverified.
**Found:** 2026-12-18 by the read-only audit of the AI-play save tree (5,746 nodes, build 135 `main-5a9f1a0-play`).
**Status:** Candidate. No crash dump exists, and Retail has not been compared.

## Evidence

The audit found 7 of 667 sessions with a recorded exit code of `3221225477` (`0xC0000005`, access violation). All 7 are from 2026-12-16 UTC, alongside 307 clean exits that day; none have happened since. Host load was normal (0-7 games running), and the crashes span three shim versions.

**On load (1).** `L5_terra_100` loaded node `L5_terra_92_t02248`:
- `result.json`: `stop_reason: game_exited`, `detail: exit code 3221225477 before obs 0` (checked).
- `Harness.log` ends at `102.067 in world` / `player at 395 260 -0 (cell 0,0)` (checked): the game crashed right after the load completed.
- The same node loaded fine in `L5_terra_99` and `L5_terra_102`, so the save is not corrupt.

**On quit (6).** `20261216_033953_7a20`, `20261216_071458_2ed5`, `L5_terra_41`, `L5_terra_89`, `MG_wait_02`, `L5_terra_01`:
- Each exited `3221225477` 10-24 s into the quit.
- Five also logged `clean_exit: true`. `L5_terra_01` was killed after 30 s.
- Most `vib_stdout.log` files end at the `RenameGameHook: .\Saves\quicksave.ess -> ...bak` lines.

`E:\ViblivionQA\dumps` holds no dump from those times, and the sandboxes were deleted.

## Dump setup (checked 2026-12-18)

WER LocalDumps is on for `Oblivion64.exe`: `DumpFolder E:\ViblivionQA\dumps`, `DumpType 2` (full) and `DumpCount 10`. WER replaces the oldest dump once there are 10, which is why the 12/16 crashes have none.

The folder now holds 10 dumps from 12/16 9:19 PM to 12/17 9:32 PM local, 0.7-0.96 GB each. Their PIDs match no play session manifest, so they most likely come from sweeps or scenario runs. They have not been examined yet.

E: has 44 GB free. On 2026-12-18 `DumpCount` was raised from 10 to 100 at the user's request. At about 0.8 GB per dump, 100 dumps would take about 80 GB, more than is free, so watch the disk.

Since 2026-12-18 a play session moves its game's dump into `<session>/crash/` on a crash exit, and records it as `crash_dump` in the game stop info (`test_play_crash_dump.py`). Rotation can no longer lose it.

## What would confirm it

1. Keep crash dumps on and inspect the next occurrence.
2. Reload `L5_terra_92_t02248` and quit about 20 times, with and without `--shim`.
3. Run the same quit loop on Retail `Oblivion.exe`. Vanilla Oblivion is known to crash on exit sometimes, so a Retail match would make the quit crashes a non-issue.

The audit scripts and outputs are in the session scratchpad (`save_audit/crashes.json`). Load records missing for crashes are tracked separately in [AI-253](../AI-253/README.md).

## Dumps captured 2026-12-19 (build 135 `main-5a9f1a0-play`)

On 2026-12-19, nine play sessions wrote a crash dump to `<session>/crash/` within about 3 s of the game being shut down (session stop, stall or driver failure; never mid-play). All are `0xC0000005`.

| Crash site (RVA) | Count | Sessions | Source |
|---|---|---|---|
| `Oblivion64+0x6aecc` | 8 | `20261219_005800_409d`, `012106_c8ca`, `021940_8ecc`, `033035_8819`, `033035_d0b3`, `062656_cc91`, `080919_b9ab`, `095342_6fd9` | `NiSmartPointer.h:37` (NiPointer release, `mov rcx,[rcx]` on a freed object) |
| `Oblivion64+0x2518bd` | 1 | `20261219_071205_f6db` | `FaderManager.cpp:201`: this is [G-137](../G-137/README.md) (fix in fork PR #23) |

Stack of the `0x6aecc` crash (`20261219_095342_6fd9`, `Oblivion64.exe.26528.dmp`; lines resolved with dbghelp against the build PDB):

```
00 Oblivion64+0x6aecc   NiSmartPointer.h:37            NiPointer<T> release (object already freed)
01 Oblivion64+0x7e22f2  (no public symbol)             compiler-generated dynamic atexit destructor of a global NiPointer
02 Oblivion64+0x80bd96  ucrt onexit.cpp:204
04 Oblivion64+0x80be71  ucrt onexit.cpp:160
05 Oblivion64+0x80af0a  ucrt exit.cpp:230
07 Oblivion64+0x80b007  ucrt exit.cpp:199
08 Oblivion64+0x7e3044  exe_common.inl:295             main returned, CRT runs static destructors
```

**Reading:** after `WinMain` returns, the CRT destroys a global `NiPointer<...>` whose object has already been freed during engine teardown (static-destruction order). This is a quit-time crash, the same class as G-137. Players see a crash (WER) on exit; it does not affect play.

**Next:** name the global (resolve frame 01's private symbol, e.g. `ln` with a PDB-loaded cdb session or a `SymEnumSymbols` scan near RVA `0x7e22f2`), and compare quitting on Retail `Oblivion.exe` (vanilla is known to crash on exit sometimes).
## More cases

- **2026-12-20 06:24 UTC, build 323 (main + PR #115).** DeepSeek `20261219_230557_75bb` exited `3221225477` before obs 1817, right after `activate` on load door `00007DE0` ("Door to The West Weald") in Skingrad (cell `0x0000A7E7`). This one was a door transition, not a load or a quit. Game pid 15568 left no dump in `E:\ViblivionQA\dumps` (the newest is from 19:57 local).