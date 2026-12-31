**Harness / QA Issue.** Not a game bug: build 410 did nothing wrong.

## What happened
2026-12-31 08:26:08 MST: the game of `batch1_knight` (PID 27736, build 410, 9.7 hours old) ended during a door change. Exit code 143, no crash report, no entry in the Windows log, and an orderly `exit:` line in `shim.log`. The career went on by itself at 08:27 from `batch1_knight_194_t08398` (PID 23136, build 410).

## Cause
`claude-lead`'s own command. A measuring script ran under Git Bash's `timeout 200`, begun 08:22:48, and reached its limit at 08:26:08. 143 is 128 + 15, the signal `timeout` sends.

Git Bash ends a command together with its "descendants", and finds those by parent number only. The session that had started the game was long gone, so Windows was free to give its number to a new process. The likely course: a helper of the script had that number, so the game looked like its child. The number itself was not recorded, so this last step is inferred.

## Who is at risk
Every game whose starting session has ended: all five on build 408 (parents 28760, 20476, 18244, 33348, 16144, all gone). Any agent's `timeout`, or a cut-off command in Git Bash, can hit one. `taskkill /T` also goes by parent numbers.

## Done
`claude-lead`'s scripts now use a time limit that ends only its own processes, through a Windows job. Tested: exit codes pass through, a cut-off command takes its own child with it, the games stay.

## Open
- The harness could start games under a parent that lives as long as they do (the career supervisor), so that the number stays taken.
- A game that ends with 143 (or 137) should be reported as "ended by a tool", not as an engine quit.

## Fix (PR #374, `67f5061d`)

- **Creation-time-verified Win32 tree termination (`src/vibqa/runners/common.py`, `tools/duel_survival.py`):** Removed all `taskkill /T` calls (`git grep taskkill -- src/ tools/` -> `0` matches). Replaced with Toolhelp32 BFS that only descends into children with `child_born >= parent_born`, re-verifies creation FILETIME on each opened `HANDLE` before `TerminateProcess`, and supports `running.Attached` objects without `.kill()`.
- **Child-inherited starter-PID reservation (`src/vibqa/procinfo.py`, `src/vibqa/play/session.py`, `src/vibqa/rt_play/runner.py`):** Added `pin_own_pid_in_child()`, passing one inheritable read-only `PROCESS_QUERY_LIMITED_INFORMATION` handle of the starter session into newly launched child game processes. Keeps the exited starter PID reserved in Windows `PspCidTable` until `Oblivion64.exe` exits while `probe_process` still reports `"dead"`.
- **External tool exit classification (`src/vibqa/crash_dumps.py`, `src/vibqa/play/running.py`, `src/vibqa/play/session.py`, `src/vibqa/rt_play/{runner,watchdog}.py`, `src/vibqa/web/build_stability.py`, `src/vibqa/web/static/views/ai_words.js`):** Exit codes `137`/`143` now classify as `ended_by_tool` (`"Ended by a tool"`), suppress false `QaWatchdog` crash incidents when no new WER dump exists, and count as `kind="forced"` with `0` crashes in `build_stability` (covering both `batch1_knight_194` and future runs).
- **Verified:** `ruff check --no-cache` clean; `138/138` targeted `pytest` tests passed (including `tests/test_h527_process_safety.py`); isolated Playwright UI check (`tools/ui_check.py`) passed with `0` errors across `overview`, `ai`, and `ai?s=batch1_knight_194`.

## Remaining Operational Caveat
The five Build `#408` games already running (`19352`, `25408`, `33584`, `23576`, `19716`) were started before PR `#374`, so their original parent PIDs are not pinned. Keep the host rule intact until those processes exit: never run Git Bash `timeout`/`kill` or `taskkill /T` on this host.
