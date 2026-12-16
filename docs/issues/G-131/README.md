# G-131 — `fCellAppTime` float32 precision: doors, activators and ambient animations slow down, then freeze, after long play (8× sooner at 240 FPS)

**Status:** Open. A fix is proposed in fork PR [gnarlyman/viblivion#17](https://github.com/gnarlyman/viblivion/pull/17) (`fix/cell-apptime-float32-precision` @ `3b8fd81`, opened 2026-12-16 05:20 UTC). It has not been verified in this harness.

**Domain:** Game Issue (original Oblivion bug, made worse at high FPS) / animation timing.

## The bug (from PR #17's description)
- **Where:** `TES::fCellAppTime` is a single-precision timer. `TES::UpdateCellAnimations` advances it every frame, and it is saved in `.ess` files. Door, container, activator and ambient particle animations in loaded cells run from it.
- **Speed drift:** once the timer's precision step reaches the frame time, animation speed drifts (about 1.875×). That happens after 72.8 h at 60 FPS, 18.2 h at 240 FPS and 4.5 h at 500 FPS.
- **Freeze:** once the step reaches twice the frame time, each frame's addition rounds away and the animations freeze completely. That happens after 145.6 h at 60 FPS and 36.4 h at 240 FPS.

## Fix proposed in #17
- Keep the rounding remainder in a `double` while accumulating.
- Rebase large values on load into `[64, 4160)`, staying save-compatible with Retail.
- Applied to both Viblivion and non-Viblivion builds.

## Connection to #115 (corrected 2026-12-16)
- **The code is unchanged:** `fCellAppTime` is still `float` on both `main` `04cedf5` and #115 `f896df4` (`TES.cpp:1884`).
- **The step size changes:** under #115, `TES::UpdateCellAnimations(fAnimationMult * appTimer.fDelta)` runs inside the fixed simulation loop (`Main.cpp:2709` at `f896df4`), and `appTimer.fDelta` is 1/60 s per tick. At any frame rate, the clock therefore advances in 1/60 s steps.

| Build | Step at 240 FPS | Drift starts | Freeze |
|---|---|---|---|
| `main` | 1/240 s | 65,536 s (18.2 h) | 131,072 s (36.4 h) |
| #115 / fork #16 | 1/60 s | 262,144 s (72.8 h) | 524,288 s (145.6 h) |

- **What #115 changes:** it removes the high-FPS speed-up of this bug. The original game's bug, the 145.6 h freeze at 1/60 s steps, remains, and #17 is still needed for it.
- **User test on fork #16 (#113 + #115 + fixes), 2026-12-16:** the A-Bomb script passed every check. That is expected: 150,000 s is below #115's thresholds.
- **The 150k script can't show #17's value on #115.** The 600k scripts (`docs/repro/pr115/11_cell_apptime_abomb_600k_{240,60}fps.txt`) push the clock past 524,288 s and freeze doors on #115 too.
- The note in [`docs/reports/physics_fps_audit.md`](../../reports/physics_fps_audit.md) that PR #19 accumulates it in `double` is stale for current `main`.
## Reproduced on macOS (user, 2026-12-16)
- **Setup:** a clean `main` build on macOS, no patch, running [`docs/repro/pr115/10_cell_apptime_abomb_door_freeze.txt`](../../repro/pr115/10_cell_apptime_abomb_door_freeze.txt) at `@fps 240`.
- **Result:** doors could not be opened at all.
- **Why:** this is the expected failure. The script raises `fCellAppTime` to about 150,000 s with `fAnimationMult 150000` for 1 s. That is above the 240 FPS freeze threshold of 131,072 s, where each frame's addition rounds away, so door animations stop.
- **Conclusion:** first confirmed repro of G-131 on `main`, and on macOS. The script's `@expect` sequence (opening → open → closing across a save and load) is meant to pass only with #17.
- **Side effect:** the raised `fCellAppTime` is written into `abomb_mid` and any save made later in that session. Those saves keep doors frozen on `main`.
- **Next:** done. See the validation section below.

## Not checked
- No repro or harness run yet. A practical test would load a save with a large `fCellAppTime`, or set it directly, and watch a door's animation at 60 and 240 FPS.
- Retail parity of the load-time rebase.

## Validation of fork PR #17, 2026-12-16 (full detail in [matrix.md](matrix.md))
**Builds:** 164 `main` `04cedf5`, 175 fork #16 `10386f2`, 179 `main` + #17 `3b8fd81`, 180 #16 + #17 `c4d8085` (fork branch `test/pr16-plus-pr17`).

| Script | 164 | 175 | 179 | 180 |
|---|---|---|---|---|
| 600k @240 | FAIL V#9895, V#9920 | FAIL V#9896, V#9927 | PASS V#9898, V#9934 | PASS V#9899, V#9939 |
| 600k @60 | FAIL V#9901, V#9923 | FAIL V#9904, V#9931 | PASS V#9912, V#9937 | PASS V#9918, V#9945 |
| 150k @240 | FAIL V#9894, V#9921 | PASS V#9893, V#9928 | PASS V#9897, V#9935 | PASS V#9900, V#9940 |
| 150k @60 | PASS V#9902, V#9924 | PASS V#9905, V#9932 | PASS V#9915, V#9938 | PASS V#9919, V#9947 |

All 32 runs matched the prediction. Verdicts were spot-checked in `Repro.log` by the lead.

- **Fix: passed.** #17 removes the freeze on both `main` and #16.
- **Save/load rebase check: passed** on 179 and 180 at 60 and 240 FPS. After load the door continues from its saved angle with no jump. 175 stays frozen (V#9946, V#9948, V#9972, V#9979).
- **Regression check, 180 vs 175: passed.**
  - **Unchanged:** `s_actor_script_cmds` is identical.
  - **Small, deterministic Retail-parity shifts:** `s_oblivion_plane` is +3 to +5 pp closer to Retail, and `s_door_exit` is −0.4 pp further, with interior light-flicker phase as the cause. #17 also carries the rounding remainder at ordinary uptimes, so ambient animation phase drifts slightly from Retail's float rounding.
  - **Repros:** `9_bravil_indoor_door_swing` and `4_khajiit_dodge_and_waterjump` pass 16/16.
  - **`6_ragdoll_corpse_fireball_blast`: passed without the shim**, 4/4 on 180 (V#10029–V#10032), matching 175 (V#10024, V#10028). Under the shim it stalls on every #113 build, which is a harness problem ([H-280](../H-280/README.md)).
- **Scenario [`s_door_abomb_freeze`](../../../scenarios/scripts/s_door_abomb_freeze.txt):**
  - **Results:** Retail (R#9922, R#10012) and 175 (V#9925, V#10013) keep the door frozen shut. 180 (V#9926, V#10014) opens and closes it.
  - **Expected divergence:** #17 diverges from Retail by design, because Retail has the original bug.
  - **Run it without `--weather-sync`.** It is an interior scenario, and the weather injection squeezes its timed hold.
- **#17 limits worth noting in its PR:**
  1. **No in-session rebase.** At about 640,000 s a door moves in roughly 16 Hz steps until the next save and load. It still reaches each state on time.
  2. **Load cost after long sessions.** Loading with a live clock of 16,384 s or more (about 4.5 h of uptime) runs `ClearAllCells`. Load cost wasn't measured.
  3. **Retail portability of the scripts.** `SetNumericINISetting` is an extension built into Viblivion only. Retail ignores it, so scripts meant for Retail must use vanilla `SetINI "fAnimationMult:General" <n>`.