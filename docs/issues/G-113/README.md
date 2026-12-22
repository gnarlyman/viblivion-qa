# G-113: Widespread Extreme Brightness / Over-Exposure Audit (Stacked `HDR + Bloom` on Vanilla INIs, Interior `fAlphaAddInterior=0.50`, High-FPS Eye Adaptation & Midnight Window Glow)

| Field | Value |
|---|---|
| **ID** | `G-113` |
| **Domain** | Game Issue (`viblivion`) — ImageSpace / Shader Config (`4dcc07ff`), `HDRShader` Eye Adaptation (`HDR006.pso`), & RHI `X8R8G8B8` Opaque Alpha (`Bug B`) |
| **Category / Title** | Widespread Extreme Brightness / Over-Exposure Audit (Stacked `HDR + Bloom` on Existing & Default `Oblivion.ini`, Interior `fAlphaAddInterior=0.50`, High-FPS Eye Adaptation & `G-112`/`G-109` Window Glow) |
| **Status** | **Open** [fork #9](https://github.com/gnarlyman/viblivion/pull/9) (`26d9fd5`). The fork changes HDR and Bloom defaults, eye adaptation at 240 Hz and opaque alpha with MSAA. |
| **Earlier tests** | The initial `7770ce6` investigation used 22 controlled runs. |
| **Tested Builds** | Retail `Oblivion.exe 1.2.0416` (`Oblivion.unpacked.exe`) vs clean `origin/main` `58815c5` (`build_id=121`, `E:\ViblivionQA\builds\main-58815c5\Oblivion64.exe`) vs local prototype `g113-proto-1` |
| **Related Issues** | [`G-99`](../G-99/README.md) (`Bug A` & `Bug B`), [`G-112`](../G-112/README.md), [`G-109`](../G-109/README.md), [`G-20`](../G-20/README.md) ([PR #54](https://github.com/new-coke/viblivion/pull/54)), [`G-80`](../G-80/README.md) ([PR #91](https://github.com/new-coke/viblivion/pull/91)) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

---

## Executive Verdict

> **User Report:** *"re grass issue, i wonder if that bloom issue is more widespread, things are insanely bright sometimes. need that further investigated."* — alongside [`G-112`](../G-112/README.md) ([`skingrad_mages_guild_midnight_window.jpg`](../G-112/skingrad_mages_guild_midnight_window.jpg) at `GameHour = 0.9535`, `234.0 FPS`), [`G-109`](../G-109/README.md) (`WeynonPrioryChapel` windows), and intense high-bloom blowout on **Imperial City Market District noon cobblestone roads**.

**Four concrete conclusions from code/shader disassembly, `Oblivion.esm` inspection, and 22 Retail-vs-`viblivion` runs:**

1. **YES — `G-99 Bug A` (`4dcc07ff` stacked `HDR + Bloom`) causes severe, game-wide over-exposure on EVERY Retail/vanilla `Oblivion.ini`, NOT just fresh omitted-key INIs and NOT just grass:**
   - Retail `Oblivion_default.ini` (lines `501–516`) enables `bDoHighDynamicRange=1` and **omits** `bUseBlurShader`, relying on `Renderer::bUseBlurShader("bUseBlurShader:BlurShader", true)` (`src/TESShared/Renderer.cpp:1745`) plus `!BSShaderManager::bHDR` to keep Bloom disabled at runtime — and **Retail persists `bUseBlurShader=1` to `Oblivion.ini` on exit** (verified read-only in the user's `Documents\My Games\Oblivion\Oblivion.ini`: line `735` `bDoHighDynamicRange=1`, line `750` `bUseBlurShader=1`, line `130` `iMultiSample=4`).
   - Because `viblivion` (`58815c5`) removed `!BSShaderManager::bHDR` (`Renderer.cpp:1401`, `Main.cpp:6311`, `VideoMenu.cpp:1545, 1687`, `FpsUnlock.cpp:1257`), **every player with an existing vanilla `Oblivion.ini` (or a default INI)** runs `HDR004.pso` (`alpha = 1.0` across 100% of pixels) straight into `BlurShader_P20` (`ISBLUR2000.pso` -> `ISBLUR2003.pso`), plus forced `AddSelfIllumAlphaPass` on 3D meshes (`BSShaderPPLightingProperty_Passes_2x.cpp:479, 612`).
   - **Why `fAlphaAddInterior=0.50` makes bright objects nuclear white while exteriors wash out stone & snow:** In `ISBLUR2000.pso` (`shaderpackage013.sdp`), `r0.w = (saturate(0.60R + 0.73G + 0.80B) * fAlphaAddInterior)^2 + srcAlpha * fAlphaAddExterior`. With `srcAlpha = 1.0` from `HDR004.pso`, dark shadows get `+20%` (`fAlphaAddExterior=0.20`) and mid/bright pixels (`>= 0.47` intensity) receive **`+45%` (`0.25 + 0.20`) blurred additive blowout**!
   - **Measured impact on `b121` VanillaINI (`HDR=1, bUseBlurShader=1`) vs Retail `1.2.0416` (`y < 400` non-HUD, `640x480`):**
     - **IC Market District noon cobblestone road** ([`s_g113_ic_hires_fps`](../../../scenarios/scripts/s_g113_ic_hires_fps.txt) `f02160`): **`MD = [+22.75, +29.29, +30.61]`** RGB, Luma **`130.75 -> 158.24`**, clipped white (`>=250`) **doubles (`19.46% -> 39.26%`)**, erasing cobblestone mortar into solid white (`vis = 52.54%` across the IC scenario).
     - **Bruma Main Entrance noon snow** (`f03150`): **`MD = [+34.08, +33.89, +32.87]`** RGB, clipped white **2.48x (`5.78% -> 14.32%`)**.
     - **Skingrad Mages Guild midnight circular window (`G-112`)** (`f02066`): **`MD = [+21.43, +18.32, +11.94]`**, clipped white **`15.87% -> 20.67%`**, and with equipped torch + tableware (`f05566`): **`MD = [+24.26, +21.76, +15.67]`**, clipped white **`26.72% -> 36.53%`**.
     - **Weynon Priory Chapel windows (`G-109`)** (`f03492`): **`MD = [+22.39, +21.67, +14.76]`**, clipped white **3.60x (`2.55% -> 9.17%`)**.
     - **Lake Rumare noon water reflection** (`f04296`): **`MD = [+13.61, +13.63, +14.18]`**, milky haze across dark stone reflections (`Luma 72.31 -> 86.00`).
     - *(Checking only `!GetPrivateProfileStringA("BlurShader", "bUseBlurShader", ...)` is **insufficient** because existing vanilla INIs already contain `bUseBlurShader=1` on disk!)*

2. **Findings on `G-112` (`SkingradMagesGuild` Midnight Window) & `G-109` (`WeynonPrioryChapel` Blue Windows):**
   - **Neither `G-112` nor `G-109` is an `ExtraEmittance` (`XEMI`) day/night bug or an `RGB/BGR` channel swap.** `Oblivion.esm` confirms both interior cells have **`XEMI count = 0`** (`SkingradMagesGuild` `0x00027D57` uses static architecture/glow maps + static interior lights; `WeynonPrioryChapel` `0x000260DE` uses `PrioryChapelInterior.NIF`, `XEMI = False`).
   - **Retail `1.2.0416` (`run_1`) renders the Skingrad circular window and wall alcoves bright golden-yellow at `12:57 AM` (`GameHour = 0.9535`) identically to noon (`12:00`)** (`Retail noon - midnight MD = [-0.37, -0.30, -0.12]` RGB), and renders Weynon Priory Chapel windows bright cyan-blue at noon, sunset, and midnight (`Retail midnight - noon MD = [+1.74, +1.45, +0.57]`).
   - **What creates the blazing white nuclear washout in [`skingrad_mages_guild_midnight_window.jpg`](../G-112/skingrad_mages_guild_midnight_window.jpg) (`G-112`) and on chapel stone arches (`G-109`) is strictly `HDR + Bloom` stacking (`fAlphaAddInterior=0.50`)**: disabling unintended Bloom (`g113-proto-1` VanillaINI) lifts `s_g113_window_emittance` visual parity from **`58.91%` (`worst = 52.76%`)** to **`94.34%` (`worst = 90.97%`, `+35.43 pp`)**, matching Retail's golden stained-glass filigree and cyan chapel mullions cleanly.

3. **New High-FPS Over-Exposure Defect Discovered & Fixed (`HDR006.pso` FP16 Luminance Quantization Stall at `240 Hz`):**
   - With `bUseBlurShader=0` (`HDR-Only`), `1080p`-mode (`1850x1041` capture) `HDRShader` shows **no PR #54 downsample regression** and preserves clean cobblestone mortar (`f02160` full-frame `>=250 = 22.38%` vs `480p` `21.73%`; horizontal-FOV `Vert-` framing drops wide-scene average Luma slightly `130.32 -> 124.16`, giving minor `+0.66` to `+3.0` RGB center tone-map lift).
   - **However, testing `60 Hz` vs `240 Hz` uncovered a real high-FPS eye-adaptation bug in `HDRShader` (`HDRShader.cpp:848, 857` & `BSTextureManager.cpp:179–180`):** `g_spHDRLuminanceTexture` ping-pong targets use `1x1 D3DFMT_A16B16G16R16F` (`0x71`, 10-bit mantissa). At `240 Hz`, per-frame `HDR006.pso` lerp step `w = 1 - pow(0.7, 15/240) = 0.0220` (`c0.z = dt * 15.0f = 0.0625`) loses precision and **stalls ~1.5–2% below target on dark-to-bright transitions** (causing `+2.2 to +2.8` RGB lingering over-exposure on IC noon cobblestones `ic_noon` & `adapt_4.0s` at `240 Hz` vs `60 Hz`: `MD = [+2.23, +2.76, +2.78]`) and stalls high on bright-to-dark transitions (`skingrad_mid` `1080p` `240-60 MD = [-3.10, -2.60, -1.90]`).
   - **Fix in `g113-proto-1`:** Upgrading `g_spHDRLuminanceTexture` to `32-bit float` (`0x74 = D3DFMT_A32B32G32R32F` / `VK_FORMAT_R32G32B32A32_SFLOAT` via `HDRShader::GetLuminanceFormat()`) eliminates the `240 Hz` IC noon/adaptation exposure drift completely: `240-60` `ic_road_noon` drops **`[+2.17, +2.69, +2.71] -> [+0.02, +0.02, +0.02]`**, `adapt_0.9s` **`[+2.00, +2.46, +2.47] -> [+0.03, +0.02, +0.02]`**, and `adapt_4.0s` **`[+2.23, +2.76, +2.78] -> [+0.11, +0.12, +0.11]`** (`vis = 98.11%`).

4. **Unified Prototype Fix `g113-proto-1` ([`proposed_fix.diff`](proposed_fix.diff)) Restores Retail Parity Across ALL Paths (Including `G-99 Bug B` `Bloom=1 + MSAA=4`):**
   - Suppresses Bloom whenever HDR is active on both omitted and existing vanilla `Oblivion.ini` files (`bUseBlurShader=1` persisted by Retail) — **while preserving an explicit opt-in `[BlurShader] bBlurWithHDR=1`** (`RendererInfo.txt`: `High dynamic range: yes | Bloom lighting: yes`), keeping HDR + AA freely combinable, restoring `HDRShader` FP32 eye adaptation at `240+ Hz`, and fixing `X8R8G8B8 -> A8R8G8B8` opaque alpha (`G-99 Bug B`) including `VkDraw.cpp`'s `VK_COLOR_COMPONENT_A_BIT` mask guard.
   - **Verified on `g113-proto-1` (`pe_audit.ok = True`, `640x480`):**
     - Existing VanillaINI (`HDR=1, bUseBlurShader=1, MSAA=4`): **`Bloom lighting : no`**, IC Market `vis` **`52.54% -> 95.59%`** (omitted-key **`97.40%`**, `0.0` pixel diff vs `bUseBlurShader=0` on all 5 exterior shots), Window Emittance `vis` **`58.91% -> 94.34%`**.
     - `HDR=0, Bloom=1, MSAA=4` (`Bug B`): IC Market `vis` jumps **`63.36% -> 98.35%`** (`worst 60.73% -> 97.90%`, `ic_road_noon MD = [-13.76, -13.65, -13.11] -> [+0.18, +0.19, +0.03]`).

---

## Visual Evidence (Before vs After Retail Comparison Plates)

### 1. Imperial City Market District Noon Cobblestone Road (`G-113` User Repro)
Clean zero-NPC view in `ICMarketDistrict01` (`fw 00038EEE 1`, `set gamehour to 12`) from [`s_g113_ic_hires_fps`](../../../scenarios/scripts/s_g113_ic_hires_fps.txt) (`f02160`). Under `b121` with an existing vanilla `Oblivion.ini`, stacked HDR+Bloom washes out cobblestone mortar joints across the road into solid clipped white (`>=250: 39.3%` vs Retail `19.5%`, `MD=[+22.75, +29.29, +30.61]`). `g113-proto-1` suppresses unintended Bloom and restores crisp stone crevices matching Retail (`MD=[-0.79, -1.04, -1.19]`, `vis=95.59%` / `97.40%`):

![G-113 Imperial City Market Noon Cobblestone Road Before and After](g113_ic_market_noon_before_after.png)

### 2. Interiors — `G-112` (`SkingradMagesGuild` Midnight Window & Torch/Tableware) & `G-109` (`WeynonPrioryChapel`)
From [`s_g113_window_emittance`](../../../scenarios/scripts/s_g113_window_emittance.txt) (`f02066`, `f03492`) and [`s_g113_brightness_matrix`](../../../scenarios/scripts/s_g113_brightness_matrix.txt) (`f05566`). Retail `1.2.0416` (`left`) already renders both static glow-mapped windows identically bright across day and night; `b121` VanillaINI (`middle`) applies `ISBLUR2000.pso` with `fAlphaAddInterior=0.50`, blowing out Skingrad's stained-glass petal filigree, ceramic plates, stone pillars, and Weynon Chapel's window arches (`>=250` white **3.6x** on chapel). `g113-proto-1` (`right`) restores Retail interior contrast (`vis=94.34%`):

![G-113 G-112 G-109 Interior Window Emittance and fAlphaAddInterior Blowout](g113_interiors_g112_g109_before_after.png)

### 3. Exteriors — Bruma Noon Snow & Lake Rumare Water Reflections
From [`s_g113_brightness_matrix`](../../../scenarios/scripts/s_g113_brightness_matrix.txt) (`f03150`, `f04296`). On snowy ground (`+34.08/+33.89/+32.87` RGB, `>=250` **2.5x**) and sunlit water/dark tower reflections (`+13.61/+13.63/+14.18` RGB), `b121` VanillaINI wraps bright snow, fists, and water highlights in a harsh white haze; `g113-proto-1` matches Retail (`MD <= 0.90` RGB):

![G-113 Exterior Snow and Water Glare Blowout Before and After](g113_exterior_snow_water_before_after.png)

### 4. `Bug B` (`Bloom=1 + MSAA=4` Opaque Alpha), `240 Hz` FP32 Eye Adaptation Fix & `1080p`-Mode Parity
Top row (`HDR=0, Bloom=1, MSAA=4`, IC Market noon): `b121` loses the `0.20` diffuse bloom lift (`MD=[-13.76, -13.65, -13.11]`), while `g113-proto-1` restores Retail brightness (**`vis=98.35%`**, `MD=[+0.18, +0.19, +0.03]`). Bottom row: `16x` amplified `240 Hz - 60 Hz` diff at `adapt_4.0s` (`f03048`) shows `b121`'s FP16 eye-adaptation stall across the cobblestone road (`MD=[+2.23, +2.76, +2.78]`, cyan-teal error) eliminated by `g113-proto-1`'s FP32 luminance buffer (`MD=[+0.11, +0.12, +0.11]`), plus `1080p`-mode (`1850x1041`) `@ 240 Hz` `HDR-Only` rendering cleanly without cobblestone blowout:

![G-113 Bug B Bloom MSAA4, 240Hz FP32 Adaptation Fix, and 1080p 240Hz Parity](g113_bloom_msaa4_and_1080p_240hz.png)

---

## Quantified Over-Exposure Matrix (`b121` vs Retail `1.2.0416` vs `g113-proto-1`)

All runs executed in isolated QA sandboxes (`E:\ViblivionQA\scratch\g113\qa_env`) against Retail `1.2.0416` (`Oblivion.unpacked.exe`) with `y < 400` non-HUD scene statistics (`Luma = 0.299R + 0.587G + 0.114B`, `>=250` = % clipped white pixels, `MD = mean(cand - retail) RGB`).

### A. Scenario Visual Parity Summary (`640x480`, `MSAA=4` on `viblivion`)

| Scenario (Shots) | Retail vs `b121` VanillaINI (`HDR=1, Bloom=1`) | Retail vs `b121` `HDR-Only` (`Bloom=0`) | Retail vs `g113-proto-1` VanillaINI (`HDR=1, Bloom=1`) | Retail vs `g113-proto-1` Omitted `bUseBlurShader` |
|---|---|---|---|---|
| **`s_g113_ic_hires_fps`** (6 shots) | `Bloom=yes`<br>`head=72.08%`, `vis=52.54%`, `worst=48.50%` | `Bloom=no`<br>`head=94.87%`, **`vis=97.46%`**, `worst=96.06%` | **`Bloom=no`**<br>`head=93.93%`, **`vis=95.59%`**, `worst=85.20%`* | **`Bloom=no`**<br>`head=94.84%`, **`vis=97.40%`**, `worst=96.05%` |
| **`s_g113_window_emittance`** (5 shots) | `Bloom=yes`<br>`head=78.76%`, `vis=58.91%`, `worst=52.76%` | `Bloom=no`<br>`head=96.81%`, **`vis=94.34%`**, `worst=90.97%` | **`Bloom=no`**<br>`head=96.81%`, **`vis=94.34%`**, `worst=90.97%` | — |
| **`s_g113_brightness_matrix`** (5 shots) | `Bloom=yes`<br>`head=68.45%`, `vis=45.30%`, `worst=32.20%` | `Bloom=no`<br>`head=82.50%`, `vis=72.75%`, `worst=48.33%`** | **`Bloom=no`**<br>`head=82.58%`, `vis=72.90%`, `worst=48.22%`** | — |
| **`s_g113_ic_hires_fps` (`Bloom=1, HDR=0, MSAA=4` `Bug B`)** | `HDR=no, Bloom=yes`<br>`head=78.14%`, `vis=63.36%`, `worst=60.73%` | — | **`HDR=no, Bloom=yes`**<br>**`head=95.64%`**, **`vis=98.35%`**, **`worst=97.90%`** | — |

*\*`proto_vanilla_60` vs `proto_omitted_60` pixel diff across all 5 exterior IC frames (`f02160`–`f03048`) is **0.0** (`max_abs = 0.0`); the lower `worst=85.20%` on `f04200` (`skingrad_mid`) reflects interior candle/firelight flicker timing (`0.947x` global RGB ratio), verified by `proto_omitted_60` hitting `97.40%` / `worst=96.05%`.*\
*\*\*On `s_g113_brightness_matrix` `f01960`, NPC `Rochelle Bantien` stepped into frame in `vib_run_5`/`6`/`14` due to `coc` schedule variance (`worst=48.22%`), motivating clean NPC-free `s_g113_ic_hires_fps` (`f02160`).*

### B. Per-Scene Over-Exposure Breakdown (`y < 400`, `640x480`)

| Scene (`Scenario @ Frame`) | Retail `1.2.0416`<br>`Luma` \| `>=250` | `b121` VanillaINI (`HDR+Bloom`)<br>`MD RGB` \| `Luma` \| `>=250` | `b121` `HDR-Only` (`Bloom=0`)<br>`MD RGB` \| `Luma` \| `>=250` | `g113-proto-1` VanillaINI<br>`MD RGB` \| `Luma` \| `>=250` |
|---|---|---|---|---|
| **IC Market Road Noon** (`ic_hires_fps @ f2160`) | `130.75` \| `19.46%` | **`[+22.75, +29.29, +30.61]`** \| `158.24` \| **`39.26%` (2.02x)** | `[-0.31, -0.46, -0.61]` \| `130.32` \| `19.11%` | **`[-0.79, -1.04, -1.19]`** \| `129.77` \| **`18.59%`** |
| **IC Market Road Midnight** (`ic_hires_fps @ f2640`) | `43.69` \| `0.00%` | **`[+8.82, +10.51, +17.17]`** \| `54.45` \| `0.07%` | `[+0.06, +0.04, -0.18]` \| `43.71` \| `0.00%` | **`[+0.06, +0.04, -0.18]`** \| `43.71` \| `0.00%` |
| **IC Night->Noon `0.2s` Flash** (`@ f2820`) | `147.92` \| `31.94%` | **`[+19.28, +23.77, +25.66]`** \| `170.57` \| **`47.05%`** | `[-0.17, -0.34, -0.52]` \| `147.61` \| `31.68%` | **`[-0.40, -0.64, -0.85]`** \| `147.33` \| **`31.48%`** |
| **IC Market Plaza & Steps** (`brightness @ f2272`) | `100.67` \| `12.36%` | **`[+22.55, +21.59, +22.60]`** \| `122.67` \| **`19.09%`** | `[+1.50, -0.53, -1.95]` \| `100.59` \| `12.29%` | **`[+1.49, -0.54, -1.96]`** \| `100.58` \| **`12.29%`** |
| **Bruma Snow Noon** (`brightness @ f3150`) | `119.37` \| `5.78%` | **`[+34.08, +33.89, +32.87]`** \| `153.20` \| **`14.32%` (2.48x)** | `[-0.03, -0.14, -0.34]` \| `119.23` \| `5.77%` | **`[+0.90, +0.84, +0.67]`** \| `120.20` \| **`5.63%`** |
| **Lake Rumare Water Noon** (`brightness @ f4296`) | `72.31` \| `11.03%` | **`[+13.61, +13.63, +14.18]`** \| `86.00` \| `13.63%` | `[+0.68, -0.05, -0.01]` \| `72.48` \| `10.88%` | **`[+0.56, -0.07, +0.07]`** \| `72.44` \| **`10.95%`** |
| **Skingrad Torch + Tableware** (`brightness @ f5566`) | `122.97` \| `26.72%` | **`[+24.26, +21.76, +15.67]`** \| `144.78` \| **`36.53%`** | `[+0.97, -0.05, +0.18]` \| `123.25` \| `26.16%` | **`[-1.11, -1.58, -0.80]`** \| `121.62` \| **`26.05%`** |
| **Skingrad Window Midnight (`G-112`)** (`window @ f2066`) | `101.14` \| `15.87%` | **`[+21.43, +18.32, +11.94]`** \| `119.67` \| **`20.67%`** | `[-3.53, -2.89, -1.07]` \| `98.27` \| `15.26%` | **`[-3.53, -2.89, -1.07]`** \| `98.27` \| `15.26%` |
| **Skingrad Window Noon** (`window @ f2394`) | `100.85` \| `15.83%` | **`[+20.54, +17.62, +11.64]`** \| `118.66` \| **`20.45%`** | `[+2.11, +1.91, +0.73]` \| `102.68` \| `16.19%` | **`[+2.11, +1.91, +0.73]`** \| `102.68` \| `16.19%` |
| **Weynon Chapel Noon (`G-109`)** (`window @ f3492`) | `76.08` \| `2.55%` | **`[+22.39, +21.67, +14.76]`** \| `97.18` \| **`9.17%` (3.60x)** | `[-0.54, -0.42, -0.14]` \| `75.65` \| `2.50%` | **`[-0.54, -0.42, -0.14]`** \| `75.65` \| **`2.50%`** |
| **Weynon Chapel Sunset (`G-109`)** (`window @ f3820`) | `74.26` \| `2.30%` | **`[+22.60, +21.88, +14.70]`** \| `95.53` \| **`7.85%` (3.41x)** | `[+2.89, +2.50, +1.08]` \| `76.71` \| `2.69%` | **`[+2.89, +2.50, +1.08]`** \| `76.71` \| `2.69%` |
| **Weynon Chapel Midnight (`G-109`)** (`window @ f4156`) | `77.52` \| `2.92%` | **`[+19.83, +19.70, +13.99]`** \| `96.61` \| **`9.07%` (3.11x)** | `[+0.43, +0.37, +0.18]` \| `77.89` \| `2.96%` | **`[+0.43, +0.37, +0.18]`** \| `77.89` \| `2.96%` |

*(Note: minor `±1–3` RGB deltas between `run_1` and `run_3`/`run_13` in Skingrad/Chapel are candle/fire flicker phase drift; `vib_run_3` and `vib_run_13` match each other to `0.00` pixel error.)*

### C. High-FPS (`240 Hz` vs `60 Hz`) & High-Res (`1080p`-mode vs `480p`) `HDR-Only` Audit

| Check (`s_g113_ic_hires_fps`) | `ic_road_noon` (`f2160`) | `ic_road_mid` (`f2640`) | `adapt_0.2s` (`f2820`) | `adapt_0.9s` (`f2862`) | `adapt_4.0s` (`f3048`) |
|---|---|---|---|---|---|
| **`b121` `480p` FP16 (`240 Hz - 60 Hz`)** (`run_17 - run_9`) | **`[+2.17, +2.69, +2.71]`** | `[+0.01, +0.02, +0.03]` | `[-0.27, -0.35, -0.38]` | **`[+2.00, +2.46, +2.47]`** | **`[+2.23, +2.76, +2.78]`** |
| **`b121` `1080p`-mode (`1850x1041`) FP16 (`240 - 60`)** (`run_11 - run_10`) | **`[+1.46, +1.83, +1.90]`** | `[0.00, 0.00, +0.01]` | `[+0.02, +0.02, +0.02]` | **`[+1.36, +1.70, +1.76]`** | **`[+1.52, +1.90, +1.96]`** |
| **`g113-proto-1` `480p` FP32 (`240 Hz - 60 Hz`)** (`run_16 - run_15`) | **`[+0.02, +0.02, +0.02]`** | `[+0.01, +0.02, +0.03]` | `[-0.87, -1.13, -1.22]` | **`[+0.03, +0.02, +0.02]`** | **`[+0.11, +0.12, +0.11]`** |

- **1080p vs 480p (`HDR-Only`, `vib_run_10` vs `vib_run_9`):** Although `Oblivion.ini` sets `iSize W=1920, iSize H=1080`, the bordered window fits the desktop work area at `1850x1041` (`RHI.log` swapchain `1850x1041`, aspect `1.777:1`). Full-frame `>=250` white clip on `ic_road_noon` is `22.38%` (`Luma=131.52`) vs `480p` `21.73%` (`Luma=134.36`), and central cobblestone ROI (`y 45–80%, x 30–70%`) has `Luma=210.34` vs `209.68` (`>=250: 59.53%` vs `51.58%`). Oblivion's constant `75°` horizontal FOV (`Vert-` cropping) excludes some upper bright sky/road in 16:9, lowering non-HUD scene average Luma (`124.16` vs `130.32`), which modestly boosts `HDR004.pso` tone-map exposure (`0.5 / AvgLum`). Overall PR #54 blur scaling (`512x512` at `1080p` / `256x256` at `480p`, symmetric `->256->64->16->4->1` pyramid) prevents any bloom ringing or over-concentration blowout.

---

## Root Causes (`file:line` & Shader Disassembly)

### 1. Unintended Stacked `HDR + Bloom` on Existing & Default `Oblivion.ini` (`4dcc07ff` + `ISBLUR2000.pso`)
- **INI / Config Trap (`src/TESShared/Renderer.cpp:1399–1410, 1745`):**
  - `Oblivion_default.ini` enables `[BlurShaderHDR] bDoHighDynamicRange=1` (line `501`) and **omits** `bUseBlurShader`, while `Renderer::bUseBlurShader("bUseBlurShader:BlurShader", true)` defaults to `true`. Retail `1.2.0416` keeps Bloom dormant via `!BSShaderManager::bHDR` and writes `bUseBlurShader=1` to `Oblivion.ini` on exit.
  - Because `viblivion` removed `!BSShaderManager::bHDR` in `Renderer::Init` (`Renderer.cpp:1401`), `Main::ApplyVideoSettings` (`Main.cpp:6311`), `VideoMenu::DoClick` (`VideoMenu.cpp:1545, 1687`), and `FpsUnlock::HarnessTick` (`FpsUnlock.cpp:1257`), **both** fresh default launches **and** every existing player's `Oblivion.ini` turn on `BSShaderManager::bBlurShader = true` alongside `bHDR = true`.
- **Shader Stacking Amplification (`HDR004.pso` + `ISBLUR2000.pso` / `ISBLUR2003.pso`):**
  - `HDR004.pso` writes opaque `alpha = 1.0` (`mov r0.w, c0.x`, `c0.x = 1.0`) across the entire frame before handing the tone-mapped buffer to `BlurShader_P20`.
  - `BlurShader_P20` (`ISBLUR2000.pso`, lines `284–286` of `BlurShader_P20.cpp`) computes:
    - `r1.x = saturate(0.60*R + 0.73*G + 0.80*B)`
    - `r0.w = (r1.x * c2.y)^2 + r0.w * c2.z` where `c2.y = g_fBlurAlphaAddInterior = 0.50` (`Renderer.cpp:1773`) and `c2.z = g_fBlurAlphaAddExterior = 0.20` (`Renderer.cpp:1778`).
    - Then `ISBLUR2002.pso` blurs that texture and `ISBLUR2003.pso` **adds `Src1 + Src0`** (`blendW = {1.0, 1.0}`). With `r0.w = 1.0`, every shadow receives `+0.20 * RGB` bloom glow, and every lit stone/snow/window pixel (`r1.x -> 1.0`) receives **`+0.45 * RGB`** (`0.25 + 0.20`) blurred additive light!
  - `BSShaderManager::bBlurShader = true` also forces `bSplit = true` (`BSShaderPPLightingProperty_Passes_2x.cpp:479`) and appends `AddSelfIllumAlphaPass` / `AddSelfIllumAlphaBlockPass` (`lines 612–618`), adding extra 3D render passes onto every non-tree object.

### 2. High-FPS Eye-Adaptation Quantization Stall (`HDR006.pso` + `1x1 FP16` Luminance Target)
- `HDRShader.cpp:599–611` sets `afTimingData[2] = clamp(BSShaderManager::GetTimer(1, 1) * 15.0f, 0.0f, 1.0f)` (`dt * 15.0f`) and `afHDRParam[2] = GetHDREyeAdaptSpeed()` (`0.7` exterior, `0.5` interior).
- `HDR006.pso` adapts `AvgLum` (`s1`, target) toward `Src0` (`s0`, saved `g_spHDRLuminanceTexture`):
  `w = 1.0 - pow(c1.z, c0.z)` -> `lrp r2.xyz, r0.w, r0, r1`.
- At `240 Hz` (`dt = 1/240s`, `c0.z = 0.0625`), `w = 1 - pow(0.7, 0.0625) = 0.02204` (`0.0853` at `60 Hz`). Because `HDRShader.cpp:853, 862` and `BSTextureManager.cpp:179–180` allocate `g_spHDRLuminanceTexture` as `D3DFMT_A16B16G16R16F` (`0x71`, 10-bit mantissa, `ULP ~ 0.00024` around `0.25..0.5` and `0.00049` around `0.5..1.0`), per-frame deltas `w * (target - prev)` fall below half an FP16 ULP **several percent short of equilibrium**, stalling dark->bright exposure slightly bright (`+2.2..+2.8` RGB at `240 Hz` vs `60 Hz`) and stalling bright->dark high (`-3.1` RGB at `1080p`).

### 3. `Bloom=1 + MSAA >= 2` (`HDR=0`) Darkening (`Bug B`, `X8R8G8B8 -> A8R8G8B8` Alpha)
- Under `HDR=0, Bloom=1, MSAA=4`, `Main::DrawWorld` renders to `4x MSAA D3DFMT_X8R8G8B8` and `W_StretchRect` resolves/copies into `1x D3DFMT_A8R8G8B8` (`TEX_MAIN_IMAGESPACE`). On `58815c5`, `W_Clear` writes `alpha = 0.0` (`VkDevice.cpp:1387`), `PrepareDraw` strips `VK_COLOR_COMPONENT_A_BIT` only by `d3dFormat == D3DFMT_X8R8G8B8` check (`VkDraw.cpp:869`), and `W_StretchRect` skips restoring opaque `alpha = 1.0` when `si.format == di.format` (`VkResources.cpp:1359, 1411`). `ISBLUR2000.pso` then evaluates `0.0 * fAlphaAddExterior = 0.0`, darkening exteriors by `-13.8` RGB (`vis = 63.36%`).

---

## Standalone `Oblivion64.exe` Reproduction Steps

*(Reproduces directly on standalone `Oblivion64.exe` `58815c5`/`b121` without `vibqa`, shim, or Retail binary.)*

1. **Ensure a vanilla/existing `Oblivion.ini` (`HDR + persisted Bloom`):** Use a normal Retail-generated `Documents\My Games\Oblivion\Oblivion.ini` (containing `[BlurShaderHDR] bDoHighDynamicRange=1` and `[BlurShader] bUseBlurShader=1`), or delete `Oblivion.ini` so a fresh default is created (`bDoHighDynamicRange=1`, `bUseBlurShader` omitted).
2. **IC Market Noon Cobblestone Blowout (`G-113`):** Launch `Oblivion64.exe`, start or load any game, open console (`~`), and run:
   - `coc ICMarketDistrict01` -> `fw 00038EEE 1` -> `set gamehour to 12` -> look down at the sunlit cobblestone road.
   - **Observed (`b121`):** Cobblestones and mortar crevices blow out into solid white glare; `RendererInfo.txt` shows both `High dynamic range : yes` and `Bloom lighting : yes`. Opening Video Settings and toggling Bloom **Off** immediately restores crisp stone mortar detail.
3. **Skingrad Midnight Window (`G-112`) & Weynon Chapel (`G-109`) Blowout:**
   - `coc SkingradMagesGuild` -> `set gamehour to 0.9535` -> walk upstairs facing the large circular stained-glass window; OR `coc WeynonPrioryChapel` -> face the altar windows.
   - **Observed (`b121`):** Because `fAlphaAddInterior=0.50`, stained-glass patterns, window pillars, and nearby stone walls bloom into over-exposed white halos until Bloom is turned off in Video Settings.
4. **Optional `Bug B` (`Bloom=1 + 4x AA` Darkening):** Set **HDR = Off**, **Bloom = On**, **Anti-Aliasing = 4x** in Options -> Video, return to `coc ICMarketDistrict01` (`fw 00038EEE 1`, `set gamehour to 12`): the scene renders `-13..-14` RGB darker than Retail `1.2.0416` (`X8R8G8B8 -> A8R8G8B8` resolve drops opaque alpha).

---

## Proposed C++ Fix & Prototype Verification (`g113-proto-1`)

Full patch saved at [`proposed_fix.diff`](proposed_fix.diff) across 12 files (`+237/-9` lines, compiled cleanly with `pe_audit.ok = True`, `forbidden_imports = []`):

1. **Stop Unintended HDR+Bloom on Existing & Default INIs while Preserving Opt-In:**
   - [`src/TESShared/Renderer.h`](proposed_fix.diff) & [`src/TESShared/Renderer.cpp`](proposed_fix.diff): Add `[BlurShader] bBlurWithHDR=false` (`Renderer::bBlurWithHDR`). In `Renderer::Init`, whenever `BSShaderManager::bHDR && !Renderer::GetBlurWithHDR()`, force `Renderer::bUseBlurShader.uValue.b = false` (fixing both omitted-key INIs and existing vanilla `Oblivion.ini` files that contain `bUseBlurShader=1`) and gate `BSShaderManager::bBlurShader = (!BSShaderManager::bHDR || Renderer::GetBlurWithHDR()) && QDoImageSpaceEffects() && GetUseBlurShader()`.
   - [`src/Oblivion/Misc/Main.cpp`](proposed_fix.diff), [`src/Oblivion/Interface/Menus/VideoMenu.cpp`](proposed_fix.diff), & [`src/FpsUnlock.cpp`](proposed_fix.diff): Enforce HDR <-> Bloom mutual exclusion unless `GetBlurWithHDR()` is explicitly enabled, while keeping **HDR + AA freely combinable** and preserving live Video Menu shader swapping without restart dialogs.
2. **Fix High-FPS (`240+ Hz`) `HDR006.pso` Eye-Adaptation Quantization Stall:**
   - [`src/BSShader/HDRShader.h`](proposed_fix.diff), [`src/BSShader/HDRShader.cpp`](proposed_fix.diff), & [`src/BSShader/BSTextureManager.cpp`](proposed_fix.diff): Add `HDRShader::GetLuminanceFormat()`, upgrading `g_spHDRLuminanceTexture` ping-pong targets (`apTargets[1..2]` and `HDRShader::Render`) to `0x74` (`D3DFMT_A32B32G32R32F` / `VK_FORMAT_R32G32B32A32_SFLOAT`) when supported for `D3DUSAGE_RENDERTARGET`.
3. **Fix `Bloom=1 + MSAA >= 2` (`X8R8G8B8 -> A8R8G8B8`) Opaque Alpha (`Bug B` + Verifier Optimization):**
   - [`src/RHI/Vulkan/VkDevice.h`](proposed_fix.diff), [`src/RHI/Vulkan/VkDevice.cpp`](proposed_fix.diff), [`src/RHI/Vulkan/VkDraw.cpp`](proposed_fix.diff), & [`src/RHI/Vulkan/VkResources.cpp`](proposed_fix.diff): Clear `swizzle.a == VK_COMPONENT_SWIZZLE_ONE` targets to `1.0f` in `W_Clear`, strip `VK_COLOR_COMPONENT_A_BIT` from `ks.writeMask[0]` in `PrepareDraw` via `swizzle.a == VK_COMPONENT_SWIZZLE_ONE`, and run a lightweight scissor-scoped `FillRectAlphaOne` pass after `W_StretchRect` (`vkCmdResolveImage` / `vkCmdCopyImage` / `vkCmdBlitImage`) whenever resolving/copying `X8` into `A8`.

---

## Supporting Artifacts

- Purpose-built scenarios: [`s_g113_ic_hires_fps.txt`](../../../scenarios/scripts/s_g113_ic_hires_fps.txt), [`s_g113_window_emittance.txt`](../../../scenarios/scripts/s_g113_window_emittance.txt), [`s_g113_brightness_matrix.txt`](../../../scenarios/scripts/s_g113_brightness_matrix.txt)
- Verified C++ patch: [`proposed_fix.diff`](proposed_fix.diff)
- Co-located comparison plates: [`g113_ic_market_noon_before_after.png`](g113_ic_market_noon_before_after.png), [`g113_interiors_g112_g109_before_after.png`](g113_interiors_g112_g109_before_after.png), [`g113_exterior_snow_water_before_after.png`](g113_exterior_snow_water_before_after.png), [`g113_bloom_msaa4_and_1080p_240hz.png`](g113_bloom_msaa4_and_1080p_240hz.png)
- Scratch summary logs: `E:\ViblivionQA\scratch\g113\probes_summary.json`, `E:\ViblivionQA\scratch\g113\proto_verify_summary.json`, `E:\ViblivionQA\scratch\g113\hdr_shaders_disasm.txt`
