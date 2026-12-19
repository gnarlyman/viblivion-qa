# G-35: Havok 64-bit / Vanilla Byte-Match — Still Swimmer Sinks `7.15` Units in Still Water (`bhkCharacterController::Move`), Introduced by PR #47

| Field | Value |
|---|---|
| **ID** | `G-35` |
| **Domain** | Game Issue |
| **Category / Title** | Havok 64-bit / Vanilla Byte-Match — Still Swimmer Sinks `7.15` Units in Still Water (`bhkCharacterController::Move`), Introduced by PR #47 |
| **Status** | **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found by worker review of `s_water_swim_horse` (66.5%) and `s_wave3_underwater_stealth_mounted`; key numbers re-checked by the lead. After `coc ICTalosBridge03` the player falls into the lake and comes to rest at **Z `-95.27`** on Retail (`R#2785` `state.log` `f34=C2BE898A`; the worker reports all 7 goldens) and on viblivion builds 16, 44, 50 (`V#2198`, `V#2788`, `V#2855`), but at **Z `-102.42`** on every build-37 run (`V#2681`, `V#2811`, `V#2833`). Direct A/B from the PR #47 verification runs in `s_unlocked_fps_240hz_simulation_parity`: `#2730` (`main` 16ea3e9, 60 Hz) rests at `-95.27`, `#2731` (`pr47-rebased`, 60 Hz) at `-102.42`. Cause: PR #47 adds `&& bsupported` to the vanilla still-character skip in `bhkCharacterController::Move` (`if (bStill && GetState() != 2 && bsupported && manifold <= last)`, confirmed in `gh pr diff 47`); `TES4_FPS_UNLOCK` is always on, so it applies at 60 Hz too, and an unsupported (swimming) still character keeps integrating instead of freezing, contrary to the PR's "60 FPS identical to main". It is the comparator's `first_pos_drift_frame` in both scenarios; the visible effect is small (view sits lower in the water). **Fix (PR author):** limit the `bsupported` requirement to sub-1/60 s steps or drop it. Reproduces standalone: `coc ICTalosBridge03`, wait ~10 s without input (`Data.Location.z` / `state.log` settles to `-102.42` on a PR #47 build vs `-95.27` on `main` and PR #92 `V#7589`, visible as a slightly lower view in water; note that `player.GetPos Z` itself clamps near the water surface to `GetWaterHeight() - 5.0 = -5.00` via `Actor::GetLocationOnReference()`). **Addendum (2026-12-08):** also costs `s_wave2_crime_combat_havok` its two arrow-into-water shots (72 / 58) on build 53 (`V#3427`, `V#3430`). Resting depth Z −95.27 on Retail vs −102.42 on viblivion. **Bisect in `s_wave3_underwater_stealth_mounted` phase 2 (one run each):** still-swimmer rest Z −95.27 on build 39 (`V#3566`, same as Retail), −102.42 on build 40 (`V#3568`) and build 53. **2026-12-08 addendum (build 63, H-154):** still on `main` / v0.0.4. It is the position-check failure (state track pinned at 75) in `s_unlocked_fps_240hz_simulation_parity` (V#5612, Z −102.54 vs −94.64), `s_wave3_underwater_stealth_mounted` (V#5586, 7.15 u, plus 6.27 u still underwater), `s_water_swim_horse` (V#5580) and `s_wave2_crime_combat_havok` (V#5592, 7.14 / 8.11 u). Against the new goldens, build 39 (plain `main`) lacks it and build 40 (PR #47) has it (V#2730 vs V#2731; V#3566 vs V#3568). The G-54 `tol` fix is expected to cure it (inferred; not yet run on these scenarios). **2026-12-08:** cured by `tol` (build 76, V5743/5747/5753/5758, two passes): the swimmer rests at Retail's exact Z (−95.27 wave2/water_swim_horse, −95.43 wave3), drift 0.000 on every matched sample. Remaining in 240hz: that scenario's Retail golden rests at −94.64 vs −95.27 (0.63 u, under the 5 u band; state 99.6).

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60`) from both Level-1 New Game and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present):

- **(a) Setup & warp into Lake Rumare:** Open `` ` `` and paste (`Ctrl+V` — auto-runs, sets midday hour, drops into deep water, and closes console automatically):
- **(b) Console commands (`Ctrl+V`) & action:**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tgm
  set gamehour to 12
  coc ICTalosBridge03
  ```
  Wait `~1–2 s` hands-off after landing in water (or dive downward in deep water and release `W`; optionally reopen `` ` `` and paste `fw 00038EEE 1` + `player.GetPos Z` for clear sky).
- **(c) Observed results:**
  - **Before (PR `#47` builds, `60 Hz` & `240 Hz`):** Unsupported still swimmer misses `bStill` stop and coasts `~6–7 u` deeper in `state.log` (`Z = -102.42`, noticeably lower underwater camera waterline; `player.GetPos Z` clamps to `-5.00` via `Actor::GetLocationOnReference()`).
  - **After (PR `#92`, `60 Hz` & `240 Hz`):** Stops cleanly at Retail depth (`-95.27` at `60 Hz` `V#7589` / `-93.97` at `240 Hz` `V#7590`, matching `main` & Retail).

## In-Engine Repro Script (2026-12-11)

[`docs/repro/pr92/2_g35.txt`](../../repro/pr92/2_g35.txt): paste it into the console. On plain `Oblivion64.exe` at 240 FPS it FAILS before PR `#92` (stops at `-58.94`) and PASSES after (`-64.54`). 60 FPS gives `-64.90` on both builds.

The PR's standalone steps (`coc ICTalosBridge03`, then wait) leave the swimmer floating at the surface, where `GetPos Z` is `-5.00` on every build, so they show nothing. The script dives briefly and then lets go. In that case the 240 FPS swimmer stops about 7 u *higher* than at 60 FPS, not deeper as the PR text says (that figure comes from the longer `s_water_swim_horse` sequence). See [`docs/repro/README.md`](../../repro/README.md).

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — still swimmer rests at Retail's `-95.267` (`main` `-102.419`) at 60 and 240 FPS; dive stop 240 = 60 within `0.06 u`. Reopens if #115 is not merged.
- **Runs:** [`g35_still.txt`](../../repro/pr115/g35_still.txt) (Z from shim state; `GetPos` clamps to -5): main V#9681/V#9683, #115 V#9682/V#9687 · [`2_g35.txt`](../../repro/pr92/2_g35.txt): main V#9607 `-61.59` vs 60 V#9649 `-67.47`; #115 V#9608/V#9709 `-67.54` vs 60 V#9650 `-67.47` (script's `-64.90` target is stale)
- **Second runs:** Repeats, identical: dive main V#9741 `-61.59`; still swimmer main V#9742 `-102.419`, #115 V#9746 `-95.267`. No verdict changed.
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
