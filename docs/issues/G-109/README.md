# G-109: Interior Building / Chapel Windows Appear Uniformly Bright Blue (e.g., Weynon Priory Chapel)

| Field | Value |
|---|---|
| **ID** | `G-109` |
| **Domain** | Game Issue (candidate) / Rendering & Shader (Interior Window Emittance / Color) |
| **Category / Title** | Interior Building / Chapel Windows Appear Uniformly Bright Blue (e.g., Weynon Priory Chapel) |
| **Status** | **ROOT-CAUSED VIA [`G-113`](../G-113/README.md) — Static Cyan-Blue Window NIF (`XEMI=0` in `Oblivion.esm`, Matches Retail `1.2.0416` Hue) + `3.6x` Clipped-White Blowout from Unintended `HDR + Bloom` (`4dcc07ff`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12: inside buildings — such as Weynon Priory Chapel (`WeynonPrioryChapel`) — interior windows show lots of bright blue, with all windows appearing the same uniform hue of blue. Needs a side-by-side Retail `1.2.0416` vs `viblivion` visual parity check across times of day (`GameHour` noon, sunset, night) and weather states.

### Candidate Engine Paths to Check Against Retail `1.2.0416`

1. **Exterior / Region Emittance Color (`ExtraEmittance` / `TESRegion` / `Sky` -> `NiMaterialProperty` Emissive):**
   - Interior window meshes in Oblivion modulate window emissive material color using external sky/sun/region emittance (`ExtraEmittance`, `TESObjectREFR::UpdateLighting` / emittance color calculation).
   - Check for `RGB` vs `BGR` (`D3DCOLOR` `0xAARRGGBB` vs `ABGR` / packed `UInt32` channel extraction) swap, which would turn warm daylight/amber sun emittance (`R > G > B`) into bright blue (`B > G > R`).
   - Check whether `Sky` / region emittance color in interior cells fails to update or reads an uninitialized/sky-dome color constant when no exterior sky is active.
2. **Shader Emissive / Glow-Map / EnvMap Path (`BSShaderLightingProperty` / `Lighting30Shader` / `ShadowLightShader`):**
   - Check how `EmissiveColor` / `GlowMap` / base texture multiplication is bound in pixel shader constants (or whether base stained-glass / window diffuse texture is being overridden or washed out by HDR / additive emissive scaling).

## Standalone Check Locations

- `coc WeynonPrioryChapel` (test across `set gamehour to 12`, `set gamehour to 18`, `set gamehour to 0` on Retail `1.2.0416` vs `Oblivion64.exe`).

## Verification Update (`2026-12-12`, via [`G-113`](../G-113/README.md))

- **`Oblivion.esm` & Retail `1.2.0416` Parity:** `WeynonPrioryChapel` (`0x000260DE`, `PrioryChapelInterior.NIF`) has **`XEMI count = 0`** (no exterior region emittance); Retail `1.2.0416` itself renders all Weynon Chapel windows the same static cyan-blue hue across noon, sunset, and midnight (`Retail midnight - noon MD = [+1.74, +1.45, +0.57]` RGB; zero `RGB/BGR` swap).
- **Real `viblivion` Defect (`G-113`):** Under a vanilla `Oblivion.ini` (`bDoHighDynamicRange=1` + persisted `bUseBlurShader=1`), `viblivion` (`58815c5`) stacks `BlurShader_P20` (`fAlphaAddInterior = 0.50`) onto `HDRShader`, washing out the chapel windows and stone arches (`MD = [+22.39, +21.67, +14.76]` RGB, clipped white `>=250` **3.60×**: `2.55% -> 9.17%`). With `g113-proto-1` (`Bloom` suppressed under `HDR`), Weynon Chapel matches Retail `1.2.0416` to **`MD = [-0.54, -0.42, -0.14]` RGB** (`>=250: 2.50%`, `vis = 94.34%`). See [`../G-113/g113_interiors_g112_g109_before_after.png`](../G-113/g113_interiors_g112_g109_before_after.png) (bottom row).

## Evidence & References

Reported 2026-12-12; root-caused & prototype-verified in [`G-113`](../G-113/README.md).
