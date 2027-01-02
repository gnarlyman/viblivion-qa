# rt-play fluidity: zero-gap shim flow, non-blocking thinking/planning/checkpoints, multi-door chaining & combat-safe smooth turning

- **Domain**: Harness / QA Issue (`viblivion-qa`) — strictly no `viblivion` engine changes.
- **Status**: Open — root-cause audit complete; implementation & cross-team review underway.
- **Related**: `H-531` (prior stop-and-go walk stalls & WebUI decision stats), `AI-400` (`open_book` 3-frame flick invariant), `AI-1263` (`swings.py` blade trap window invariant).

## Forensic Baseline (All 6 Live `rt-play` Careers)

All 6 active careers (`gemini-decision-2` + `gpt-6.3-astra`) are currently in `"health": "bad"`:

| Career / Character | Place | `active_ctrl` Duty % | `gap_pct` | `carry_drops/min` | `total_stood_by_s` |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `vanilla_new_knight_065` (**Mograsha**) | Sundercliff Watch/Village/Forge/Commune | 31.6%–66.8% (21.6% cave window) | 33.2%–68.4% | 6–20 | 422s |
| `batch1_good_232` (**Elara**) | Cann Amphitheater / Great Hall | bad | high | 6–20 | 533s |
| `vanilla_new_evil_121` (**Veyrala**) | Near Belletor's Folly | bad | high | 6–20 | 9.13s ext. stall |
| `batch1_knight_236` (**Urzara**) | Near Fort Irony | bad | high | 6–20 | 823s |
| `batch1_neutral_231` (**Veyra**) | Nenyond Twyll Riellesel | bad | high | 6–20 | 7.00s ext. stall |
| `vanilla_new_good_067` (**Brienne**) | Umbacano Manor | bad | high | 6–20 | 784s |

## 6 Root Causes

1. **Shim `kFlowGrace = 6` (100 ms) carry-drop cliff + 5 ms disk-polling IPC (`tools/vib_shim/vib_sdl2_shim.cpp`, `src/vibqa/play/session.py`)**: NTFS file-polling (`time.sleep(0.005)`) creates `25–51 ms` p50 step gaps (`1.5–3` uncontrolled frames on every 10-frame step), and any gap `>= 100 ms` calls `TurnDropCarry()`.
2. **Synchronous `turns.jsonl` serialization, double `_model_obs`, `goal_board` thrashing & 3x `parse_ess` checkpoints (`session.py`, `checkpoints.py`, `probe_saves.py`, `goal_board.py`)**: `self.guide` is always active in `own_life`, disabling `_model_obs` preview reuse and forcing unthrottled `status.json` writes; checkpoints parse `.ess` 3x and hash 4x (`1.8–4.7s` stalls).
3. **Synchronous nav/terrain stalls & redundant per-door `survey` (`nav/plan.py`, `nav/near.py`, `ground.py`, `edges.py`, `onward.py`)**: `Atlas.reach` keys cache by 1-unit `pos`; `near._on_land` calls uncached `footing.floors(..., keep=False)`; `Ground._way` allows `40,000` expansions (`7–9s` spikes); `onward._goes_on` emits a redundant `survey` turn after `refresh_survey` already ran.
4. **Planner zombies & `_live_on` / `_stand_by` freezes (`rt_play/pilot.py`, `brain/planner.py`, `codex_driver.py`)**: `AsyncPlanner.invalidate()` never cancels the running `codex.exe` subprocess (causing `40–76s` `planner_wait_ms` zombie queues); `pilot._waits()` leaks `stand_by` after `_patience == 0`; `_stance()` stops `W + LShift` during every ~180 ms `DecisionMind` call.
5. **1-frame `100 counts/frame` (`11.46 deg` = `687.5 deg/s`) camera snap judder & `+12/-42/+40/-35` heading oscillation (`nav/motor.py`, `nav/walker.py`, `duel.py`)**: `mouse_lines` puts 100% of `dx <= 100` on frame 0 and `0` on frames 1..9; `edge_aim` contracts near waypoints and pops discontinuously at gain `1.0`.
6. **Observability gap (`decision_stats.py`, `ai_decisions.js`)**: No `fluidity` telemetry for zero-gap steps, smooth-turn continuity, turn rate °/s, heading oscillation, or moving-think glide.

