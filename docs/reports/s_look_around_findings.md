# `s_look_around` Cross-Engine Findings & Draft PR Reproduction Packages

> **Status:** DRAFT REPORT — No GitHub pull requests have been created or pushed.
> **Harness Repo:** `viblivion-qa`
> **Scenario:** `s_look_around` (Third-person 360° camera look-around inside Weynon Priory, cell `000313B2` / `-1,-1`, 11 screenshots `f00805..f01689` at `640x480` windowed)

## 1. Plain-English Executive Summary

When we first ran `s_look_around` comparing Retail 32-bit `Oblivion.exe` (`Run #2`) against 64-bit Vulkan `viblivion` (`Run #1`), the screenshots looked dramatically different across 10 of 11 frames (`SSIM 0.33–0.49`, `121.74°` yaw drift). Systematic isolation showed that **most of those differences were test-rig and configuration mismatches** rather than broken rendering in `viblivion`:

1. **Test clock mismatch (`1/60s` vs `0.016s`), coarse `45°` turns, and 1-frame-duration chase-camera lead (Fixed in `viblivion-qa`):** Retail runs under `OBLIVION_FRAME_MS=16` (`62.5 Hz`), executes two `17.19°` mouse turns before each screenshot, and integrates `PlayerCharacter::UpdateChaseCamera` for 1 frame (`16 ms`) before capturing. Replaying Retail's exact `0.016 s/frame` clock, exact 16 yaw transitions, and `0.016 s` `heading_lead_sec` (16 ms of unlocked wall-clock `UpdateChaseCamera` steps — matching Retail's single-frame duration — plus post-`Heading` `+1` `world_frame` alignment under the Release `>200 FPS` / `<= 5 ms` log heuristic) collapsed semantic state drift to `0` findings (`max_yaw_drift 121.74° -> 0.50°`, `shared_samples 9 -> 17`, `max_frame_gap_used = 0`) and raised static start/end `SSIM` to `0.9812` / `0.9850`.
2. **Simultaneous HDR + Bloom (`bUseBlurShader` vs `!bHDR`) (Fixed in `viblivion-qa`):** Vanilla Retail disables Bloom whenever HDR is enabled (`Renderer.cpp:1400`, `RendererInfo.txt` shows `Bloom lighting: no`), whereas `viblivion` under `TES4_FPS_UNLOCK` intentionally allows both at once (`Renderer.cpp:1398`). Setting `BlurShader:bUseBlurShader=0` for `viblivion` when HDR is enabled removed the extra candle glow halo (`RendererInfo.txt` now matches 100%).
3. **Unfiltered Retail Golden Oracle (`OBLIVION_D3D_FFDUP=0`) (Fixed in `viblivion-qa`):** `oblivion-host` previously enabled `OBLIVION_D3D_FFDUP=1` by default, stripping a duplicate Fixed-Function pass on Retail so the player's hair looked warm brown on Retail while unmodified Retail actually renders dark teal (`f00805` Retail RGB `(4.5, 19.6, 18.8)` == `viblivion` RGB `(4.5, 19.6, 18.8)`). Setting `OBLIVION_D3D_FFDUP=0` and `OBLIVION_STATE_EVERY=1` made Retail a truthful oracle and surfaced when Retail and `viblivion` genuinely match.

With those test-harness discrepancies resolved (`Run #3` Retail vs `Run #6` `viblivion`), **one concrete, reproducible `viblivion` rendering discrepancy** stands out clearly, alongside **three documented behavioral/upstream differences**:

