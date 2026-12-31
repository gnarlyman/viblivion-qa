**Harness / QA Issue.** No game bug.

At 14:13 MST on 2026-12-31 session `batch1_neutral_203` (Veyra) ended normally at 900 turns. Its game (PID 29364, build 411, up 2 h 07 min) was healthy. The next session (`batch1_neutral_204`) did not take it over. It ended that game and started a new one on build **408**, which is older and lacks the fixes of 409-413 (G-220 among them).

**Cause:** `cli.resolve_on_stop_career_build_id`. The supervisor, started on 2026-12-29, still passes `--build-id 408`. A parked game was kept only if its build was exactly `on_game_stop_build_id`. That was 411 when the game started, and 413 since 19:29 UTC. So the function fell back to 408, and `running.differs` replaced the game.

**Reach:** every parked game whose build is newer than the one its supervisor names, as soon as another build is certified. `batch1_knight` and `vanilla_new_knight` are safe: their supervisors were started with `--build-id 410`.

**Fix:** a parked game on a build newer than the one asked for keeps it.