## Design Plan & 7 Smooth-Turning Invariants

- **Layer A**: Win32 Named Events (`Local\vibqa_turn_<pid>_obs`/`_act`) + inline wait (`VIBQA_FLOW_INLINE_MS=8`) + configurable `g_flowGraceFrames=24` (`400 ms`, immediate drop on menu/load).
- **Layer B**: Off-thread `turns.jsonl` writer in flow mode (exact JSON schema preserved); single-pass `.ess` checkpoint + `ROUTINE_SAVE_MIN_S=45.0`; `own_life` `_model_obs` preview reuse; `goal_board` stable basis.
- **Layer C**: `Atlas.reach` component cache; regional cached `footing` in `near._on_land`; bounded `Ground._way`; `ground_map` reuse in `edges._map`; `onward` multi-door chaining skipping redundant `survey`.
- **Layer D**: Safe `glide=True` forward continuation in `_live_on` (`DecisionMind`, capped 300 ms, hostile/hazard-safe); cancellable `AsyncPlanner` subprocesses + `poll()` telemetry settle; `PLAN_REST_S=1.5s`; fix `_waits()` leak.
- **Layer E (7 Invariants — Zero Regressions)**: Never alter `MAX_COUNTS_PER_FRAME=100`, `compile_action("look")`, `open_book` (`AI-400`), or `mouse_lines()` globally; exact integer count sum (`lava.facing` exact); keep forward `walk_step` at `10` frames (`AI-1263` `swings.py`); spread walk `(dx, dy)` across all `frames` (`ease=0.0`) and in-place turns (`>45 deg`) with raised-cosine `ease=0.6`; multi-segment carrot + damped pursuit in `Walker`; spread `duel.py` across `TICK=4` without elongating `tick`.
- **Layer F**: Top-level `snap["fluidity"]` in `decision-stats/1` (preserving exact key sets on existing dicts) + `Fluidity & Turning` sub-part in `ai_decisions.js`.

## Resolution (#578, `2a554595`)
- Shim (`tools/vib_shim/vib_sdl2_shim.cpp`, rebuilt to `tools/vib_shim/out/vib_sdl2_shim.dll`, `411,648 B`, `845` exports): Win32 auto-reset Named Events (`_obs`/`_act`), `6 ms` inline turnaround (`<= 2 ms` at `pace > 1`), safe default `grace=6` + per-step `grace N`, exact `g_turnCarriedFwdFrames` + `deduct_carry 1`, tightened `safeCarry`, `TurnAdopt` reset, and stack-local `shotPath` copy.
- Harness/nav/rt-play: typed x64 Win32 `kernel32` bindings, bounded off-thread `turns` writer, `own_life` preview reuse, `60 s` routine save floor, `Ground._way` `.tolist()` + `WAYS_KEPT=128` + `Ground._on_land_floors` + `Atlas._reach` `KEPT=64`, `onward` survey reuse (`plan["foot"]["outside"]`), `edges.mind` indentation fix, dataclass `FlowTurnFile`, smooth turning (`<20°` 10f, `20–45°` `<=4f`, `>45°` eased in place; `duel` `TICK=4` untouched), `blades_about()` grace/glide guard, cancellable `PlanJob`, residual-tracked `glide`, `FluidDecisionStatsCollector`, and `ai_decisions.js` `Fluidity & turning` panel.
- Verification: `@claude-lead` full suite on `13503d44` (`9,261 passed`, only 2 known worktree-only `test_runners` failures, replay `32/32 + 4/4`, `ruff` clean); `checkpoints` hash unchanged (`01bae340ba8e`); `lab_h541_vahtacen_2` (`batch1_neutral_231_t10289`) crossed Vahtacen blades at `538.0/538.0` HP (`duty=75.2%`, `carry_continuity=98.6%`, `log_io_p50=0.4 ms`, `step_overhead_p95=25.2 ms`, `max_frame_step_p95=5.6°/f`); Playwright `ui_check.py` 6 routes + Decisions `Fluidity & turning` panel `0` errors.
- Follow-ups noted (non-blocking): move `edges._LAST_INTERVENED_SEQ` onto `world_memory(session)` and compare `VIBQA_FLOW_INLINE_MS=0` frame-time p95/p99 during soak.
