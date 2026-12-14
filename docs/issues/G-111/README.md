# G-111: First-Person & Third-Person Glass Bow (`WeapGlassBow`) Exterior & Underwater Shading / `EnvMap` Renders Dark on `viblivion`

| Field | Value |
|---|---|
| **ID** | `G-111` |
| **Domain** | **Game Issue (`viblivion`)** — Vanilla byte-matching decompilation variable-lifetime bug in [`Lighting30ShaderProperty.cpp:330, 332`](https://github.com/new-coke/viblivion/blob/58815c59445ecd0ca50d7ee4e776aa3d25ad02a8/src/BSShader/Lighting30ShaderProperty.cpp#L330-L332) (`bShadow` used instead of `bSkinned`) |
| **Category / Title** | Rendering / Shader (`Lighting30Shader` `BSSM_3XENVMAP` vs `BSSM_3XENVMAP_S`) — Missing Exterior & Underwater `EnvMap` Pass on Unskinned Morphed/Alpha Meshes |
| **Status** | **Merged** in [new-coke/viblivion#110](https://github.com/new-coke/viblivion/pull/110) at [`c071936`](https://github.com/new-coke/viblivion/commit/c071936e7128648ab3bb3756825fcfe07899a927). The measurements below cover the [proposed fix](proposed_fix.diff) at 640x480 at 60 Hz and 240 Hz. |
| **Tested Builds** | Retail `Oblivion.exe 1.2.0416` (`Oblivion.unpacked.exe`) vs clean `origin/main` `58815c5` (`build_id=121`) vs local `fix1-g111` (`wt_g111`, `pe_audit.ok=true`) |
| **Artifacts & Scripts** | [`proposed_fix.diff`](proposed_fix.diff) \| [`g111_bow_lighting_repro.txt`](g111_bow_lighting_repro.txt) \| [`s_g111_bow_lighting.txt`](../../../scenarios/scripts/s_g111_bow_lighting.txt) \| [`s_g101_underwater_bow_and_interior.txt`](../../../scenarios/scripts/s_g101_underwater_bow_and_interior.txt) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

---

## Executive Verdict

1. **Exact Root Cause (`src/BSShader/Lighting30ShaderProperty.cpp:330, 332`):**
   In `Lighting30ShaderProperty::GetRenderPasses`, the `bEnv && !bEyeEnv` environment-map pass selector checked **`bShadow`** instead of **`bSkinned`**:
   - When `Bow:0` (`meshes\weapons\glass\bow.nif`, unskinned `NiTriStrips` with `NiGeomMorpherController` + `"EnvMap2"`) is rendered in any **exterior cell with canopy shadows active** (`!g_bHDRPassSelect && bShadow == true` — which holds **both above water and submerged in `ICTalosBridge03`**), `viblivion` selected **`0x14B` (`BSSM_3XENVMAP_S`, `spPass[33]`)** (`SM3010.vso`, skinned vertex shader) instead of **`0x147` (`BSSM_3XENVMAP`, `spPass[29]`)** (`SM3008.vso`, rigid vertex shader).
   - Because `Bow:0` has no `NiSkinInstance` (`bSkinned == false`), `Lighting30Shader::SetupTransformations` skips bone upload, `EnableConstantsForPass(0x14B)` disables `WorldViewProjTranspose` (`ulVertexConstantFlags[33] = 0x1000800c`), and `UpdatePipeline` binds `spShaderDecl` without `BLENDWEIGHT`/`BLENDINDICES`. Running skinned `SM3010.vso` (`SkinModelViewProj c1..c4`, `Bones c31..c84`, `SkinToCubeSpace c27..c29`) on unskinned geometry misprojects/erases the entire additive `EnvMap` pass (`SM3020.pso`) — turning the engraved metallic collar charcoal/black above water, flattening 3rd-person glass limbs, and erasing the cyan underwater `EnvMap` glow.
   - **Interiors (`g_bHDRPassSelect == true`) were already unaffected** because `bShadow` is `false` when `g_bHDRPassSelect` is set, so `bShadow ? ... : 0x147` accidentally fell through to `0x147` there.
2. **Retail `1.2.0416` (`Oblivion.unpacked.exe`) Verification (`0x00863843..0x00864218`):**
   In Retail `Lighting30ShaderProperty::GetRenderPasses` (`0x008637D0`), the MSVC compiler spilled `bSkinned` (`test al, 2; seta bl`) into `[esp+16h]` (`0x00863855`), reused `bl` for `bShadow` across `0x00863A94..0x0086406A`, and explicitly **reloaded `bSkinned` into `bl`** (`mov bl, byte ptr [esp+16h]` at `0x008640CD` and `0x008640F9`) before branching on `test bl, bl` at `0x00864189` / `0x008641F2` to choose `0x14B + bVertexColors` vs `0x148/0x147 + 2 * bVertexColors`. Replacing `bShadow` with `bSkinned` at lines `330` and `332` matches Retail `1.2.0416` identically.
3. **Non-Issue Clarification on `s_g101` `f06137` Cubemap Shade & `f07974` Wrist Irons:**
   - **Above-water `f06137` shade difference (`R#7772` greenish-teal vs `Fix1` sky-blue) is NOT a cubemap or RHI bug:** `Sky::UpdateInterior` (`Sky.cpp:1266-1320`, `0x00543A00`) throttles `UpdateWindowReflections` (`BSCubeMapCamera::ClickCubeMapWithMask`, `0x00813960`) by `fSecondsBetweenWindowUpdate = 10.0f` seconds of `mode=1` gameplay time. In `s_g101`, `R#7772` arrived at `f06137` (`~2s` after surfacing) still holding the underwater cubemap (`bg = (0.129, 0.271, 0.290)`), whereas `viblivion` crossed the 10-second boundary just before `f06137` and refreshed to the sunlit blue sky (`bg = (0.392, 0.573, 0.749)`). Controlled testing in [`s_g111_bow_lighting.txt`](../../../scenarios/scripts/s_g111_bow_lighting.txt) (`f07160` at `2s` post-water vs `f07880` at `14s` post-water) confirms **Retail `1.2.0416` itself reproduces both phases identically** (`MAE(R, Fix1) = 1.37` at `2s` and `2.02` at `14s`).
   - **First-person wrist irons (`f06137`, `f07974`):** `jailshirtm.dds` / `jailshirtm_n.dds` use `ShadowLightShader`, and ROI parity in `s_g101` is already `MAE <= 1.12` (`f06137`: `MAE(R,M)=0.73, MAE(R,F)=1.12`; `f07974`: `MAE(R,M)=0.71, MAE(R,F)=0.61`; `f07974` whole-ROI diff was purely Flare spell fire-particle phase).

---

## Visual Evidence (Retail `1.2.0416` vs `main-58815c5` vs `Fix1`)

### 1. Above Water (`s_g111_bow_lighting`, `60 Hz`)
Sunlit/shaded exterior shots at `ICTalosBridge03` shore (`X=3570, Y=63488, Z=10`, `Clear` `00038EEE`, `GameHour=12`), showing both `f04650` (west shade), `f07160` (`2s` post-water, underwater cubemap active in Retail & `Fix1`), and `f07880` (`14s` post-water after `fSecondsBetweenWindowUpdate=10s` sky-cubemap refresh). On `main-58815c5`, the engraved metallic collar stays dark charcoal and the green glass cuff loses its bright reflection sheen across all three shots; `Fix1` (`bSkinned`) restores exact Retail parity (`env_px` `MAE = 1.37–2.02`):

![G-111 Above-Water Glass Bow EnvMap Parity](g111_comparison_above_water.png)

### 2. Underwater (`s_g101_underwater_bow_and_interior`, `60 Hz` & `240 Hz`)
Submerged in `ICTalosBridge03` Lake Rumare (`Z=-250` open lake `f05644`, `Z=-150` upward-angled lookup `f06658`) at both `60 Hz` and `240 Hz`. `main-58815c5` loses the additive cyan-teal `EnvMap` pass at both framerates (`env_px` `MAE = 23.28` at `f05644`, `34.49` at `f06658`); `Fix1` matches Retail (`MAE = 0.61` at `f05644`, `2.15` at `f06658`) and preserves full bright cyan reflection at `240 Hz`:

![G-111 Underwater Glass Bow Parity 60Hz and 240Hz](g111_comparison_underwater.png)

### 3. Third-Person Bow & Interior Cells (`s_g111_bow_lighting`, `60 Hz`)
Row 1 (`f07980`, `2×` zoom on 3rd-person player left hand + quiver) shows the same bug affects third-person equipped `WeapGlassBow` (`Retail`/`Fix1` bright sky-lit cuffs vs `main-58815c5` dark cuffs, `env_px` `MAE = 22.36 -> 6.94`, `p95 RGB R=[177,193,171]` vs `M=[152,148,112]` vs `F=[177,192,171]`). Rows 2–3 (`SkingradMagesGuild` `f09650`, `CheydinhalMagesGuildWell` `f11000`) confirm interiors (`g_bHDRPassSelect == true`, static `g_spShaderReflectionMap`) are unchanged and match Retail (`ROI MAE = 1.13` / `0.07`):

![G-111 Third-Person Bow and Interior Cells](g111_comparison_interiors_3rdperson.png)

---

## NIF, Texture & Shader Pipeline Breakdown

### 1. Asset Inspection (`Oblivion - Meshes.bsa` & `Oblivion - Textures - Compressed.bsa`)

- **`meshes\weapons\glass\bow.nif`** (`42,979` bytes, `Gamebryo File Format, Version 20.0.0.4`, `user_ver=11`, `33` blocks):
  - Geometry block: single `NiTriStrips` (`"Bow:0"`), driven by `NiGeomMorpherController` + `NiMorphData` (bow limb flex). **No `NiSkinInstance` (`bSkinned = false`), no `NiAlphaProperty`, no `NiSpecularProperty`.**
  - `NiMaterialProperty` named **`"EnvMap2"`**: `ambient=(1,1,1)`, `diffuse=(1,1,1)`, `specular=(0,0,0)`, `emissive=(1,1,1)`, `glossiness=20.0`, `alpha=1.0`. In `BSShaderPPLightingProperty::SetupGeometry` (`BSShaderPPLightingProperty.cpp:1308-1312`), `"EnvMap2"` sets `ulFlags |= 0x200000` (`PPLSP_FLAG_ARMORREFLECT` -> `bGlow = true`).
  - `NiTexturingProperty`: `apply_mode = 3` (`APPLY_REPLACE_AND_ALPHA`), base map (`block[31]`, `NiSourceTexture`) `textures\weapons\GlassQuiver.dds`. In `BSShaderPPLightingProperty.cpp:1382-1384`, `APPLY_REPLACE_AND_ALPHA` sets `ulFlags |= 0x80` (`bEnv = true`).
- **Textures:**
  - `textures\weapons\glassquiver.dds` (`512×512` RGBA, solid alpha `255`).
  - `textures\weapons\glassquiver_n.dds` (`512×512` RGBA, `A = 11..221`, mean `57.2`): alpha channel is the `EnvMap` mask (`mul r0.xyz, r1.w, r0` in `SM3020.pso`) — brightest across the engraved metallic collar, green glass cuff, and tip. *(Note: `glassquiver_g.dds` exists in BSA but is not referenced by `bow.nif`.)*
  - `textures\effects\windowenvironmentmap01.dds` (`256×256` RGBA, `A=255`, horizon tree silhouette mask) and `windowenvironmentmap02.dds` (`4×4` RGBA `[0,0,0,255]` zenith cap mask): multiplied over rendered cubemap faces `0..3` and `5` in `BSCubeMapCamera::ClickCubeMapWithMask` (`BSCubeMapCamera.cpp:217-351`) via `CopyShader` (`COPY001.vso`/`COPY001.pso`, `D3DBLEND_DESTCOLOR, D3DBLEND_ZERO`).
  - `textures\effects\reflection.dds` (`64×64` RGBA, `g_spShaderReflectionMap`): static dark cubemap with two specular highlight spots used in interiors when `g_bHDRPassSelect && (ulFlags & 0x200000)` (`Lighting30Shader_Update.cpp:460-461`).
- **Why `GlassArrow` (`meshes\weapons\glass\arrow.nif`) was unaffected:** `arrow.nif` (`90,778` bytes, `47` blocks) also uses `"EnvMap2"` + `GlassQuiver.dds`, but has **no `NiGeomMorpherController`**, so `BSShaderPPLightingProperty::GetShaderType()` (`BSShaderPPLightingProperty.cpp:890-919`) returns `1` (`ShadowLightShader`) rather than `0x1A` (`Lighting30Shader`).

### 2. Shader Path & Bytecode Proof

1. On RTX 4090 (`RenderPath: BSSM_SV_2_A`, `3.0 Shaders: yes`, `HDR: yes`, `Shader Package: 13` — `BSShader.cpp:1047-1056`), `b30Shaders == true`. Because `"Bow:0"` owns a `NiGeomMorpherController`, `BSShaderPPLightingProperty::GetShaderType()` (`BSShaderPPLightingProperty.cpp:908-915`) returns **`0x1A` (`Lighting30Shader`)**.
2. In `Lighting30ShaderProperty::GetRenderPasses` (`src/BSShader/Lighting30ShaderProperty.cpp`):
   - `bSkinned` (`(ulFlags & 2) > 0`, line `126`) = **`false`**.
   - `bShadow` (`!g_bHDRPassSelect && g_spCanopyShadowTexture && ...`, line `165-166`) = **`true`** in exterior cells with canopy shadows (including **both** sunlit shore and underwater `ICTalosBridge03`), and **`false`** in interiors (`g_bHDRPassSelect == true`).
   - `bEnv` (`0x80`, line `167`) = **`true`**, `bGlow` (`0x200000`, line `169`) = **`true`**.
   - At lines `329-332`, `viblivion` checked **`bShadow`** instead of **`bSkinned`**:
     - **Buggy `main-58815c5`:** `usEnvType = bShadow ? 0x14B + bVertexColors : 0x147 + 2 * bVertexColors` emitted **`0x14B` (`BSSM_3XENVMAP_S`, `spPass[33]`)** in exteriors!
     - `spPass[33]` (`Lighting30Shader_Preset.cpp:570-611`) binds **`SM3010.vso`** (`dcl_blendweight v5; dcl_blendindices v6`; reads `SkinModelViewProj c1..c4`, `SkinToCubeSpace c27..c29`, `Bones c31..c84`) + `SM3020.pso`, with `ulVertexConstantFlags[33] = 0x1000800c` (**omitting `WorldViewProjTranspose` `0x2`**).
     - `spPass[29]` (`BSSM_3XENVMAP`, `0x147`, `Lighting30Shader_Preset.cpp:486-506`) binds **`SM3008.vso`** (rigid `ModelViewProj c0..c3`, `ObjToCubeSpace c10..c12`, `EyePosition c14`, `oD0.xyz = 1.0`) + `SM3020.pso` with `ulVertexConstantFlags[29] = 0x8802` and additive blend `D3DBLEND_ONE, D3DBLEND_ONE`.
3. **Retail `1.2.0416` (`Oblivion.unpacked.exe`) Assembly Match:**
   - `0x00863843..0x00863855`: `test al, 2; seta bl; ... mov byte ptr [esp+16h], bl` (`bSkinned` saved to `[esp+16h]`).
   - `0x00863A94..0x00863A98` / `0x00863F19..0x0086406A`: compiler reuses `bl` to hold `bShadow`.
   - `0x008640CD` and `0x008640F9`: `mov bl, byte ptr [esp+16h]` explicitly reloads **`bSkinned`** into `bl`.
   - `0x00864189` / `0x008641F2`: `test bl, bl` selects **`0x14B + bVertexColors`** (`bSkinned == true`) vs **`0x148 + 2 * bVertexColors` / `0x147 + 2 * bVertexColors`** (`bSkinned == false`).

---

## Standalone In-Game Reproduction Steps (`Oblivion64.exe` Only)

Run directly in vanilla **`Oblivion64.exe`** from any save or new game (**no `vibqa`, `--shim`, or Retail binary required**), or load [`g111_bow_lighting_repro.txt`](g111_bow_lighting_repro.txt):

1. Launch `Oblivion64.exe` with default/vanilla settings (ensure `3.0 Shaders` / `bAllow30Shaders=1`, default on modern GPUs).
2. Open the console (`~`) and run:
   ```text
   tgm
   tai
   fw 00038EEE 1
   set gamehour to 12
   player.additem 00035e7a 1
   player.additem 00022be1 40
   player.equipitem 00035e7a 1
   player.equipitem 00022be1 1
   coc ICTalosBridge03
   ```
3. Close the console (`~`), press **`F`** to draw the Glass Bow in first-person, and test both locations via console:
   - **Above-water sunlit/shaded shore:**
     ```text
     fw 00038EEE 1
     set gamehour to 12
     player.SetPos X 3570
     player.SetPos Y 63488
     player.SetPos Z 10
     player.SetAngle Z 270
     player.SetAngle X 15
     ```
     Wait `~12s` in-world so `Sky::UpdateInterior` refreshes `pWindowReflectionEnvMap` (`fSecondsBetweenWindowUpdate = 10s`), then inspect the engraved metal collar right above the green glass cuff (dark charcoal on unfixed `origin/main` vs reflective silver/cyan on `Fix1` and Retail) — also visible in 3rd-person (`R`).
   - **Submerged open water:**
     ```text
     player.SetPos X 5400
     player.SetPos Y 61600
     player.SetPos Z -250
     player.SetAngle Z 180
     player.SetAngle X -5
     ```
     Observe the submerged bow (dull dark green/gray on unfixed `origin/main` vs bright cyan/teal highlight on `Fix1` and Retail), and optionally tilt upward at `Z = -150, player.SetAngle X -45`.

---

## Quantitative Parity & Zero-Regression Matrix (`640×480`)

All runs executed in isolated hermetic sandboxes (`E:\ViblivionQA\scratch\g111\vibqa_home`, `--shim --weather-sync`). `env_px` denotes pixels within the bow/quiver ROI where `max(|Fix1 - Main|) > 12` (isolating the affected `EnvMap` geometry silhouette from background tree-sway/water-ripple variance).

### A. `s_g111_bow_lighting` (`60 Hz`: Retail `#9` vs `main-58815c5 #11` vs `Fix1 #10`; plus `Fix1 240 Hz #17`)

| Frame / View | `env_px` (`n`) | `MAE(Retail, Main)` on `env_px` | `MAE(Retail, Fix1)` on `env_px` | `p95 RGB` (`Retail` / `Main` / `Fix1`) | `Fix1 240 Hz` (`#17` `p95` / Visual) |
|---|---|---|---|---|---|
| `f04300` `shore_fresh_east` *(ROI `y=250:470, x=120:200`)* | `7237` | `44.54` | **`4.24`** | `[244,255,255]` / `[186,217,173]` / `[245,255,255]` | `[213,255,243]` (bright sky sheen) |
| `f04650` `shore_shaded_west` | `1786` | `45.59` | **`1.73`** | `[230,255,255]` / `[187,212,174]` / `[233,255,255]` | `[194,232,215]` (bright sheen) |
| `f05000` `shore_sky_angle` | `2118` | `46.69` | **`1.52`** | `[231,255,255]` / `[231,255,255]` / `[229,255,255]` | `[240,255,255]` (bright sheen) |
| `f05560` `underwater_2s` (`Z=-250`) | `2153` | `51.17` | **`1.03`** | `[96,184,222]` / `[44,77,81]` / `[96,186,222]` | `[87,166,204]` (bright cyan) |
| `f06280` `underwater_14s` (`Z=-250`) | `1621` | `25.63` | **`0.42`** | `[62,126,134]` / `[47,80,83]` / `[62,127,134]` | `[51,107,116]` (bright cyan) |
| `f06600` `underwater_lookup` (`Z=-150`) | `2768` | `19.22` | **`0.42`** | `[67,117,126]` / `[66,113,123]` / `[67,117,126]` | `[66,113,123]` (bright cyan) |
| `f07160` `shore_2s_post_water` *(UW cube)* | `1934` | `24.31` | **`1.37`** | `[222,255,227]` / `[202,222,185]` / `[222,255,227]` | `[136,185,147]` (UW cube phase) |
| `f07880` `shore_14s_post_water` *(sky cube)* | `1949` | `52.88` | **`2.02`** | `[255,255,255]` / `[203,221,186]` / `[255,255,255]` | `[178,232,218]` (sky cube sheen) |
| `f07980` `third_person_bow` | `868` | `22.36` | **`6.94`** | `[177,193,171]` / `[152,148,112]` / `[177,192,171]` | `[188,217,185]` (3rd-person bright) |
| `f09650` `interior_guild_bow` | `240` | `8.42` | **`7.21`** *(ROI `1.13`)* | Static `reflection.dds` (candle flicker only) | Unchanged (`ROI F60 vs F240 = 8.74` sway) |
| `f11000` `interior_well_bow` | `0` | — | **`0.07`** *(ROI)* | Static `reflection.dds` (exact match) | Unchanged |

### B. `s_g101_underwater_bow_and_interior` (`60 Hz`: `R#7772` vs `V#7773` vs `Fix1 #3`; `240 Hz`: `V#7774` vs `Fix1 #14`)

| Frame / View | `60 Hz` `env_px` (`n`) | `MAE(R, M60)` | `MAE(R, Fix1_60)` | `p95 RGB` (`R60` / `M60` / `Fix1_60`) | `Fix1 240 Hz` (`#14` `p95` vs `M240`) |
|---|---|---|---|---|---|
| `f04937` underwater drawn (`Z=-250`) | `3625` | `20.71` | **`0.54`** | `[60,117,126]` / `[47,81,84]` / `[59,117,127]` | `[60,119,128]` vs `[47,81,85]` |
| `f05596` underwater open `t12` | `2251` | `22.61` | **`0.64`** | `[56,119,127]` / `[40,73,78]` / `[56,120,127]` | `[77,123,127]` vs `[72,94,95]` |
| `f05644` underwater open `t60` | `3929` | `23.28` | **`0.61`** | `[63,134,138]` / `[48,83,85]` / `[63,135,138]` | `[61,127,132]` vs `[48,82,84]` |
| `f06658` underwater lookup (`Z=-150`) | `3598` | `34.49` | **`2.15`** | `[83,158,193]` / `[59,105,114]` / `[83,158,192]` | `[80,153,187]` vs `[67,113,123]` |
| `f06678` underwater lookup `t30` | `1152` | `23.17` | **`3.57`** | `[76,141,168]` / `[65,109,118]` / `[76,141,169]` | `[72,133,157]` vs `[68,113,123]` |
| `f06137` shore `2s` (`X=3570, Z=10`)* | `4668` | `19.11` | `22.83`* | `[199,211,185]` / `[189,179,153]` / `[222,255,247]` | `[219,252,247]` (matches `Fix1_60`) |
| `f06137` `shore_wrist_iron` ROI | — | `0.73` | **`1.12`** | Unaffected (`ShadowLightShader`) | — |
| `f07974` `well_wrist_iron_area` ROI | — | `0.71` | **`0.61`** | Unaffected (`ShadowLightShader`) | — |

*\*`s_g101 f06137` reflects the `10s` `fSecondsBetweenWindowUpdate` phase boundary (`R#7772` still held the underwater cubemap whereas both `Fix1 60Hz` and `Fix1 240Hz` had just updated to the sunlit sky cubemap — verified normal in `s_g111 f07160` vs `f07880`).*

### C. Zero-Regression Verification (`60 Hz`, `Fix1 build_id=3`)

- **`s_city_chorrol` (`vib_run_13` `Fix1` vs `vib_run_15` `main-58815c5` & `Retail #5490`):** Visual `4×` diff confirms **`0.0` difference** across all Chorrol stone architecture, chapel, house windows (`WindowEnvironmentMap`), timber beams, cobblestones, and player clothing across all 8 shots (`MAE = 1.19–2.75` full-frame solely from non-deterministic SpeedTree foliage wind sway & sky cloud drift).
- **`s_wave4_traps_hinges_oblivion_shaders` (`vib_run_16` `Fix1` vs `vib_run_7635` & `Retail #6256`):** Covers `NiGeomMorpherController` creatures, hinged armor, Oblivion Citadel fire columns, and ImageSpace/Refraction shaders. `shot[5]` (`f06469`): `MAE(Main, Fix1) = 0.00`; `shot[6]` (`f07755`, Minotaur `NiGeomMorpherController`): **`MAE(Retail, Fix1) = 0.00`**, `MAE(Main, Fix1) = 0.00`; `shot[7..8]`: `MAE(Main, Fix1) = 0.01–0.02`.

---

## Proposed Fix

2-line change in `src/BSShader/Lighting30ShaderProperty.cpp` ([`proposed_fix.diff`](proposed_fix.diff)):
- Lines `330` and `332`: replace `bShadow` with `bSkinned` in `Lighting30ShaderProperty::GetRenderPasses`.
- Formatting checked against repository `.clang-format` (note `src/BSShader/` retains original file formatting; only the two identifier tokens `bShadow` -> `bSkinned` change).
