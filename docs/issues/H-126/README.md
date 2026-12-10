# ~~H-126: A Script `fw` That Comes After a Post-Teleport Shot Still Counts as the Teleport's Pin~~

| Field | Value |
|---|---|
| **ID** | `H-126` |
| **Domain** | Harness / Weather sync |
| **Category / Title** | A Script `fw` That Comes After a Post-Teleport Shot Still Counts as the Teleport's Pin |
| **Status** | ~~**FIXED (weather sync), validated twice**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `_inject_weather_pins_core`, `_has_weather_pin_in_window` accepts any script `fw` within `max(block_end+250, next_event+150)` frames, even when a shot falls before it. So the shot compares a re-rolled random weather (H-124). An injected pin also starts at the script's next event, which can come after a shot. Proposed: a script `fw` counts only if no shot falls between the teleport and it; otherwise inject at `min(next event, first shot)` and shift the shot past `ready_frame`. Bump `WEATHER_PIN_RULE` to 3 so the affected goldens are recaptured. Tests: (a) moveto, then a shot at +350, then `fw` at +383: expect a pin before the shot; (b) `fw` before the shot: expect no injection. Affected exterior scenarios: `s_broadphase_transition_crash`, `s_belgarr_drift_probe` (shot 15 frames after the moveto; needs a load-safe gap), `s_water_horse_moveto_probe`. **Fix:** a script `fw` pins a teleport only if no shot comes before its Enter. Otherwise the pin goes in at `min(next event, first shot)`, no earlier than 40 frames after a `moveto` or 180 after a `coc`/`coe`/`cow`, and the shot moves to `ready_frame`. `WEATHER_PIN_RULE` 3 is recorded only for scripts this changes (the 22 scripts only H-57 changes keep rule 2 and their goldens). It changes 6 scenarios: broadphase, water_horse, belgarr, cell_tour, shop_wait, moveto_offset_placement_z. **Validated** on a clean harness (detached worktree at `25dfc40` plus the H-126 diff, shim built from that source, sha `E4549781…`), build 53, two identical passes: `s_shop_wait` 96.24 → **98.71** (its old shot at 1222 compared Retail's loading screen with viblivion still in the shop); `s_broadphase_transition_crash` 98.31 → 98.28 (the viblivion-only "Imperial Prison Sewer" banner is gone); `s_cell_tour` 89.42; belgarr 63.22 and water_horse 61.21, with lighting now matching and the remaining loss being player and NPC position. No regressions.
