# H-531 · rt-play stop-and-go walk stalls & zero-overhead WebUI decision stats

## Classification
**Harness / QA Issue (`H-*`)** — pure Python (`viblivion-qa`) hot-path latency + decision-loop continuity + WebUI polling contention + decision telemetry. No `viblivion` game changes and no `VIBQA_PDB_RVAS` / `vib_sdl2_shim.cpp` changes required (zero game restarts via live session handover).

## Empirical Ground Truth (`vanilla_new_knight_029`, Mograsha, `1440x1080` streamed + live 6-career fleet)
In `shim.log`, C++ `TurnWriteObs` takes **`1.23 ms` avg (`3.32 ms` max)**. **99% of `gap_frames` is Python-side latency** colliding with `vib_shim`'s `kFlowGrace = 6` (`100 ms`) carried-key drop cliff (`tools/vib_shim/vib_sdl2_shim.cpp:4351, 7034`).

### Ranked Bottlenecks
1. **`[430–843 ms/step = 27–51 gap_frames]` `wayside.spot` -> `loot.places` leveled-container scan bomb** (`src/vibqa/play/wayside.py:114-125`, `src/vibqa/play/loot.py:157-172, 837-911`):
   - `wayside.spot` calls `loot.places(session, obs=obs, reach=500.0)` **before** filtering `tried`, 3D distance, or `abs(dz) <= loot.FLOOR (100.0)`.
   - On spiral ramps (`The Fury Spike`, `Sigillum Sanguis`) and multi-floor dungeons, unlooted 1,522–1,721-item containers (`"The Punished"`, `"Fleshy Pod"`, `"Coffin"`) remain within 500 XY units across `dz = +-338..964`. When `gold >= 1000` and spare carry `< 20`, `wanted()` runs `InventoryModel.view` + `_is_book` (7,058-record linear `.casefold()` scan) across 1,522–1,721 items (**`584.5 ms`** benchmarked) every 10-frame (`167 ms`) walk step, never marking `tried`.
   - Controlled walk duty cycle collapsed to **29.3%** (`walk_gap_p50 = 27.0` frames = `450 ms`, `p90 = 33.0`, `max = 326`).
2. **`[62–115 ms spikes at 1440x1080 + 100% shot resonance + 46 SHM resets]` `TurnVideo.capture` & `LiveVideoTap`** (`src/vibqa/play/ipc/video.py:34-55`, `src/vibqa/rt_play/shm_bridge.py:553-625`, `src/vibqa/play/session.py:2796`):
   - Because #1 kept each step `>= 0.5 s` (`FLOW_SHOT_S`), `shot=True` fired on **100% of tower walk steps**.
   - `poll_jpeg(quality=92, max_model_height=0)` swizzles/encodes `1388x1041` synchronously on the main step thread and **blocks on `self.pending.result()`** (`~90–98 ms` WebP encode).
   - `LiveVideoTap.keep_alive` wrote `WANT_MAX_HEIGHT = 480` whenever `cur_until <= now`, fighting Twitch/WebUI `Streamer` (`1080`) for **46 Vulkan SHM teardowns/reallocations**.
3. **`[1,950–9,300 ms = 118–559 gap_frames]` 11x unshared `save.ess` re-parse in `TS_FLOW` checkpoints** (`src/vibqa/play/session.py:2106-2145`).
4. **`[750–2,300 ms between turns + >100 ms NTFS step stalls + 596 MB turns.jsonl]`** (`src/vibqa/play/session.py:1099-1172, 2766-2788, 5531, 5601`, `src/vibqa/play/soak/chapters.py:143`):
   - `_model_obs` runs `tracker.view` (`~300 ms`) then `_status()` invalidates `_goals_shown` and re-runs `tracker.status` (`~300 ms`) on the same turn.
   - `_status()` runs at `4 Hz` during `_in_skill` using `store.replace_retry` (sleeps `5..50 ms` up to `2s` on Windows NTFS `PermissionError`), tripping `kFlowGrace = 6`.
   - `execute()` duplicates full `possessions` + `active_quests` in both `before` and `after` (`~65 KB`/step) with no byte cap in `ChapterWriter` (`596 MB` `turns.jsonl` in `batch1_knight_197`).
5. **`[3,000–17,000 ms THINK pauses]` Stacked-floor `Sigillum Sanguis` decision loop & CLI queueing** (`src/vibqa/rt_play/broker.py:39`, `src/vibqa/rt_play/pilot.py`, `src/vibqa/play/companions.py:210`, `src/vibqa/play/situation_v1/{runner,reflex}.py`).
6. **WebUI polling contention** (`src/vibqa/web/ai.py`, `src/vibqa/play/store.py:482-507`, `src/vibqa/rt_play/{ledger,doings}.py`, `src/vibqa/web/ai_soak.py`):
   - `GET /api/ai/sessions/{sid}` (`4 Hz`) busts ETag every `1.5s` via `_window`, parses `1 MB` of `turns.tail.jsonl` twice, and replays `SituationTracker`.
   - `store.tail_events` has an exponential full-file scan bug on `events.jsonl` when `out` is empty.
   - `/api/ai/usage` (`1 Hz`) linearly scans all ledger rows and cold-reads all historical `events.jsonl`.

