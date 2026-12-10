# ~~H-87: QA Runner — `sHarnessShots` Is Cut at 255 Characters, So Scenarios With Many Shots Lose Their Tail Shots on viblivion~~

| Field | Value |
|---|---|
| **ID** | `H-87` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner — `sHarnessShots` Is Cut at 255 Characters, So Scenarios With Many Shots Lose Their Tail Shots on viblivion |
| **Status** | ~~**FIXED (QA Runner + QA Shim)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The runner passes every shot time in one INI string (`viblivion_runner.py`, `build_tier0_harness_overrides`: `sHarnessShots = ",".join(f"{s:.6g}" ...)`). The game reads INI strings into a 0x100 buffer (`XINISetting.cpp:137`, vanilla), and the shot loop (`FpsUnlock.cpp:1346-1372`) takes them in order. `s_g40_scamp_state_probe` (54 shots) captured 36 on viblivion (`V#3277`, `V#3282`, `V#3285`, `V#3289`). `Harness.log` shows `HarnessShot_51.15.png`, then `HarnessShot_5.png`: the truncated last token. Retail captured all 54. With the shim's H-74 one-frame shift, times like `50.9833` take 7–8 characters, so the cap is reached at about 32–36 shots. Fix in progress: keep the current string when it fits; otherwise re-encode each time as the shortest decimal that fires on the same frame, and flag any shots that still do not fit. **Fix (2026-12-08, worker a860):** a list that fits is written exactly as before. A longer list is re-encoded as the shortest decimals that fire on the same virtual frame: shot time t fires at harness frame `ceil(t*fps)` (`FpsUnlock.cpp:1150`, `:1206`; shim clock `VirtualQpcForFrame` `vib_sdl2_shim.cpp:607`), and each value stays within `[(k-1+1/4)/fps, t]`. Tokens are never cut. For lists that still do not fit (g40: 306–323 characters even compacted), the shim points the game's `sHarnessShots` setting, found by PDB address and key-checked, at the full list passed in `VIBQA_HARNESS_SHOTS`. Runs record `shots_dropped_ini_cap` and `harness_shots_encoding` and warn when shots are dropped. **Affected:** only `s_g40_scamp_state_probe` today (395 characters); in history also `V#3279` (`s_wave3_particles_magic_effects` with 38 shots: 36/38, and '92.1' cut to '92.', which fired about 6 frames early). **Verified:** `s_dialogue_barter` `V#3304` byte-identical to `V#3239` (9/9). `s_g40_scamp_state_probe` `V#3303`: 54/54 shots, and the 35 shots shared with `V#3277`–`V#3289` fire on the same harness frames. Tests: `tests/test_harness_shots_encoding.py` (15); pytest 207 passed.
