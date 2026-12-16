# G-68: Player Hovers at Z 567.3 After `player.moveto` Next to a Horse on Retail; PR #47 Builds Rest at 529.6

| Field | Value |
|---|---|
| **ID** | `G-68` |
| **Domain** | Game Issue (candidate) / Havok 64-bit (character controller push-out) |
| **Category / Title** | Player Hovers at Z 567.3 After `player.moveto` Next to a Horse on Retail; PR #47 Builds Rest at 529.6 |
| **Status** | **RESOLVED PENDING #115 MERGE — see 2026-12-15 entry below** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_water_swim_horse` (71.28) has no run-to-run randomness: Retail `R#3174` / `3178` / `3185` and viblivion `V#3184` / `3187` are each pixel-identical within their engine. After `player.moveto 0004E28E -120 0 0`, both engines place the player at Z 525.9. Three frames later Retail pops up to Z 567.3 and hovers there, with the shadow detached (`R#3417` f04758); viblivion settles at 529.6. This happens on every run of each engine (`R#3146` / `3174` / `3175` / `3178` / `3185`). The mount, gallop (Retail yaw 3.038 vs 3.142) and dismount then differ, which causes shots `f3853`–`f4225` (SSIM 0.23–0.31). Ruled out: the disabled stable horse (moved 500 u away instead, still 567.3: `R#3424` / `V#3425`); horse positions (console readouts match on both engines). Possibly the same push-out family as G-54. Probe: `s_water_horse_moveto_probe` (`R#3417` vs `V#3422`). Standalone `Oblivion64.exe` steps (from `coc ICTalosBridge03` or another exterior cell; the horse must be positioned onto the sloped Anvil road bank because its default `AnvilStables` paddock placement lands at `Z ~ 597.5` on both builds): `tgm`; `coc ICTalosBridge03`; `prid 0004E28E`, `enable`, `SetRestrained 1`, `SetPos X -191265.5`, `SetPos Y -26664.4`, `SetAngle Z 180`; `prid 0003F6FE`, `disable`; `prid 0004E9A8`, `disable`; `player.moveto 0004E28E -120 0 0`; close the console and wait about 5 s; `player.getpos z` gives `529.6` on PR #47 builds, while Retail 1.2.0416, plain `main`, and PR #92 (`s_water_swim_horse` `V#7589` / `V#7590`) give `567.3` (`+41 u` hover). The swim shots `f2296` / `f2545` (0.90 / 0.88) also differ the same way every run; not explained. **Root cause (2026-12-08, worker a9e5; line checked by the lead at `2018bab`):** same cause as G-35. PR #47 adds `&& bsupported` to the still-character step skip in `bhkCharacterController::Move` (`src/BSHavok/bhkCharacterController.cpp:2900`, `#ifdef TES4_FPS_UNLOCK`, always on). Retail `Move` `0x00896000` tests only bStill (`[esp+13h]`), `GetState() != 2` (`0x0088D370`) and the manifold size against `[esi+3C0h]` (`0x00896AA5`–`0x00896ADB`). It reads `bsupported` only earlier, at `0x008968DF`. viblivion's non-unlock branch matches Retail. Mechanism (inferred from code, not traced at runtime): `PlayerCharacter::PositionPlayer` (`PlayerCharacter.cpp:10731-10743`; Retail `0x0066F0FA`–`0x0066F1D4`, constants 32.0 `0xA46970`, 0.16f `0xA73DE4`) raises the player to land + 32 and then calls `Move(0.16)` up to 100 times to settle. On Retail the still player's step is skipped, so the player hovers at 567.306 (a pure Z pop; x/y unchanged to the bit). With PR #47 an unsupported player is stepped and falls to 529.55. **Verified by build bisect (one run each):** build 39 (plain `main` 16ea3e9) `V#3458` gives 567.306, the same as Retail `R#3417`; build 40 (PR #47 only) `V#3459` gives 529.55, the same as build 53 `V#3422`. Not explained: the state log shows 525.9 for 3 (Retail) or 7 (viblivion) frames before the jump. Ruled out: a MoveTo decompilation error, x64 struct offsets, float precision. Standalone: the steps above; `player.getpos z` gives 567.3 on a `main` build (same as Retail) and 529.6 on a PR #47 build. The fix belongs in PR #47 (report to its author; user approval needed before any upstream comment). **Re-run confirmed (2 runs per build):** build 39 `V#3472` gives 567.306 (water rest −95.267, Retail −95.269); build 40 `V#3481` gives 529.558 (water rest −102.419, the G-35 value). **2026-12-08:** cured by `tol` (build 76): after the moveto beside the horse, Z holds 567.31 exactly as on Retail (build 63: 529.60); `s_water_swim_horse` shots f3853–f4225 improve (f3853 SSIM 0.28 → 0.82).