## Shared `decision-stats/1` Contract (Zero-Overhead In-Memory Collector)
Module: `src/vibqa/play/decision_stats.py` -> `session.decision_stats` (duck-typed via `getattr(session, "decision_stats", None)` so PRs merge in any order).

### Collector Methods
- `on_step(*, phase, actor, kind, total_frames, gap_frames, settle_frames, had_carry, step_wall_ms, obs_build_ms=0.0, shot_ms=0.0, log_io_ms=0.0) -> None`
  - Shim formula: `total_frames = obs["frames_run"]` already includes `gap_frames`; `controlled_frames = max(0, total_frames - gap_frames)`; `carry_dropped = had_carry and gap_frames >= 6`.
- `on_decision(*, turn, layer, model, action, why, latency_ms, gap_frames=0, sure=None, tokens_in=0, tokens_out=0, cost_usd=0.0, plan_open=0, plan_total=0, goal="", intent="") -> None`
- `on_decision_outcome(*, turn, outcome, frames_run) -> None`
- `on_planner_event(*, event, epoch, reason="", model="", latency_ms=0.0, queue_wait_ms=0.0, tokens_in=0, tokens_out=0, cost_usd=0.0, error="") -> None` (`event` in `{"request", "done", "invalidate", "timeout"}`)
- `on_stand_by(*, stood_s, why="stood_by") -> None`
- `card_summary() -> dict` -> piggybacked onto `status["decision_health"]` (`<= 1 Hz`):
  `{health, active_layer, active_mind, intent, goal, plan_open, plan_total, planner_inflight, duty_cycle_60s_pct, gap_60s_pct, step_cadence_ms, last_dec_ms, think_60s_pct, carry_drops_60s}`
- `snapshot() -> dict` -> flushed non-blockingly (`<= 1 Hz` on decision boundaries + session end) to `<session_dir>/decision_stats.json`:
  `{schema: "decision-stats/1", updated_at, decision_mode, live, window_60s: {span_s, loop, layers}, session: {span_s, loop, layers}, recent_decisions}`
  - `live`: `{health, active_layer, active_mind, planner_model, intent, goal, errand, plan_epoch, plan_open, plan_total, planner_inflight, planner_wait_ms, planner_trigger, last_dec_ms, last_sure}`
  - `loop`: `{steps, controlled_frames, gap_frames, settle_frames, total_frames, duty_cycle_pct, gap_pct, cadence_p50_ms, cadence_p95_ms, step_overhead_p50_ms, step_overhead_p95_ms, obs_build_p50_ms, obs_build_p95_ms, shot_p50_ms, shot_p95_ms, log_io_p50_ms, log_io_p95_ms, carry_steps, carry_drops, carry_continuity_pct, think_frames, stand_by_s, think_pause_pct}`
  - `layers`: `{planner: {model, calls, errors, timeouts, invalidations, latency_p50_ms, latency_p95_ms, queue_wait_p50_ms, tokens_in, tokens_out, cost_usd, triggers}, arbiter_situation: {total, plan_hits, llm_calls, arbiter_preempts, plan_hit_rate_pct, llm_wait_p50_ms, llm_wait_p95_ms, sure_p50, tokens_in, cost_usd, overtaken}, overrides: {reflex_slices, onward_steps, skill_steps, vision_replans, fallbacks}}`
  - `recent_decisions[]`: `{turn, at, t_ms, why, layer, model, latency_ms, gap_frames, carry_dropped, sure, action, action_label, outcome, frames_run}`

## Disjoint 3-Team Ownership Matrix (Zero Conflicts; Never Touch `checkpoints._CHECKED_BY` or `vib_shim`)
| Team / Slot | `write_scope` |
| :--- | :--- |
| **Team 1 (`@agy-lead`, `qa-codex-scen`, Carbon High)** | `src/vibqa/play/decision_stats.py`, `src/vibqa/play/wayside.py`, `src/vibqa/play/loot.py`, `src/vibqa/play/ipc/video.py`, `src/vibqa/rt_play/shm_bridge.py`, `src/vibqa/play/session.py`, `src/vibqa/play/soak/chapters.py`, `src/vibqa/rt_play/broker.py`, `tests/test_decision_stats.py`, `tests/test_play_wayside_perf.py` |
| **Team 3 (`@codex-lead`, `qa-codex-1`)** | `src/vibqa/web/ai.py`, `src/vibqa/play/store.py`, `src/vibqa/play/situation_v1/watch.py`, `src/vibqa/rt_play/ledger.py`, `src/vibqa/rt_play/doings.py`, `src/vibqa/web/ai_soak.py`, `tests/test_web_ai_perf.py` |
| **Team 2 (`@claude-lead`, `qa-claude-1`)** | `src/vibqa/rt_play/pilot.py`, `src/vibqa/play/situation_v1/runner.py`, `src/vibqa/play/situation_v1/reflex.py`, `src/vibqa/play/companions.py`, `src/vibqa/web/static/views/ai_decisions.js`, `src/vibqa/web/static/views/ai.js`, `src/vibqa/web/static/views/ai_panels.js`, `src/vibqa/web/static/views/ai_watch.js`, `src/vibqa/web/static/styles.css` |
