# H-23 (`P1`): Cross-EXE Sync Dependency (`s_wave3_persuasion_alchemy_crafting`, Load-Paused Barrier Clock & Segment Alignment Plan)

| Field | Value |
|---|---|
| **ID** | `H-23` |
| **Domain** | Harness / QA |
| **Category / Title** | Cross-EXE Sync Dependency (Load-Paused Clock, `dinput8` Burst & Segment Alignment) |
| **Status** | **OPEN (`viblivion-qa` only)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Diagnosed in `s_wave3_persuasion_alchemy_crafting` (`R#745` vs `V#829`): (1) `build_shim_frame_lookup` couples Viblivion's `shim_input.txt` to Retail's `state.log`, drifting `23–35f` per `coc` (`2,586` `cell_mismatches` across `29` scenarios on `b18`); (2) `weather_sync.py:330-337` injects `fw` `15f` post-`coc` into Retail `LoadingMenu`, so `dinput8.cpp:62-70` flushes `38` queued keys on `f=6371` (`R#745` stuck in `Spells`, `0` saves); (3) tight `57–62f` Persuasion click spacing in `s_wave3_persuasion_alchemy_crafting.txt:456-476` + global ordinal `mode==1` alignment (`orchestrator.py:554`). **3-layer fix:** load-paused barrier clock (`dinput8.cpp` + `vib_sdl2_shim.cpp`), safe `weather_sync.py`, and per-cell segment alignment in `state_diff.py`

## Evidence & References