## Standalone `Oblivion64.exe` Reproduction Steps

Verified on unshimmed `Oblivion64.exe` from both Level-1 New Game and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present):

- **(a) Warp outdoors, place White Horse (`0004E28E`) on the Anvil road bank, & check `Z` hover:** Open `` ` ``, paste Block 1, reopen `` ` `` once loaded and paste Block 2 (`player.moveto` warps to Anvil Stables and closes `` ` ``), wait `~2–3 s` after `"Loading area..."`, then reopen `` ` `` and paste Block 3:
- **(b) Console commands (`Ctrl+V`):**
  ```text
  stopquest Tutorials
  stopquest MQ01
  tgm
  coc ICTalosBridge03
  ```
  Once loaded, reopen `` ` `` and paste:
  ```text
  fw 00038EEE 1
  set gamehour to 12
  prid 0004E28E
  enable
  SetRestrained 1
  SetPos X -191265.5
  SetPos Y -26664.4
  SetAngle Z 180
  prid 0003F6FE
  disable
  prid 0004E9A8
  disable
  player.moveto 0004E28E -120 0 0
  ```
  Wait `~2–3 s` hands-off after Horse Whisperer Stables finishes loading, then reopen `` ` `` and paste:
  ```text
  player.GetPos Z
  player.GetPos X
  ```
- **(c) Observed results:**
  - **Before (PR `#47` / Base):** Player drops down onto the sloped grass at **`Z = 529.55`**.
  - **After (PR `#92`, `60 Hz` & `240 Hz`):** Stays hovering cleanly above the bank beside the horse at Retail's exact **`Z = 567.31`** (`V#7589` / `V#7590`, matching `R#3417`).

## In-Engine Repro Script (2026-12-11)

[`docs/repro/pr92/3_g68.txt`](../../repro/pr92/3_g68.txt): paste it into the console. It FAILS before PR `#92` (`530.37`) and PASSES after (`566.45`; Retail `567.3`).

**PR #92's standalone steps for this bug don't reproduce it.** `coc ICTalosBridge03` followed by the horse `player.moveto 0004E28E -120 0 0` gives `529.6` on **both** builds. The drop only happens after a swim, as in `s_water_horse_moveto_probe`, and the script includes that swim.

## 2026-12-15: tested against new-coke/viblivion#115

- `#92` and `#99`, which carried the earlier fix, were closed without merge on 2026-12-15. [#115](https://github.com/new-coke/viblivion/pull/115) (fixed-60 Hz simulation) replaces them.
- Builds: `163` = `main` `04cedf5` + `#115` `f896df4`; control `164` = `main` `04cedf5`. `s_repro_idle_long`, `--shim` at the script's FPS.
- **Result:** **FIXED BY [#115](https://github.com/new-coke/viblivion/pull/115) `f896df4`** — `566.45` after the swim (`main` `530.03`; Retail `567.3`). Reopens if #115 is not merged.
- **Runs:** [`3_g68.txt`](../../repro/pr92/3_g68.txt) @60: main V#9609 FAIL, #115 V#9613 PASS
- **Second runs:** Repeats, identical: #115 V#9726, main V#9727. No verdict changed.
- **Re-verify on merge:** rerun on the merged `main` when `#115` merges or its head changes.
