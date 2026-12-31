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

## Resolution & Live Verification (`2026-12-31T19:01Z`, `fca0946b`)

All four `H-531` PRs merged cleanly to `gnarlyman/viblivion-qa:main` with **0 changes** to `tools/vib_shim/**` or `checkpoints._CHECKED_BY`:
- **PR `#390`** (`e4063161`, Codex): bounded `4 Hz` WebUI polling (`304` in `4.61 ms` live on `:8770`), O(1) incremental `ledger`/`doings`, `reverse_lines` tailing, `decision_stats`/`decision_health` API + pre-handover fallback synthesizer.
- **PR `#391`** (`1c4ed259`, Claude): lookahead plan ordering when `onward` begins last step (targeting the `8.4%` fleet standing-still time), `quest_log` + `snapshot`/`holdings` change-gated caching, unreachable cross-floor `companion_attacked` walk guard, and `session.decision_stats` hooks.
- **PR `#392`** (`15559ffe`, Claude): per-card decision telemetry strip, watch-page header strip, and `Decision & Loop Telemetry` panel (`Decisions` tab).
- **PR `#393`** (`fca0946b`, Antigravity / Carbon): `DecisionStatsCollector` (`0.99 us/step`), `wayside`/`loot` geometric pre-filter + O(1) `_is_book` + `_can_hold_cache` (`581.57 ms -> 7.0 us` on `dz > 100`, `1.07 ms` warm), non-blocking `TurnVideo.capture` + `8.11 ms` `Image.frombuffer` + `1080p` Twitch SHM protection, `with shared_seed(earned):` checkpoint fast-path, `tracker` dedupe, non-blocking `publish_snapshot`, `128 MB` `ChapterWriter` rotation, and `max_cli_workers = 6`.

### Verification
- `ruff check src tests`: passed (`All checks passed!`)
- Integrated `pytest -q` (9 `H-531` test suites): `422 passed in 16.43s`
- `vibqa play replay-gate`: `Replay 32/32 cases, 4/4 controls, 0.292s`
- Live `:8770` WebUI rolled onto `E:\ViblivionQA\runtime\web-fca0946b` (`chat_service` `PID 28780` and `vibqa.live.twitch` `PID 27384` untouched)
- Zero-downtime handover across all 6 soak careers (`PIDs 9400, 19352, 20232, 23576, 25408, 33584` all kept alive — **0 engine restarts**)
- Playwright `tools/ui_check.py` on live `:8770` (`ai`, `ai?all=1`, `ai?s=vanilla_new_knight_031`, `ai?s=vanilla_new_evil_045`, `settings`): `0` console/page errors (`E:\ViblivionQA\reviews\h531-live-8770\ui_report.json`)
- Twitch (`PID 27384`): `87.7 min` uptime, `157,859` frames sent, **`0` dropped frames**, `30.0 fps`, `p95 = 9.69 ms` (`mux_queue_depth = 0`)

### Post-Handover Live Telemetry (`decision-stats/1`)
- **Mograsha (`vanilla_new_knight_031`, The Chaos Stronghold / Sigillum Sanguis):** Carry continuity **`99%` (`4/267` dropped)**, decision `gap_frames` **`2–4`** (was `27–51`), `Observation` **`0 ms / 0 ms`** (was `584 ms`), `Picture` **`0 ms / 14 ms`** (was `98 ms`), `Overhead` **`16 ms / 31 ms`**, `Duty cycle` **`74%`** (`87.3%` excl. think pauses; was `29.3%`), `1.25` avg non-think gap frames/step.
- **Elara (`batch1_good_203`):** Carry **`99.1%` (`3/317` dropped)**, `Observation` **`0 ms`**, `Duty` **`77–80%`**, `Think` **`1.5%`**.
- **Urzara (`batch1_knight_198`):** Carry **`97.8%` (`1/45` dropped)**, `ex_think` duty **`92.6%`**.

### Follow-Up Items Exposed by New Telemetry (Out of Scope for `H-531` Closeout)
1. `vanilla_new_evil_045` (Bravil escorting `Kud-Ei`): `obs_p95 = 455.6 ms`, `carry_drops = 28/112` (`54.6%` duty) — separate `obs_build` hotspot to profile.
2. `batch1_knight_198`: `obs_p95 = 262.4 ms`, `think_pause_pct = 50.1%` driven by `gpt-6.3-astra` `~9.4 s` planner latency.
3. Minor UI quirk observed in Playwright capture: switching directly from `#ai?s=vanilla_new_knight_031` to `#ai?s=vanilla_new_evil_045` and clicking `Decisions` highlighted the tab without opening the drawer on `ui_decisions_vanilla_new_evil_045.png` (worked cleanly on `vanilla_new_knight_031`).
4. Note: Veyrala's black subtitle text visible in `ui_decisions_vanilla_new_evil_045.png` is `G-219`, already fixed & certified in Build `#411` (`vanilla_new_evil` still runs Build `#408` to avoid restarting live engines).

## 2026-12-31: measured again with #397 (12:52)
Share of frames without orders in which no thinking was going on either:

| session | before #397 | with #397 |
|---|---|---|
| good_204 / good_205 | 25.4 % | 21.5 % |
| good_203 | 9.2 % | |
| good_040 | | 11.1 % |
| good_041 | | 7.2 % |

Frames with orders: 67.8 % (good_205) and 73.0 % (good_041). The spread between sessions is larger than the gain, so #397 alone is not shown to help. Open outliers: evil_045 step 4473 (24 s), neutral_203 step 2232 (`menu_select`, 25 s), footing searches of 5–7 s in the harbour.