- **[PR Candidate #1 — Real `viblivion` Regression]** **1-pixel top-edge clip on all three HUD Status Bars (`y=431`, `440`, `449` + Health fill `y=432`):** Across every frame (`f00805`..`f01689`), `viblivion` drops the top scanline of the Health (`y=431`), Magicka (`y=440`), and Fatigue (`y=449`) end-caps (`max_d = 151..191` at `x=46..47`), plus the topmost row of the Health bar fill (`(75, 432)`, `max_d = 94..101`), while rows immediately below (`433..437`, `441..445`, `450..454`) match Retail within `0..2` RGB with zero vertical shift. Reproducible standalone with no QA harness.
- **[Upstream / Vanilla Oblivion Bug — NOT a `viblivion` Regression]** **Hair alpha-layer sort flip at grazing angles (`f01399`, `f01445`):** Both Retail and `viblivion` render identical dark-teal hair on `f00805`, `f01261`, `f01307`, `f01629`, `f01689` and warm golden-brown on `f01353`; on `f01399`/`f01445`, a `~0.2°` chase-camera angle difference flips vanilla Oblivion's overlapping hair sort order so Retail switches back to teal 1 step earlier than `viblivion`.
- **[Intentional `viblivion` Feature — Documented]** **Simultaneous HDR + Bloom** (`Renderer.cpp:1398` vs Retail/harness `!bHDR`).
- **[Physics / Real-Time Timing Variance — Documented]** **Subtle mid-turn 3rd-person chase-camera lag (`+0.23..+1.54 px` theoretical, `+1..+3 px` measured)** due to discrete `62.5 Hz` Euler damping vs unlocked `~1000 Hz` integration in `PlayerCharacter::UpdateChaseCamera` (`PlayerCharacter.cpp:8623`), plus wall-clock vs fixed-16 ms candle/fireplace flame flicker phase.

---

## 2. Verified Binaries & Scenario Baseline

| Component | Version / Tag | SHA-256 | Notes |
| --- | --- | --- | --- |
| Retail 32-bit `Oblivion.exe` | `1.2.0416` | `A8F313845C1545E9A60E1E995961EEF4C033115DA9443F6D756341DF3C2B7DC6` | Steam `Oblivion.exe`, `OBLIVION_D3D_FFDUP=0`, `OBLIVION_FRAME_MS=16` |
| 64-bit Vulkan `Oblivion64.exe` | `v0.0.2` (`dev-904f7c3`) | `B7543628DBF17B13BCD0DC4E9DC3180296B2E2E08CB26D064C9EFBC3CA5305CF` | Matches `viblivion` repo upstream (`cea03c6` local checkout) |
| Save `weye.ess` | Scenario start save | `4310669A8834650E27451A4DB572131D183375E9F3E7D976CB1528E7B2E9E4CA` | Player inside Weynon Priory (`000313B2` / `-1,-1`) |
| `RendererInfo.txt` | RTX 4090 / `BSSM_SV_2_A` | Identical shader config | `HDR: yes`, `Bloom lighting: no`, `2.0 hair: yes`, `Shader Package: 13` |

---

## 3. Quantitative Before / After Results

### 3.1 Semantic State Track Alignment

| Metric | Before (`Run #2` vs `Run #1`) | Final (`Run #3` vs `Run #6`) | Outcome |
| --- | --- | --- | --- |
| Alignment basis | `world_frame` (1/60s, coarse 45°) | `world_frame` (`0.016s`, 16 Retail transitions + post-`Heading` `+1`) | Exact cadence match |
| `shared_samples` | `9` | `17` (all Retail yaw transitions matched) | 100% turn coverage |
| `max_frame_gap_used` | `0` | `0` | Zero-frame alignment |
| `max_pos_drift` | `0.3923` units | `0.3923` units (`Harness.log` integer rounding) | Unchanged / expected |
| `max_yaw_drift` | `2.12478 rad` (`121.74°`) | `0.00865 rad` (`0.50°`, `Harness.log` integer rounding) | **Solved** (`-99.6%`) |
| `cell_mismatches` / `mode_mismatches` | `0` / `0` | `0` / `0` | Exact |
| State `findings` | `1` (`max_yaw_drift` violation) | `0` (`[]`) | **Green** |

### 3.2 Visual Diff Metrics Across All 11 Shots

| Frame | Before (`Run #2 vs #1`) SSIM / MAD / Tile RMSE | Intermediate (`Run #3 vs #5`, `7 ms` lead) SSIM / MAD / Tile RMSE | Final (`Run #3 vs #6`, `16 ms` lead) SSIM / MAD / Tile RMSE | Final `compass_dx` / `upper_scene_dx` | Primary Residual Cause in `Run #3 vs #6` |
| --- | --- | --- | --- | --- | --- |
| `f00805` | `0.9694` / `4.68` / `34.94` | `0.9809` / `1.50` / `12.38` | **`0.9812`** / `1.42` / `12.37` (`MATCH`) | `+0` / `+0 px` | Candle flame flicker + 1-px HUD health bar top edge (`(46,431)` `max_d=160`, `(75,432)` `max_d=94`) |
| `f01261` | `0.4937` / `14.96` / `138.41` | `0.6549` / `6.04` / `32.39` | **`0.8661`** / `2.88` / `22.31` | `+0` / `+1 px` | `+1 px` chase-camera lag + flame flicker + 1-px HUD health bar |
| `f01307` | `0.4124` / `19.99` / `159.17` | `0.6404` / `6.35` / `89.56` | **`0.7006`** / `4.91` / `51.77` | `+0` / `+3 px` | Mid-turn chase-camera integration (`1000 Hz` vs `62.5 Hz`) + fireplace flicker |
| `f01353` | `0.4082` / `18.46` / `122.46` | `0.5611` / `7.67` / `42.54` | **`0.6322`** / `6.04` / `39.70` | `+0` / `+3 px` | Mid-turn chase-camera integration + HUD health bar (`Hair` golden-brown matches in both) |
| `f01399` | `0.3321` / `27.17` / `146.29` | `0.6736` / `6.14` / `63.49` | **`0.7845`** / `4.42` / `63.39` | `+0` / `+2 px` | Vanilla `Hair` sort flip (`max_diff=253`: Retail teal vs `viblivion` brown) + chase lag + flame |
| `f01445` | `0.3465` / `23.98` / `102.69` | `0.6615` / `7.27` / `54.02` | **`0.7504`** / `5.64` / `54.03` | `+0` / `+2 px` | Vanilla `Hair` sort boundary + chase lag + flame flicker |
| `f01491` | `0.3612` / `24.64` / `106.57` | `0.6212` / `7.60` / `43.92` | **`0.7808`** / `5.18` / `32.55` | `+0` / `+1 px` | `+1 px` chase-camera lag + flame flicker |
| `f01537` | `0.3490` / `22.83` / `146.78` | `0.6343` / `6.62` / `47.98` | **`0.7614`** / `4.81` / `36.74` | `+0` / `+2 px` | `+2 px` chase-camera lag + flame flicker |
| `f01583` | `0.4237` / `17.72` / `151.77` | `0.6780` / `5.66` / `43.83` | **`0.7818`** / `4.15` / `35.85` | `+0` / `+1 px` | `+1 px` chase-camera lag + HUD health bar |
| `f01629` | `0.4332` / `19.47` / `164.61` | `0.7751` / `4.00` / `48.34` | **`0.7970`** / `3.74` / `39.92` | `+0` / `+2 px` | `+2 px` chase-camera lag + fireplace flicker |
| `f01689` | `0.4538` / `18.08` / `157.44` | `0.9826` / `1.94` / `29.59` | **`0.9850`** / `1.52` / `29.56` | `+0` / `+0 px` | Candle flame flicker + 1-px HUD health bar top edge (`(46,431)` `max_d=176`, `(75,432)` `max_d=101`) |

---

## 4. Draft PR-Ready Reproduction Packages (Standalone — No `viblivion-qa` Required)

### Draft PR Package 1 — Fix 1-Pixel HUD Status-Bar Top-Edge Clip in Vulkan RHI

- **Classification:** Confirmed `viblivion` regression vs Retail 32-bit `Oblivion.exe` (`1.2.0416`)
- **Affected Build:** `viblivion v0.0.2` (`dev-904f7c3`, `Oblivion64.exe` SHA256 `B7543628DBF17B13BCD0DC4E9DC3180296B2E2E08CB26D064C9EFBC3CA5305CF`)
- **Observed Symptom:**
  At a true unscaled `640x480` render target (no OS DPI virtualization or swapchain scaling), **every independent HUD status-bar primitive** (9 px vertical spacing: Health `y=431`, Magicka `y=440`, Fatigue `y=449`, plus the nested Health inner fill quad at `y=432`) loses its own topmost 1-pixel scanline compared to Retail D3D9, while every texel row immediately below remains unshifted and matches Retail within `0..5` RGB:
  - Outer **bar bracket quad** top border (`x=46`, `f00805`):
    - Health `y=431`: Retail `(199, 195, 160)` vs `viblivion` `(45, 35, 21)` (`max_d = 160`; `x=47` `max_d = 166`)
    - Magicka `y=440`: Retail `(201, 196, 161)` vs `viblivion` `(59, 45, 27)` (`max_d = 151`; `x=47` `max_d = 164`)
    - Fatigue `y=449`: Retail `(195, 192, 159)` vs `viblivion` `(18, 17, 12)` (`max_d = 177`; `x=47` `max_d = 191`)
    - Bracket rows immediately below (`y=432..437`, `y=441..446`, `y=450..455`) match at identical Y coordinates (`max_d = 0..5`).
  - Nested **inner Health fill quad** (`x=75`, inset 1 px inside the bracket):
    - `y=432` (top scanline of fill quad): Retail `(216, 113, 105)` (bright red fill) vs `viblivion` `(122, 109, 79)` (dark top frame border underneath, `max_d = 94` on `f00805`; `max_d = 101` on `f01689`)
    - `y=433..437`: match Retail within `0..2` RGB (`(226,110,101)` .. `(146,85,74)`).
    - Magicka fill (`y=441..445`) & Fatigue fill (`y=450..454`) match within `0..1` RGB (minor `max_d = 18` at `y=446`).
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
     [Display]
     bFull Screen=0
     iSize W=640
     iSize H=480
     [BlurShader]
     bUseBlurShader=0
     [BlurShaderHDR]
     bDoHighDynamicRange=1
     ```
  3. Run `Oblivion64.exe` once and compare `HarnessShot_1.png` against Retail 32-bit `Oblivion.exe` (`640x480` windowed, HDR on, same cell/save) at `(46..47, 431/440/449)` and `(75, 432..437)`.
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
    Because **each independent HUD quad** (outer bracket `y=431/440/449` and nested inner fill `y=432`) loses its own topmost 1-px row while leaving rows immediately below unshifted (`432..437`), global viewport Y-translation or UI scaling error is ruled out. Instead, per-primitive top-edge rasterization (D3D9 `-0.5f` pixel-center convention vs. Vulkan top-left tie-breaking, or per-element `VkRect2D` scissor top-edge rounding) drops the topmost horizontal scanline of each quad.
- **Verification / Acceptance Criteria for Fix:**
  1. Re-capture at true unscaled `640x480` (`HarnessShot_1.png`) after the RHI fix: assert outer-bracket top pixels `(46, 431)`, `(46, 440)`, `(46, 449)` match Retail's bright gold frame (`max_d <= 8`) and `(75, 432)` shows bright red Health fill (`R > 200`, `max_d <= 8` vs Retail) **without** shifting rows `y=432..455` downward or clipping bottom scanlines (`y=437`, `446`, `455`, and adjacent bottom edges).
  2. Multi-resolution non-regression check: re-verify HUD bar brackets & fills at `1280x720` and `1920x1080` against Retail so any `VkDraw.cpp` / `VkFixedFunction.cpp` subpixel adjustment preserves integer-scaled UI edges cleanly across resolutions.
  3. Confirm `s_look_around` `f00805` has zero HUD diff boxes (`box (0,400,144,80)` max_diff drops below threshold).

---

### Draft PR Package 2 — Vanilla Oblivion `FaceGenHair` Overlapping-Layer Depth-Sort Sensitivity (Not a `viblivion` Regression)

- **Classification:** Inherited vanilla Oblivion behavior (also occurs identically in unmodified Retail 32-bit `Oblivion.exe` `1.2.0416`); **NOT a `viblivion` regression**. Useful only as an optional upstream bug report / documentation note.
- **Observed Behavior:**
  - Unmodified Retail `Oblivion.exe` (`OBLIVION_D3D_FFDUP=0`, `Run #3`) and `viblivion` (`Run #6`) **both** render dark-teal hair at `f00805` (`Retail (4.5, 19.6, 18.8)` == `viblivion (4.5, 19.6, 18.8)`), `f01261`, `f01307`, `f01629`, and `f01689`, and **both** render warm golden-brown hair at `f01353` (`Retail (104.5, 57.1, 24.0)`, `viblivion (86.3, 47.5, 21.8)`).
  - Previously, `oblivion-host`'s stand-in `d3d9.dll` masked out Retail's duplicate Fixed-Function hair draw (`OBLIVION_D3D_FFDUP=1` by default), making Retail artificially appear golden-brown on `f00805` while `viblivion` matched true unmodified Retail.
  - On `f01399` and `f01445`, the tiny `~0.2°` mid-turn chase-camera angle difference (`UpdateChaseCamera` high-FPS vs `62.5 Hz`) flips a near-equal-depth alpha sort tie in the overlapping hair layers (`src/BSShader/HairShader.cpp`), so Retail switches back to dark-teal (`(15.4, 17.2, 14.0)`) on `f01399` while `viblivion` still draws golden-brown (`(49.6, 28.9, 15.0)`).
- **Why Included:** Prevents future testers from filing false-positive `viblivion` bug reports on `weye.ess` dark-teal hair (`f00805`) or `f01399` sort transitions.

---

### Draft PR Package 3 — Documented Intentional Feature & Timing Variance

1. **Simultaneous HDR + Bloom (`Renderer.cpp:1398`):**
   - `viblivion` enables `BSShaderManager::bBlurShader` alongside `BSShaderManager::bHDR` when `bUseBlurShader=1` (vanilla default), whereas Retail forces `bBlurShader = !bHDR && ...` (`Renderer.cpp:1400`).
   - Any automated A/B harness comparing HDR screenshots must explicitly set `[BlurShader] bUseBlurShader=0` unless specifically testing `viblivion`'s simultaneous HDR+Bloom extension.
   - Note that `FpsUnlock.cpp:1251` (`Bloom <0|1>` harness command) still gates on `!BSShaderManager::bHDR`, while `Renderer.cpp:1398` ignores it at startup.
2. **Unlocked-FPS Chase Camera Integration (`PlayerCharacter.cpp:8623`):**
   - `UpdateChaseCamera` computes `chaseDelta *= fChase3rdPersonXYMult (4.0f) * appTimer.GetSeconds()`.
   - Discrete `62.5 Hz` stepping in Retail (`(1 - 0.064)^k`) damps slightly faster than `~1000 Hz` continuous integration (`e^{-4t}`) during rapid mouse turns, predicting `+0.23 px` at `f01261` and `+1.45..+1.54 px` mid-turn (`f01307..f01583`), returning to `+0.00..+0.06 px` when stationary (`f00805`, `f01689`).
3. **Animated Flame Flicker Phase:** Candle (`f00805`, `f01261`, `f01689`) and hearth fire (`f01307`, `f01629`) advance texture/light flicker via wall clock rather than Retail's fixed `16 ms` step count.

---

## 5. Companion WebUI Overhaul & Verification

In addition to fixing the A/B harness parity, `viblivion-qa` was updated so live game execution vs saved-capture inspection is explicit and unambiguous:
- Added background worker heartbeat telemetry (`worker_heartbeats` table + 5s daemon heartbeat thread + `/api/health` / `/api/active` status) and live `Worker: Idle / Running #N (stage) / Offline` pill in the topbar.
- Added atomic `scenario_ab_test` workflow (checks Retail oracle freshness via `oracle_fingerprint` v2, runs Retail if missing/stale, runs `viblivion` against the selected build, then diffs both).
- Split **Live Queue** (`views/live.js`) into **Run Live Test (Launches Real Game Binaries)** vs collapsible **Maintenance & Re-Diff Tools (Advanced)**, added target build selector & `▶ Run A/B Test` launcher on **Scenarios**, and labeled **Compare** (`Saved Captures (Offline Inspector)`) with a `▶ Re-run Scenario Live` action.
- Verified with headless Microsoft Edge CDP across `#overview`, `#scenarios`, `#live`, `#compare?baseline=3&candidate=6`, and `#builds`: **0 JavaScript runtime/console errors** (1 browser default `404` on `/favicon.ico`), `#worker-pill` rendered `Worker: Idle`, and screenshots confirmed clean dark-mode layout.
