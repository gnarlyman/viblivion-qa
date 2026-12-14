# G-112: Skingrad Mages Guild Upstairs Circular Stained-Glass Window & Window Alcoves Glow Blazing Daylight Yellow at Midnight (`GameHour = 0.9535`)

| Field | Value |
|---|---|
| **ID** | `G-112` |
| **Domain** | Game Issue (candidate) / Rendering & Lighting (Interior `ExtraEmittance` Day/Night Update + `HDR+Bloom` Glow) |
| **Category / Title** | Skingrad Mages Guild Upstairs Circular Stained-Glass Window & Window Alcoves Glow Blazing Daylight Yellow at Midnight (`GameHour = 0.9535`) |
| **Status** | **ROOT-CAUSED VIA [`G-113`](../G-113/README.md) — Static Golden Window Glow/Lights in `Oblivion.esm` (`XEMI=0`, Bright Yellow at Midnight on Retail Too) + Nuclear White Washout from Unintended `HDR + Bloom` (`fAlphaAddInterior=0.50`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-12 with in-game screenshot: inside Skingrad Mages Guild (`SkingradMagesGuild`), walking upstairs at ~12:57 AM (`show gamehour` -> `Value = 0.9535`, midnight), the large circular stained-glass window and adjacent window alcoves along the wall glow intensely bright golden/white as if in full midday sun.

### Visual Evidence (User Capture)

![Skingrad Mages Guild Circular Window Glowing Bright Yellow at Midnight (GameHour 0.9535)](skingrad_mages_guild_midnight_window.jpg)

### Candidate Causes to Check Against Retail `1.2.0416`

1. **Interior `ExtraEmittance` / Region Time-of-Day Update (`TESObjectREFR` / `ShadowSceneLight` / `Sky`):**
   - Check whether the circular stained-glass window (`REFR` in `SkingradMagesGuild`) and the bright window-alcove point/spot lights carry `ExtraEmittance` linked to an exterior region (`TESRegion` / `Sky` time-of-day color curve) vs static placed lights/glow maps in `Oblivion.esm`.
   - Compare `coc SkingradMagesGuild` + `set gamehour to 0.95` directly against Retail `1.2.0416`:
     - If Retail `1.2.0416` dims/tints the window and window-alcove lights dark blue/black at `GameHour = 0.9535`, trace why `ExtraEmittance` or interior sky-emittance light colors fail to update or clamp to daytime values in `viblivion` (closely related to [`G-109`](../G-109/README.md), Weynon Priory Chapel bright-blue windows!).
2. **Interaction with `G-99` Bug A (Stacked `HDR + Bloom`):**
   - As isolated in [`G-99`](../G-99/README.md), when both `bDoHighDynamicRange=1` and `bUseBlurShader=1` are active in `Oblivion.ini`, `BlurShader_P20` Bloom stacks on top of `HDRShader`, dramatically amplifying bright emissive surfaces; also check both `bUseBlurShader=0` (HDR-only) and `bUseBlurShader=1` against Retail `1.2.0416`.

## Verification Update (`2026-12-12`, via [`G-113`](../G-113/README.md))

- **`Oblivion.esm` & Retail `1.2.0416` Midnight Check:** `SkingradMagesGuild` (`0x00027D57`, `SkMageGuildIntB.NIF`) has **`XEMI count = 0`** (uses a static glow map + static interior golden lights with no exterior time-of-day emittance link). Retail `1.2.0416` (`run_1`) renders the upstairs circular stained-glass window and stone alcoves identically bright golden-yellow at `12:57 AM` (`GameHour = 0.9535`) and `12:00 PM` noon (`Retail noon - midnight MD = [-0.37, -0.30, -0.12]` RGB).
- **Real `viblivion` Defect (`G-113`):** On `viblivion` (`58815c5`) with a vanilla `Oblivion.ini` (`bDoHighDynamicRange=1` + persisted `bUseBlurShader=1`), stacked `BlurShader_P20` (`fAlphaAddInterior = 0.50`) adds **`+21.4 / +18.3 / +11.9` RGB** (`+24.3 / +21.8 / +15.7` RGB with torch/tableware), blowing out the stained-glass petal filigree and wall alcoves into nuclear white. Suppressing unintended Bloom (`g113-proto-1`) restores Retail stained-glass filigree and room contrast (`vis = 94.34%`). See [`../G-113/g113_interiors_g112_g109_before_after.png`](../G-113/g113_interiors_g112_g109_before_after.png) (rows 1–2).

## Evidence & References

Reported 2026-12-12; root-caused & prototype-verified in [`G-113`](../G-113/README.md).