[viblivion_runner.py:434-485](../../../src/vibqa/runners/viblivion_runner.py#L434-L485), [state_diff.py:221-385](../../../src/vibqa/compare/state_diff.py#L221-L385), [dinput8.cpp:62-70](../../../tools/retail_standins/dinput8.cpp#L62-L70), [d3d9.cpp:263-279](../../../tools/retail_standins/d3d9.cpp#L263-L279), [vib_sdl2_shim.cpp:1543-1653](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1543-L1653), [weather_sync.py:330-337](../../../src/vibqa/weather_sync.py#L330-L337), [s_wave3_persuasion_alchemy_crafting.txt:456-476](../../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt#L456-L476)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- **H-23 (`P1`): Cross-EXE Sync Dependency (`s_wave3_persuasion_alchemy_crafting`, Load-Paused Barrier Clock & Segment Alignment Plan)** — **OPEN (`viblivion-qa` only)**:
  - **Root Diagnosis (`s_wave3_persuasion_alchemy_crafting` `R#745` vs `V#829`):**
    1. **Retail `state.log` coupling ([viblivion_runner.py:434-485](../../../src/vibqa/runners/viblivion_runner.py#L434-L485), [state_diff.py:221-385](../../../src/vibqa/compare/state_diff.py#L221-L385)):** `extract_shim_script_from_retail_script` derives Viblivion's `shim_input.txt` timestamps via `build_shim_frame_lookup` over Retail's `state.log`. When Retail spends `80–120` frames in `LoadingMenu` (`R#745` `coc WarehouseAI`: `120f`, `wf=5528..5648`) while Viblivion finishes in `15–27` frames (`V#829`: `27f`, `wf=5408..5435`), stripping Retail's full load span skews Viblivion if Retail stalls and accumulates `23–35` frames of drift per `coc` (`2,586` `cell_mismatches` across `29` scenarios on `b18`).
    2. **Un-gated `dinput8` dispatch during `LoadingMenu` bursts ([dinput8.cpp:62-70](../../../tools/retail_standins/dinput8.cpp#L62-L70), [weather_sync.py:330-337](../../../src/vibqa/weather_sync.py#L330-L337)):** Because `s_wave3_persuasion_alchemy_crafting.txt` had a `141`-frame gap after `coc WarehouseAI` (`< _RETAIL_LOAD_GAP_THRESHOLD = 180`), `--weather-sync` injected `fw 00038EEE 1` just `15` frames after `coc` (`f=6287..6372`) while Retail was loading; `StandinFrameCounter` kept ticking, and upon exiting `LoadingMenu` at `f=6371` `dinput8.cpp` flushed **all `38` queued keys in 1 frame**, leaving `R#745` stuck in the `Spells` menu (`f=6903..10063`, `0` saves).
    3. **Tight Persuasion spacing & global ordinal alignment ([s_wave3_persuasion_alchemy_crafting.txt:456-476](../../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt#L456-L476), [orchestrator.py:554](../../../src/vibqa/compare/orchestrator.py#L554)):** Persuasion wedge clicks are spaced only `57–62` frames apart (dropping clicks 2–4 during speech/rotation cooldown), and `compare_state_tracks(..., align_unpaused=True)` zips `mode == 1` samples globally instead of per cell segment.
  - **Planned 3-Layer Remediation (Strictly in `viblivion-qa`):**
    1. **Layer 1 — Load-Paused Script Clock & Barrier Directives in Both Shims (*Root Fix*):** Freeze script-clock progression whenever a cell-transition `LoadingMenu`/fade is active and support `wait_world` / `wait_cell <hex_id>` / `wait_mode <1|2>` barriers in both [dinput8.cpp](../../../tools/retail_standins/dinput8.cpp) (reading live `IM`/`cellid` exposed by [d3d9.cpp:263-279](../../../tools/retail_standins/d3d9.cpp#L263-L279), capping per-poll dispatch so stalled keys never burst-flush) and [vib_sdl2_shim.cpp:1543-1653](../../../tools/vib_shim/vib_sdl2_shim.cpp#L1543-L1653) (reading live `im`/`cell_id` via `VIBQA_PDB_RVAS`), triggering shots from the same barrier-anchored script clock (also eliminating `H-22`). Both EXEs then execute one canonical script independently with zero dependency on Retail's `state.log`.
    2. **Layer 2 — Safe `weather_sync.py` & Script Pacing:** Check open console state before `boot_start` `0x29` (`s_death_load`), avoid firing `fw` `15f` post-`coc` inside Retail `LoadingMenu`, skip exterior `fw` pins on interior-to-interior teleports, and widen Persuasion wedge click spacing in [s_wave3_persuasion_alchemy_crafting.txt:456-476](../../../scenarios/scripts/s_wave3_persuasion_alchemy_crafting.txt#L456-L476).
    3. **Layer 3 — Segment-Anchored State Comparison ([state_diff.py](../../../src/vibqa/compare/state_diff.py)):** Align state tracks per `(cell_id, segment)` barrier instead of global `mode == 1` frame count, tolerating `+/-1`-frame transition boundaries while enforcing strict cell, position, and yaw checks.
  - **Progress (2026-12-07, uncommitted):**
    - **Layer 3, partial (cell-edge pairs):** `compare_state_tracks` now skips a pair whose cells differ only because it straddles a cell change by at most `CELL_EDGE_KEYS = 3` keys. Both tracks must contain the other's cell within that window. A real divergence keeps mismatching on later samples and is still counted (`test_compare_state_tracks_still_counts_a_real_cell_divergence`). The new metric is `cell_edge_pairs_skipped`, and the compare cache moves to `v6`.
      - **Evidence:** in `V#1267` (paused `s_lockpick_sneak`), a 1-frame menu jitter at `wf 33` shifted every later unpaused key by one. The single sample at the `coc` cell change was paired across the load, giving `cell_mismatch = 1`, a hard gate, and `7535u` drift. That cost `68.96%` vs `81.28%`, although `V#1267` and `V#1292` have identical trajectories (max `0.1u`).
      - **Effect:** rescoring the original `H-31` solo pair (`report_w1` / `report_w1b`, the same runs) drops the mean headline difference from `4.44` to `3.63 pp` (`>2 pp`: `7 -> 5`). `s_dialogue_barter` goes from `54.73/39.82` to `54.73/53.82`.
    - **Layer 1 (`--load-pause`, shim only, now ON by default; `--no-load-pause` to opt out):**
      - **Clock:** the shim holds the script-event clock, and the `QueryPerformanceCounter` reads made from inside `FpsUnlock::HarnessTick` (PDB RVA + size, matched by return address), for up to `120` frames during each cell-changing load (`UpdateLoadPause`).
      - **Load marks:** the generator emits a `load_mark` per Retail load at the cell change, and the shim snaps its held clock to it. Retail frames are excluded from the cell change, not from the menu start (`build_shim_frame_lookup(load_from_cell_change=True)`).
      - **Rejected variant:** moving Retail's in-load inputs to after the load was tried and made results worse (`s_dialogue_barter` `86% -> 36%`), so it was removed.
      - **Verified:** `shim.log` shows `load_pause: start ... mark=580` and `exit: ... snapped=1 harness_qpc_calls=1791`. All 4 paused `s_lockpick_sneak` runs start the load at the same script frame.
      - **A/B (build `16`, 24 `H-28` scenarios, width 8, two passes per arm, 23 paired; `s_books_scrolls_keybind_tags` hit a frame-0 `0xC0000005` startup crash in one control pass, `G-21`):**

        | Arm | Mean headline | Pass-to-pass mean / `>2 pp` / max |
        | --- | ---: | --- |
        | Control | `78.95%` | `0.48 / 1 / 7.00 pp` |
        | `--load-pause` | `83.09%` (`+4.15 pp`) | `1.86 / 8 / 6.92 pp` |

        The largest gains are `s_lockpick_sneak` `41.18 -> 78.80` and `s_dialogue_barter` `~54 -> 86.06`. (Superseded by the full-sweep result below.)
      - **Pause only where Retail also loaded:** the first full sweep showed `s_wave4_prison_crime_stats_menus` at `74–76% -> 54%`.
        - **Cause:** viblivion's jail transfer comes `65` frames early, and a menu opens right after the cell change, so the shim paused `27` frames for a load the Retail mapping never excluded. Every later input then fired late, an extra menu opened, and the run never got back to gameplay (`save qa_end`: "You cannot save right now").
        - **Fix:** a non-game span with no `load_mark` within `15` frames is now skipped, not paused (`load_pause: skip ...`; the exit line counts `skipped=`). After the fix the scenario scores `76.12%` (control `74.93%`).
      - **Full verification (2026-12-07, build `16`, all 63 confirmed scenarios, width 8, `--weather-sync`, two control passes and two paused passes with the skip rule; 62 paired, `s_render_debug_cmds` crashes in every pass, `G-01`):**

        | Arm | Headline | Visual | State | Pass-to-pass mean / median / `>2 pp` / max |
        | --- | ---: | ---: | ---: | --- |
        | Control | `77.61%` | `71.45%` | `76.80%` | `0.83 / 0.05 / 8 / 18.53 pp` |
        | `--load-pause` | `79.83%` (`+2.23`) | `73.91%` (`+2.46`) | `79.65%` (`+2.85`) | `1.82 / 0.23 / 13 / 28.51 pp` |

        - **Movement:** `27` scenarios up and `6` down by more than `1 pp`.
        - **Largest gains:** `s_lockpick_sneak` `+37.6`, `s_dialogue_barter` `+32.2`, `s_wave2_services_progression_ui` `+17.8`, `s_door_exit` `+6.7`, `s_economy_barter_haggle_services` `+6.5`, `s_cell_tour` `+6.1`.
        - **Consistent losses:**
          - `s_havok_alchemy_traps` (`-7.3`) and `s_wave3_persuasion_alchemy_crafting` (`-5.5`): already at state `20%` in control. With pauses, viblivion reaches its end save ("Game Saved") but Retail's baseline missed it (`missing_in_retail`, `H-21`), and visual also drops about `6 pp`.
          - `s_save_load_menus` (`-3.7`): not investigated.
          - `s_items_use` (`-2.8`): noise. It never pauses, its inputs are byte-identical, and control `V#731` scored the same `89.93`.
        - **Noise:** pass-to-pass noise is higher with pauses. The largest swing is `s_wave2_services_progression_ui`, `43.26` vs `71.77`, against `39.67` / `39.67` in control. The cause is not identified.
      - **Default:** made default-on on 2026-12-07 (net gain).
        - **Where it is set:** `DEFAULT_LOAD_PAUSE` in [viblivion_runner.py](../../../src/vibqa/runners/viblivion_runner.py), used by the CLI (`--load-pause/--no-load-pause`), queue jobs and WebUI matching.
        - **Matching:** shim-only (`_vib_run_matches_config`). Runs from before H-23 record no `load_pause` and are not reused by default runs.
        - **Builds without the PDB symbols** run unpaused and record `load_pause_active=false` and `load_pause_missing_symbols`.
        - **Verified end to end:** an un-flagged sweep paused (`V#1769` `78.8%`, `V#1770` `86.0%`), and `--resume` reused both.
      - **Open:** the cause of the added noise; the two losses above; Layer 2 and Layer 3 proper.
