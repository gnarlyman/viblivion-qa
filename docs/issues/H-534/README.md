**Harness / QA Issue** (career supervisor + release file). Not a game issue.

**Seen:** `vanilla_new_good`, 2027-01-01 01:41-01:43. Session 050 ended normally (`max_turns`) and parked its game (pid 3468, build 415, up 10.5 h). Session 051 was started with `--build-id 417`. The parked game was told to quit (`stop` written 01:43:28, `shim_exit.json` reason `stop_file`) and a new one was started on 417 at 01:44:08. No progress was lost, but the long-running game was.

**Cause:** `certified_build.json` has `defer_while_game_running: true`, `build_id: 417`, `on_game_stop_build_id: 417`. Only supervisors started after a73645a8 (#328, 2026-12-30 21:23) know the deferral. Older ones use `cert["build_id"]` at once. A supervisor keeps the code it was started with.

| career | supervisor started | knows the deferral |
| :-- | :-- | :-- |
| batch1_good | 12-29 18:25 | **no** |
| vanilla_new_evil | 12-30 16:36 | **no** |
| vanilla_new_good | 12-30 16:36 | **no** (already rolled) |
| batch1_knight | 12-30 22:40 | yes |
| vanilla_new_knight | 12-31 10:12 | yes |
| batch1_neutral | 12-31 14:22 | yes |

(Checked against `career.py` at the main commit of each start time.)

**Way out without touching a game:** keep `build_id: 415` with `on_game_stop_build_id: 417` while games on 415 run. Old supervisors then name 415, and `cli.resolve_on_stop_career_build_id` already moves the session to 417 when no game is parked.

**2027-01-01, checked live:** at the session changes of `batch1_good` (process 1748) and `vanilla_new_evil` (process 21200) the running game was kept on build 415. The workaround holds.
