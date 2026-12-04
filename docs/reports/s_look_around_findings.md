# `s_look_around` Cross-Engine Findings & Draft PR Reproduction Packages

> **Status:** DRAFT REPORT — No GitHub pull requests have been created or pushed.
> **Harness Repo:** `viblivion-qa`
> **Scenario:** `s_look_around` (Third-person 360° camera look-around inside Weynon Priory, cell `000313B2` / `-1,-1`, 11 screenshots `f00805..f01689` at `640x480` windowed)

## 1. Plain-English Executive Summary

When we first ran `s_look_around` comparing Retail 32-bit `Oblivion.exe` (`Run #2`) against 64-bit Vulkan `viblivion` (`Run #1`), the screenshots differed dramatically across 10 of 11 frames (`SSIM 0.33–0.49`, `121.74°` yaw drift). Systematic isolation eliminated **four distinct test-harness configuration bugs**, leaving **one genuine, standalone `viblivion` RHI regression** plus **two documented timing/feature differences**:

1. **Test clock mismatch (`1/60s` vs `0.016s`), coarse `45°` turns, and 1-frame-duration chase-camera lead (Fixed in `viblivion-qa`):** Retail runs under `OBLIVION_FRAME_MS=16` (`62.5 Hz`), executes two `17.19°` mouse turns before each screenshot, and integrates `PlayerCharacter::UpdateChaseCamera` for 1 frame (`16 ms`) before capturing. Replaying Retail's exact `0.016 s/frame` clock, exact 16 yaw transitions, and `0.016 s` `heading_lead_sec` (plus post-`Heading` `+1` `world_frame` alignment) collapsed semantic state drift to `0` findings (`max_yaw_drift 121.74° -> 0.50°`, `shared_samples 9 -> 17`, `max_frame_gap_used = 0`) and raised static start/end `SSIM` to `0.9802` / `0.9840`.
2. **Simultaneous HDR + Bloom (`bUseBlurShader` vs `!bHDR`) (Fixed in `viblivion-qa`):** Vanilla Retail disables Bloom whenever HDR is enabled (`Renderer.cpp:1400`, `RendererInfo.txt` shows `Bloom lighting: no`), whereas `viblivion` under `TES4_FPS_UNLOCK` intentionally allows both at once (`Renderer.cpp:1398`). Setting `BlurShader:bUseBlurShader=0` for `viblivion` when HDR is enabled removed the extra candle glow halo (`RendererInfo.txt` now matches).
3. **Unfiltered Retail Golden Oracle (`OBLIVION_D3D_FFDUP=0`) (Fixed in `viblivion-qa`):** `oblivion-host` previously enabled `OBLIVION_D3D_FFDUP=1` by default, silently dropping duplicate fixed-function draws on Retail. Setting `OBLIVION_D3D_FFDUP=0` and `OBLIVION_STATE_EVERY=1` exposed true Retail rendering—which revealed that our harness was causing dark-teal hair in **both** engines.
4. **Blue/Teal Hair in Both Engines (`bUseMultiThreadedFaceGen=0` Harness Bug) (Fixed in `viblivion-qa`):**
   - `viblivion-qa` inherited `bUseMultiThreadedFaceGen=0` from `oblivion-host`'s determinism INI settings (`instance_ini.py`), whereas Oblivion `1.2.0416`'s C++ default (`BSFaceGenManager.cpp:147`) and normal player `Oblivion.ini` files use `bUseMultiThreadedFaceGen=1`.
   - In Oblivion `1.2.0416`, the old `1.0`/`1.1` background FaceGen worker thread was compiled out (`#if OBLIVION_VERSION < OBLIVION_1_2_0214` in `BSFaceGenManager.cpp:591`, `Main.cpp:2443`, `ModelLoader.cpp:1886/2185/7498`, `TESNPC.cpp:1662`, `TESObjectREFR.cpp:3618/3851`), and all heads load unconditionally through `QueuedCharacter::QueueModels()` -> `ModelLoader::QueueHead()` -> `QueuedHead::Run()` -> `TESNPC::InitHead()` -> `TESRace::CreateHead(..., abPrepareObjects=true)`.
   - However, a legacy check in `TESNPC::InitParts()` (`TESNPC.cpp:3024-3025`) remained active: when `bUseMultiThreadedFaceGen=0`, it invokes `LinearFaceGenHeadLoad()`, which calls `TESRace::CreateHead(..., abPrepareObjects=false, false)` (`TESNPC.cpp:1808`), skipping `BSFaceGenManager::PrepareHeadForShaders()`, and attaches a duplicate **unshaded** `BSFaceGenNiNode` to `Bip01 Head` (`TESNPC.cpp:1831`). Its `FaceGenHair` (`style05.nif`, `0x688` vertices / `0x905` triangles) renders via fixed-function (`PS=0`) while retaining raw NIF vertex-color weights `0xFF14FFFF` `(0.078, 1.0, 1.0)` — painting dark teal over the `1.2` shaded head (`HairShader` / `Lighting30Shader`) attached right on top by `QueuedHead`.
   - Switching `bUseMultiThreadedFaceGen=1` in `src/vibqa/sandbox.py` (while keeping `bLoadHelmetsInBackground=0` and all real determinism flags intact, and bumping `oracle_fingerprint` to v3) spawns zero extra FaceGen threads in `1.2.0416`, completely eliminates the unshaded fixed-function duplicate hair pass in **both** Retail (`OBLIVION_D3D_FFDUP=0`, `Run #7`) and `viblivion` (`Run #8`), and restores natural golden-brown hair across **all 11 screenshots** (`0` teal hair pixels in every shot vs up to `5,194` teal pixels per head box in `Run #3 vs #6`).

