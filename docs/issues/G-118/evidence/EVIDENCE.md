# G-118 evidence: Fire Damage shader particles stop spawning above about 216 FPS

- **PR:** [`gnarlyman/viblivion#24`](https://github.com/gnarlyman/viblivion/pull/24), branch `fix/particle-spawn-high-fps`, head `b0c26d4`.
- **Builds:** base = upstream `main` `04cedf5` (build 164); fix = `b0c26d4` (build 257, built for this check; same tree as `5f08dac`, build 173).
- **Domain:** Game Issue (`viblivion` high-FPS parity) / Rendering / Magic shaders (`ParticleShaderProperty::UpdateParticles`).
- **Confidence: High.** Reasons below.

## 1. `@repro` script and verdict

- Script: [`../repro/g118_fire_240.txt`](../repro/g118_fire_240.txt) (`@fps 240`). Control: [`../repro/g118_fire_60.txt`](../repro/g118_fire_60.txt) (same lines, `@fps 60`).
  - `coc WarehouseLock`, `tai`, third person, `player.pms 000852FE 6` (Fire Damage effect shader, particle life 0.5 s).
  - Eight screenshots from 1.25 s to 3 s after the start (`fire_0..7`), after the start-up burst has died, then eight consecutive frames (`burst_0..7`).
- Verdict: [`../repro/g118_metric.py`](../repro/g118_metric.py). The script cannot read particles through a console function, so the verdict is a metric over the screenshots.
  - `fire` = mean absolute RGB difference of `fire_0..7` from the pre-cast frame. **PASS if `fire >= 10`.**
  - `burst` = consecutive frame pairs that changed (flames move every frame when they exist). Reported only.
- Command: `vibqa run-viblivion s_repro_idle_long --build-id <N> --shim --shim-fps <fps> --ini "General:sHarnessConsole=0.5:repro <script>" --ini General:fHarnessQuitAfter=45` (no `--weather-sync`).

| Build | FPS | Run | fire | burst | Verdict |
|---|---|---|---|---|---|
| base 164 | 240 | V#11710 | 1.76 | 0/7 | **FAIL** |
| base 164 | 240 | V#11721 | 1.76 | 0/7 | **FAIL** |
| base 164 | 240 | V#11726 | 1.76 | 0/7 | **FAIL** |
| fix 257 | 240 | V#11711 | 31.54 | 7/7 | **PASS** |
| fix 257 | 240 | V#11723 | 31.54 | 7/7 | **PASS** |
| fix 257 | 240 | V#11730 | 31.54 | 7/7 | **PASS** |
| base 164 | 60 (control) | V#11713 | 27.87 | 7/7 | PASS |
| fix 257 | 60 (control) | V#11732 | 27.87 | 7/7 | PASS |

- Base fails 3/3, fix passes 3/3. All repeats are identical to the digit (fixed `@fps` step).
- At 60 FPS the two builds give the same per-shot values (the fix's frames of 15 ms or longer take the original path).
- Every `Repro.log` ends `DONE (0 passed, 0 failed, 0 errors)` (no `@expect` lines).

| base 164 @ 240 (V#11710) | fix 257 @ 240 (V#11711) | base 164 @ 60 (V#11713) |
|:---:|:---:|:---:|
| ![](repro_base164_240_fire3_v11710.png) | ![](repro_fix257_240_fire3_v11711.png) | ![](repro_base164_60_fire3_v11713.png) |

## 2. Scenario with Retail parity

- Scenario: [`s_g118_fire_shader_fps`](../../../../scenarios/scripts/s_g118_fire_shader_fps.txt) (`status: confirmed`, 12 shots).
  - Continue (third person), `tgm`, `tai`, `coc WarehouseLock`, a pre-cast `base` shot (f01860), `player.pms 000852FE 20`, shots every 250 ms from 1.25 s to 3 s (f02070..f02175) and at 5, 8 and 12 s.
  - Retail runs at 60 FPS. viblivion runs with `--shim --shim-fps 240 --weather-sync`.
- Sweeps: `vibqa sweep --build-id 164 --shim --shim-fps 240 --weather-sync --scenarios ... --parallel-viblivion 2 --parallel-retail 1`, then the same with `--build-id 257 --scenarios s_g118_fire_shader_fps` (same Retail golden).
- Metric: the same `fire` difference from the pre-cast shot, over f02070..f02175 (local helper `E:\ViblivionQA\scratch\evid5\scen_fire.py`).

| Run | Build / FPS | Headline | Visual | fire (1.25-3 s) | Later shots (5/8/12 s) |
|---|---|---|---|---|---|
| R#11893 | Retail @ 60 | (golden) | | **27.96** | 35.9 / 31.5 / 33.2 |
| V#11918 | base 164 @ 240 | 87.92% | 75.87% | **0.96** | 1.3 / 0.8 / 1.3 |
| V#11940 | fix 257 @ 240 | 90.09% | 80.21% | **25.84** | 33.4 / 31.3 / 29.1 |

- The fix brings the flames back to Retail's level (25.84 against 27.96). The base has no flames at any shot.
- The headline and visual scores rise only a little, because random particle positions never match Retail pixel for pixel. The `fire` metric is the decisive number.

| Retail @ 60 (R#11893, f02145) | base 164 @ 240 (V#11918) | fix 257 @ 240 (V#11940) |
|:---:|:---:|:---:|
| ![](scen_retail60_f02145_r11893.png) | ![](scen_base164_240_f02145_v11918.png) | ![](scen_fix257_240_f02145_v11940.png) |

## 3. Root cause (proven in code)

`ParticleShaderProperty::UpdateParticles` (`src/BSShader/ParticleShaderProperty.cpp`) spawns `(SInt32)(iLimit * (fDelta / fLifetime))` particles per frame and then sets `fTimer = afTime`, so the fraction is lost every frame. With `iLimit = 108` and `fLifetime = 0.5 s` the count truncates to 0 above 216 FPS. The fix keeps a separate `fSpawnTime` and spawns on whole 1/60 s steps for frames shorter than 15 ms. See [`../README.md`](../README.md).

## 4. Standalone `Oblivion64.exe` steps (no harness)

Option A, the repro script (on a build with the in-engine `repro` command): copy all of [`../repro/g118_fire_240.txt`](../repro/g118_fire_240.txt), open the console and press `Ctrl+V`. It runs at a fixed 240 FPS, saves `Repro_fire_*.png` beside the game and restores the world.

Option B, by hand:

1. Load any save. Open the console and enter:
   ```text
   SetNumericINISetting "iMaxFPS:Display" 240
   coc WarehouseLock
   ```
2. After the load, switch to third person, open the console and enter:
   ```text
   tai
   player.pms 000852FE 6
   ```
3. Close the console and watch the player. **Bug:** after the first half second only a faint orange glow remains; no flames. Set `iMaxFPS` to 60 and repeat `player.pms 000852FE 6`: the flames burn for the full 6 s. (A display or GPU that cannot reach about 220 FPS will not show it.)

## 5. Confidence and doubts

- **High:** base fails 3/3 and fix passes 3/3 on the same script; the verdict is a metric with a wide margin (1.76 against 31.54, threshold 10); Retail was compared and the fix matches it (25.84 against 27.96, base 0.96); the root cause is in the code.
- **Doubts:**
  - One scenario run per build. The scenario is a parity check; the repeat evidence is the `@repro` runs.
  - The metric needs the fixed camera of the script; it is not a general particle counter.
  - Frost (`0008982B`, life 1.5 s, starves above about 72 FPS) is not scripted here; its particles are too faint in this framing.
