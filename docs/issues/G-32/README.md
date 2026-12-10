# ~~G-32 (`P1`): `BSShaderPPLightingProperty::GetRenderPasses` Divides `2.x` EnvMap, Eye-EnvMap, and Specular Distance Fades by `End` Instead of `(End - StartFade)` (`BSShaderPPLightingProperty.cpp`)~~

| Field | Value |
|---|---|
| **ID** | `G-32` |
| **Domain** | Game Issue |
| **Category / Title** | Vanilla `1.2.0416` Byte-Match (`BSShaderPPLightingProperty`) |
| **Status** | ~~**MERGED ON `main` (PR #58 (`83711c7`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`GetRenderPasses` (`0x007D87FC..0x007D890B`) divided all three `2.x` distance fades (`fEyeEnvMapLOD`, `fEnvMapLOD`, `fSpecularLOD`) by `End` instead of `(End - StartFade)` and omitted `End <= fDist` zero-clamping, stretching window reflections from `[500, 800]` to `[500, 1300]` and washing out Chapel stained glass; fixed to `0.0` RGB delta vs `R#750` (`V#1076`)

## Evidence & References

[PR #58](https://github.com/new-coke/viblivion/pull/58) (`eb05904`) / `V#1076`, [chapel_stained_glass_lod_fade_compare.png](<artifacts_root>/artifacts/pplighting_lod_fade/chapel_stained_glass_lod_fade_compare.png)

## Detailed Notes (Section B2b — Open Newly Triaged High-Resolution & Scaling Issues (`G-28`..`G-31`))

### G-32 (`P1`): `BSShaderPPLightingProperty::GetRenderPasses` Divides `2.x` EnvMap, Eye-EnvMap, and Specular Distance Fades by `End` Instead of `(End - StartFade)` (`BSShaderPPLightingProperty.cpp`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Vanilla `1.2.0416` Byte-Matching Decompilation Discrepancy (`0x007D87FC..0x007D890B`)*
- **Status:** **OPEN UPSTREAM — [PR #58](https://github.com/new-coke/viblivion/pull/58) (`fix/pplighting-lod-fade-range`, `eb05904` Verified)**
- **Root Cause (`file:line`):**
  - Disassembly of Retail `1.2.0416` `BSShaderPPLightingProperty::GetRenderPasses` (`0x007D87FC..0x007D890B`, notably `fsubrp st(3), st(0); fdivrp st(2), st(0)` at `0x007D885C..0x007D8864` and `End <= fDist` clamp at `0x007D88B1`) shows vanilla divides `(fDist - StartFade)` by `(End - StartFade)` (matching [Lighting30ShaderProperty.cpp:204,212](https://github.com/new-coke/viblivion/blob/main/src/BSShader/Lighting30ShaderProperty.cpp#L204) and [ShadowSceneLight.cpp:505,514](https://github.com/new-coke/viblivion/blob/main/src/BSShader/ShadowSceneLight.cpp#L505)).
  - Instead, [BSShaderPPLightingProperty.cpp:1108,1121,1135](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSShaderPPLightingProperty.cpp#L1104) divided all three `2.x` fades (`fEyeEnvMapLOD`, `fEnvMapLOD`, `fSpecularLOD`) by `End` and omitted `End <= fDist -> 0.0f`, stretching `fEnvMapLOD` / `fSpecularLOD` `[500, 800]` -> `[500, 1300]` (`2.67x`) and `fEyeEnvMapLOD` `[130, 190]` -> `[130, 320]` (`3.17x`).
  - Why PR #54 (`G-20`) did not fix `s_wave2_magic_vampire_shrine` `f09177`: at `640x480` (`<= 768p`), PR #54 already matched vanilla `256x256` HDR bloom/luminance targets (non-envmapped stonework & `f09763` matched Retail within `< 1.6` RGB), whereas `BSSM_2x_ENVMAP_W` (`SLS2044.pso`, additive `ONE + ONE`) kept applying sky-cubemap reflections at `c1.w = 0.644` (`Mara`) / `0.835` (`Zenithar`) instead of Retail `1.2.0416`'s `0.038..0.050` / `0.546..0.560`.
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `origin/main` `de4912a`):**
  1. Ensure `bDynamicWindowReflections=1` and `bDoHighDynamicRange=1` in `Oblivion.ini` (defaults: `fEnvMapLOD1=500`, `fEnvMapLOD2=800`).
  2. From any save or new game, run console `coc ChorrolChapelOfStendarr`, `set gamehour to 13`, `fw 00038eee 1`, `player.moveto 00010491`, and look South toward the **Talos**, **Zenithar**, and **Mara** stained-glass windows behind the altar (`~528`–`785` units away).
  3. On `origin/main` (even with PR #54 applied), **Mara** and **Zenithar** are washed out with bright bluish-white sky-cubemap glare.
- **Fix & Verification (`eb05904`, [PR #58](https://github.com/new-coke/viblivion/pull/58), `b32` `V#1076` vs `R#750` + `1080p`):**
  - Updated all three `2.x` fades in `BSShaderPPLightingProperty.cpp:1100-1141` to divide by `(End - StartFade)` with explicit `End <= fDist -> 0.0f`.
  - Stacked Build 32 (`all-open-prs-plus-lod-fade` = Build 31 w/ PR #54 + `eb05904`) on `s_wave2_magic_vampire_shrine` (`V#1076` vs `R#750`, `20/20` shots, `host_clean=1`, `0` RHI/VK err) eliminated the washout to **`0.0` mean RGB delta** on Mara and Zenithar: `Mara_halo` diff `[+37.3, +52.1, +74.9]` (`V#1074`) -> **`[+0.0, +0.0, +0.0]`**, `Mara_robe_mid` `[+30.7, +31.4, +46.6]` -> **`[-0.0, +0.0, -0.0]`**, `Zenithar_roundel` `[+22.4, +17.7, +26.5]` -> **`[+0.1, +0.1, +0.0]`**, `Zenithar_head` `[+19.0, +20.0, +30.1]` -> **`[-0.0, -0.0, +0.0]`**, `Talos_halo_top` `[+8.6, +10.0, +15.3]` -> **`[-1.9, -2.4, -2.6]`**.
  - Standalone `1920x1080` unobstructed altar captures (`origin/main` `de4912a` vs `eb05904`): `Talos` `[-28.2, -27.6, -35.7]` RGB, `Zenithar` `[-31.6, -32.2, -33.9]` RGB, `Mara` `[-27.7, -24.1, -26.9]` RGB (`Altar_pillar` `+0.0` RGB). Evidence: [chapel_stained_glass_lod_fade_compare.png](<artifacts_root>/artifacts/pplighting_lod_fade/chapel_stained_glass_lod_fade_compare.png).

---