With all four harness discrepancies resolved (`Run #7` Retail vs `Run #8` `viblivion`), **one concrete, reproducible `viblivion` rendering regression** stands out clearly, alongside **two documented behavioral/timing differences**:

- **[PR Candidate #1 — Real `viblivion` Regression]** **1-pixel top-edge clip on all three HUD Status Bars (`y=431`, `440`, `449` + Health fill `y=432`):** Across every frame (`f00805`..`f01689`), `viblivion` drops the topmost scanline of the Health (`y=431`), Magicka (`y=440`), and Fatigue (`y=449`) end-caps (`max_d = 152..177` at `x=46`, up to `239` across bar border `x=134`), plus the topmost row of the Health bar fill (`(75, 432)`, `max_d = 94..101`), while rows immediately below (`y=433..437`, `441..445`, `450..454`) match Retail within `0..2` RGB (`(75, 433)` `max_d = 0`). Reproducible standalone with no QA harness.
- **[Intentional `viblivion` Feature — Documented]** **Simultaneous HDR + Bloom** (`Renderer.cpp:1398` vs Retail/harness `!bHDR`; disabled explicitly during parity tests).
- **[Physics / Real-Time Timing Variance — Documented]** **Subtle mid-turn 3rd-person chase-camera lag (`+0.23..+1.54 px` theoretical, `+1..+3 px` measured)** due to discrete `62.5 Hz` Euler damping vs unlocked `~1000 Hz` integration in `PlayerCharacter::UpdateChaseCamera` (`PlayerCharacter.cpp:8623`), plus wall-clock vs fixed-16 ms candle/fireplace flame flicker phase.

---

## 2. Verified Binaries & Scenario Baseline

| Component | Version / Tag | SHA-256 / Value | Notes |
| --- | --- | --- | --- |
| Retail 32-bit `Oblivion.exe` | `1.2.0416` (`Run #7`) | `A8F313845C1545E9A60E1E995961EEF4C033115DA9443F6D756341DF3C2B7DC6` | `OBLIVION_D3D_FFDUP=0`, `OBLIVION_FRAME_MS=16`, `bUseMultiThreadedFaceGen=1`, `oracle_fingerprint` v3 |
| 64-bit Vulkan `Oblivion64.exe` | `v0.0.2` (`Run #8`) | `B7543628DBF17B13BCD0DC4E9DC3180296B2E2E08CB26D064C9EFBC3CA5305CF` | Matches `viblivion` repo upstream (`cea03c6` local checkout), `bUseMultiThreadedFaceGen=1` |
| Save `weye.ess` | Scenario start save | `4310669A8834650E27451A4DB572131D183375E9F3E7D976CB1528E7B2E9E4CA` | Player inside Weynon Priory (`000313B2` / `-1,-1`) |
| `RendererInfo.txt` | RTX 4090 / `BSSM_SV_2_A` | Identical shader config | `HDR: yes`, `Bloom lighting: no`, `2.0 hair: yes`, `Shader Package: 13` |

---

## 3. Quantitative Before / After Results

### 3.1 Semantic State Track Alignment

| Metric | Initial (`Run #2 vs #1`) | Clock/Lead Fix (`Run #3 vs #6`) | Final (`Run #7 vs #8`, Hair Fixed) | Outcome |
| --- | --- | --- | --- | --- |
| Alignment basis | `world_frame` (`1/60s`, 45°) | `world_frame` (`0.016s`, 16 steps) | `world_frame` (`0.016s`, 16 steps, `ref_world=742`) | Exact cadence match |
| `shared_samples` | `9` | `17` | `17` (all Retail yaw transitions matched) | 100% turn coverage |
| `max_frame_gap_used` | `0` | `0` | `0` | Zero-frame alignment |
| `max_pos_drift` | `0.3923` units | `0.3923` units | `0.3923` units (`Harness.log` integer rounding) | Unchanged / expected |
| `max_yaw_drift` | `2.12478 rad` (`121.74°`) | `0.00865 rad` (`0.50°`) | `0.00865 rad` (`0.50°`, `Harness.log` integer rounding) | **Solved** (`-99.6%`) |
| `cell_mismatches` / `mode_mismatches` | `0` / `0` | `0` / `0` | `0` / `0` | Exact |
| State `findings` | `1` | `0` (`[]`) | `0` (`[]`) | **Green** |

### 3.2 Hair Color Fix Verification Across All 11 Shots (Head Box `x=285..355, y=195..275`)

Teal mask counts dark pixels with `G > R + 8`, `B > R + 8`, `R < 45`; golden-brown mask counts `R > B + 12`, `35 < R < 160`.

| Frame | Before (`Run #3` Retail / `Run #6` `viblivion`) | After (`Run #7` Retail / `Run #8` `viblivion`) |
| --- | --- | --- |
| `f00805` | `5,194` / `5,189` teal (`6` / `3` brown) | **`0` / `0` teal** (`4,353` / `4,138` brown, RGB `(73,41,18)` / `(70,40,17)`) |
| `f01261` | `4,176` / `4,045` teal | **`0` / `0` teal** (`4,069` / `3,820` brown, RGB `(81,46,20)` / `(73,42,19)`) |
| `f01307` | `3,792` / `3,399` teal | **`0` / `0` teal** (`3,925` / `3,621` brown, RGB `(94,51,22)` / `(86,48,22)`) |
| `f01353` | `0` / `0` teal (`1,272` / `1,112` brown) | **`0` / `0` teal** (`1,125` / `1,150` brown, RGB `(105,56,22)` / `(110,56,22)`) |
| `f01399` | `942` / `3` teal (split flip!) | **`0` / `0` teal** (`2,404` / `2,046` brown, RGB `(73,43,21)` / `(75,43,21)`) |
| `f01445` | `946` / `10` teal | **`0` / `0` teal** (`3,481` / `3,005` brown, RGB `(62,40,20)` / `(60,39,20)`) |
| `f01491` | `942` / `24` teal | **`0` / `0` teal** (`3,643` / `3,323` brown, RGB `(57,40,20)` / `(55,38,20)`) |
| `f01537` | `936` / `862` teal | **`0` / `0` teal** (`3,556` / `3,639` brown, RGB `(59,43,22)` / `(63,44,22)`) |
| `f01583` | `804` / `830` teal | **`0` / `0` teal** (`3,049` / `2,834` brown, RGB `(64,44,22)` / `(62,43,22)`) |
| `f01629` | `865` / `879` teal | **`0` / `0` teal** (`1,178` / `1,117` brown, RGB `(44,33,19)` / `(45,33,20)`) |
| `f01689` | `860` / `839` teal | **`0` / `0` teal** (`1,173` / `1,084` brown, RGB `(44,33,20)` / `(43,32,19)`) |

### 3.3 Visual Diff Metrics Across All 11 Shots (`Run #3 vs #6` -> `Run #7 vs #8`)

| Frame | Before (`Run #2 vs #1`) SSIM / MAD / Tile RMSE | Pre-Hair Fix (`Run #3 vs #6`) SSIM / MAD / Tile RMSE | Final (`Run #7 vs #8`) SSIM / MAD / Tile RMSE | Final `compass_dx` / `upper_dx` | Primary Residual Cause in `Run #7 vs #8` |
| --- | --- | --- | --- | --- | --- |
| `f00805` | `0.9694` / `4.68` / `34.94` | `0.9812` / `1.42` / `12.37` | **`0.9802`** / `1.42` / `12.33` (`MATCH`) | `+0` / `+0 px` | Candle flame flicker (`(104,281)` `max_d=236`) + 1-px HUD bar top edge (`(46,431)` `max_d=161`, `(75,432)` `max_d=94`) |
| `f01261` | `0.4937` / `14.96` / `138.41` | `0.8661` / `2.88` / `22.31` | **`0.8243`** / `3.72` / `22.25` | `+0` / `+1 px` | `+1 px` chase-camera lag + flame flicker + HUD bar `(134,431)` `max_d=216` |
| `f01307` | `0.4124` / `19.99` / `159.17` | `0.7006` / `4.91` / `51.77` | **`0.6770`** / `5.61` / `66.77` | `+0` / `+3 px` | `+3 px` chase-camera lag + fireplace flicker (`(539,326)` `max_d=224`) |
| `f01353` | `0.4082` / `18.46` / `122.46` | `0.6322` / `6.04` / `39.70` | **`0.6340`** / `6.10` / `40.32` | `+0` / `+3 px` | `+3 px` chase-camera lag + HUD bar `(134,431)` `max_d=229` |
| `f01399` | `0.3321` / `27.17` / `146.29` | `0.7845` / `4.42` / `63.39` | **`0.7806`** / `4.78` / **`36.33`** | `+0` / `+2 px` | **Hair match restored** (`max_diff` dropped from `253` on hair to `239` at HUD `(134,431)`); `+2 px` chase lag |
| `f01445` | `0.3465` / `23.98` / `102.69` | `0.7504` / `5.64` / `54.03` | **`0.7632`** / `5.15` / **`27.77`** | `+0` / `+2 px` | **Hair match restored** (`tile` halved from `54.03 -> 27.77`); `+2 px` chase lag + HUD `(134,431)` |
| `f01491` | `0.3612` / `24.64` / `106.57` | `0.7808` / `5.18` / `32.55` | **`0.7611`** / `5.76` / `31.17` | `+0` / `+1 px` | `+1 px` chase-camera lag + HUD `(134,431)` `max_d=225` |
| `f01537` | `0.3490` / `22.83` / `146.78` | `0.7614` / `4.81` / `36.74` | **`0.7693`** / `4.63` / `37.93` | `+0` / `+1 px` | `+1 px` chase-camera lag + HUD `(134,449)` `max_d=230` |
| `f01583` | `0.4237` / `17.72` / `151.77` | `0.7818` / `4.15` / `35.85` | **`0.7930`** / `3.81` / `33.05` | `+0` / `+2 px` | `+2 px` chase-camera lag (candle edge `(346,244)` `max_d=239`) + HUD bar |
| `f01629` | `0.4332` / `19.47` / `164.61` | `0.7970` / `3.74` / `39.92` | **`0.7974`** / `3.63` / `49.10` | `+0` / `+2 px` | `+2 px` chase-camera lag + flame flicker + HUD `(134,449)` `max_d=224` |
| `f01689` | `0.4538` / `18.08` / `157.44` | `0.9850` / `1.52` / `29.56` | **`0.9840`** / `1.38` / `33.25` | `+0` / `+0 px` | Flame flicker + 1-px HUD bar top edge (`(134,449)` `max_d=224`, `(46,431)` `max_d=176`, `(75,432)` `max_d=101`) |

Aggregate across all 11 shots: `mean_ssim = 0.7967`, `min_ssim = 0.6340`, `max_mad = 6.10`.

---

## 4. Draft PR-Ready Reproduction Packages (Standalone — No `viblivion-qa` Required)

### Draft PR Package 1 — Fix 1-Pixel HUD Status-Bar Top-Edge Clip in Vulkan RHI

- **Classification:** Confirmed `viblivion` regression vs Retail 32-bit `Oblivion.exe` (`1.2.0416`)
- **Affected Build:** `viblivion v0.0.2` (`dev-904f7c3`, `Oblivion64.exe` SHA256 `B7543628DBF17B13BCD0DC4E9DC3180296B2E2E08CB26D064C9EFBC3CA5305CF`)
- **Observed Symptom:**
  At a true unscaled `640x480` render target (no OS DPI virtualization or swapchain scaling), **every independent HUD status-bar primitive** (9 px vertical spacing: Health `y=431`, Magicka `y=440`, Fatigue `y=449`, plus the nested Health inner fill quad at `y=432`) loses its own topmost 1-pixel scanline compared to Retail D3D9, while every texel row immediately below remains unshifted and matches Retail within `0..5` RGB (`Run #7` Retail vs `Run #8` `viblivion`):
  - Outer **bar bracket quad** top border (`x=46`, `f00805`):
    - Health `y=431`: Retail `(199, 195, 160)` vs `viblivion` `(44, 34, 21)` (`max_d = 161`; `y=431` right cap `x=134` `max_d = 216..239`)
    - Magicka `y=440`: Retail `(201, 196, 160)` vs `viblivion` `(58, 44, 26)` (`max_d = 152`)
    - Fatigue `y=449`: Retail `(195, 192, 159)` vs `viblivion` `(18, 17, 12)` (`max_d = 177`; `f01537`/`f01629`/`f01689` `x=134` `max_d = 224..230`)
    - Bracket rows immediately below (`y=432..437`, `y=441..446`, `y=450..455`) match at identical Y coordinates (`max_d = 0..5`).
  - Nested **inner Health fill quad** (`x=75`, inset 1 px inside the bracket):
    - `y=432` (top scanline of fill quad): Retail `(216, 113, 105)` (bright red fill) vs `viblivion` `(122, 108, 79)` on `f00805` (`max_d = 94`; `(115, 103, 77)` `max_d = 101` on `f01689`)
    - `y=433` immediately below: Retail `(226, 110, 101)` vs `viblivion` `(226, 110, 101)` (`max_d = 0` on both `f00805` and `f01689`).
- **Standalone Minimal Reproduction Steps (No Save File Required):**
  1. Place an unmodded Oblivion `Data/` directory (`Oblivion.esm` only) and `Oblivion64.exe` (`v0.0.2`) side by side. Load **any** vanilla gameplay save with full Health/Magicka/Fatigue, or boot directly into the world via `[General] SStartingCell=Weye` (or console `coc Weye` from the main menu). The harness run used `weye.ess` (Weynon Priory, cell `000313B2`).
  2. Use a clean `Oblivion.ini` (isolated via `TES4_USER_DIR`, 100% OS DPI / true `640x480` backbuffer) with:
     ```ini
     [General]
     ; Option A: automated screenshot with any save named 'weye.ess'
     sHarnessLoadSave=weye
     fHarnessLoadDelay=1.5
     fHarnessQuitAfter=2.5
     iHarnessShotMethod=1
     sHarnessShots=1.0
     ; Option B (no save file): uncomment instead of sHarnessLoadSave:
     ; SStartingCell=Weye
     bDoHighDynamicRange=1
     [BackgroundLoad]
     bUseMultiThreadedFaceGen=1
     [Display]
     bFull Screen=0
     iSize W=640
     iSize H=480
     [BlurShader]
     bUseBlurShader=0
     [BlurShaderHDR]
     bDoHighDynamicRange=1
     ```
  3. Run `Oblivion64.exe` once and compare `HarnessShot_1.png` against Retail 32-bit `Oblivion.exe` (`640x480` windowed, HDR on, `bUseMultiThreadedFaceGen=1`, same cell/save) at `(46, 431/440/449)`, `(134, 431/449)`, and `(75, 432..433)`.
- **Suspected Root Cause & Source Pointers in `viblivion`:**
  - `src/RHI/Vulkan/VkDraw.cpp:847-850`: negative-height viewport flip with D3D9 half-pixel convention adds `+0.5f` to `(X)` and `(Y + H)`:
    ```cpp
    ds.vp.x = (float)m_kViewport.X + 0.5f;
    ds.vp.y = (float)(m_kViewport.Y + m_kViewport.Height) + 0.5f;
    ds.vp.width = (float)m_kViewport.Width;
    ds.vp.height = -(float)m_kViewport.Height;
    ```
  - Combined with pre-transformed (`XYZRHW`) vertex clip-space transform in `src/RHI/Vulkan/VkFixedFunction.cpp:589-596`:
    `b.viewportInvScale[1] = -2.0f / h; b.viewportInvOffset[1] = 1.0f + 2.0f * float(in.viewport.Y) / h;`
    Because **each independent HUD quad** (outer bracket `y=431/440/449` and nested inner fill `y=432`) loses its own topmost 1-px row while leaving rows immediately below unshifted (`y=433` `max_d = 0`), global viewport Y-translation or UI scaling error is ruled out. Instead, per-primitive top-edge rasterization (D3D9 `-0.5f` pixel-center convention vs. Vulkan top-left tie-breaking, or per-element `VkRect2D` scissor top-edge rounding) drops the topmost horizontal scanline of each quad.
- **Verification / Acceptance Criteria for Fix:**
  1. Re-capture at true unscaled `640x480` (`HarnessShot_1.png`) after the RHI fix: assert outer-bracket top pixels `(46, 431)`, `(46, 440)`, `(46, 449)` match Retail's bright gold frame (`max_d <= 8`), right caps `(134, 431)`/`(134, 449)` match Retail, and `(75, 432)` shows bright red Health fill (`R > 200`, `max_d <= 8` vs Retail) **without** shifting rows `y=433..455` downward or clipping bottom scanlines (`y=437`, `446`, `455`, and adjacent bottom edges).
  2. Multi-resolution non-regression check: re-verify HUD bar brackets & fills at `1280x720` and `1920x1080` against Retail so any `VkDraw.cpp` / `VkFixedFunction.cpp` subpixel adjustment preserves integer-scaled UI edges cleanly across resolutions.
  3. Confirm `s_look_around` `f00805` has zero HUD diff boxes (`box (32,416,112,48)` drops below threshold).

---

### Draft PR Package 2 — Documented Intentional Feature & Timing Variance

1. **Simultaneous HDR + Bloom (`Renderer.cpp:1398`):**
   - `viblivion` enables `BSShaderManager::bBlurShader` alongside `BSShaderManager::bHDR` when `bUseBlurShader=1` (vanilla default), whereas Retail forces `bBlurShader = !bHDR && ...` (`Renderer.cpp:1400`).
   - Automated A/B harnesses comparing HDR screenshots explicitly set `[BlurShader] bUseBlurShader=0` unless specifically testing `viblivion`'s simultaneous HDR+Bloom extension.
   - Note that `FpsUnlock.cpp:1251` (`Bloom <0|1>` harness command) still gates on `!BSShaderManager::bHDR`, while `Renderer.cpp:1398` ignores it at startup.
2. **Unlocked-FPS Chase Camera Integration (`PlayerCharacter.cpp:8623`):**
   - `UpdateChaseCamera` computes `chaseDelta *= fChase3rdPersonXYMult (4.0f) * appTimer.GetSeconds()`.
   - Discrete `62.5 Hz` stepping in Retail (`(1 - 0.064)^k`) damps slightly faster than `~1100 Hz` continuous integration (`e^{-4t}`) during rapid mouse turns, explaining the transient `+1..+3 px` mid-turn offset (`f01261..f01629`), returning to `+0 px` when stationary (`f00805`, `f01689`).
3. **Animated Flame Flicker Phase:** Candle (`f00805`, `f01261`, `f01689`) and hearth fire (`f01307`, `f01629`) advance texture/light flicker via wall clock rather than Retail's fixed `16 ms` step count.

---

## 5. Next Matching Scenario Targets

- `s_spawn_guard_fp` (`exit=1150`, `7` shots, first-person static camera + `player.placeatme 0002937e 1 90 0`)
- `s_walk` (`exit=1260`, `9` shots, hold forward `W` in Weye)
- `s_strafe` (`exit=1300`, `11` shots, first-person `A`/`D` strafe with zero mouse turning)
