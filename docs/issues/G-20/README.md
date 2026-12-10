# ~~G-20 (`P2`): HDR Bloom Target Sizing, 4K/Ultrawide Scaling & Symmetric Luminance Pyramid (`BSTextureManager` + `HDRShader`)~~

| Field | Value |
|---|---|
| **ID** | `G-20` |
| **Domain** | Game Issue |
| **Category / Title** | Modernization / HDR Bloom Scaling (`BSTextureManager`+`HDRShader`) |
| **Status** | ~~**MERGED ON `main` (PR #54 (`ec125ee`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Tiered blur targets (`256<=768p`, `512 769..1440p`, `1024 >1440p`, Hor+ ultrawide width above 16:9 e.g. `688x512` at `3440x1440`), variance-conserving integer À-Trous `{1}`, `{1,1,1,1}`, `{1,1,1,1,2,2,2}` strides (`0` `FILTER_NEAREST` ringing), symmetric `0.25/dst` luminance chain (`512/688/1024->256->64->16->4->1`), & live-resize cleanup (`15/15` `rc=0`, `0` RHI err across `480p`..`4K` + `21:9` + `4K iSceneScale=75 MSAA 0x/4x` + `blur=0`)

## Evidence & References

[PR #54](https://github.com/new-coke/viblivion/pull/54) (`ad92450`) / [pr_hdr_bloom_scaling.png](<artifacts_root>/artifacts/solid_5_issues/g20/pr_hdr_bloom_scaling.png), [summary.md](<artifacts_root>/artifacts/solid_5_issues/g20/summary.md)

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-20 (`P2`): HDR Bloom Target Sizing, 4K/Ultrawide Scaling & Symmetric Luminance Pyramid (`BSTextureManager` + `HDRShader`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / Rendering, HDR Bloom & Multi-Resolution Scaling (`TES4_FPS_UNLOCK`)*
- **Status:** **OPEN UPSTREAM — [PR #54](https://github.com/new-coke/viblivion/pull/54) (`fix/hdr-bloom-blur-scaling`, `ad92450` Verified `480p`..`4K` + `21:9` + `iSceneScale=75`)**
- **Root Cause (`file:line`):**
  - Under `#ifdef TES4_FPS_UNLOCK`, `BSTextureManager::LookupTextureParameters` ([BSTextureManager.cpp:413-433](https://github.com/new-coke/viblivion/blob/main/src/BSShader/BSTextureManager.cpp#L413-L433)) hardcoded `TEX_HDR_DOWNSAMPLE`, `TEX_HDR_DOWNSAMPLE_ANISOINTERMEDIATE`, and `TEX_HDR_BLURSWAP` (`case 0, 1, 2`) from Retail's `256x256` (`0x100`) to `512x512` (`0x200`) across every display resolution and aspect ratio:
    1. **<= 768p (`480p`, `720p`, `768p`) over-concentration:** With default `[BlurShaderHDRInterior]` (`fBlurRadius=7.0`, `iNumBlurpasses=1`), `512x512` halved screen-space blur radius (`1/4` blur area), piling `2.25x` bloom energy back onto bright stained glass instead of diffusing onto surrounding dark stonework (`b28` `f09177` Altar Halo MAD `19.81`, Mara face clipped white).
    2. **>= 1080p `2x2 -> 1` luminance quadrant bias:** Starting the `/4` reduction loop (`HDRShader.cpp:702-715`) at `512x512` stepped `512 -> 128 -> 32 -> 8 -> 2 -> 1`, running `4x4` box filter `g_afHDRKernelLow` on a `2x2` `CLAMP` target where 3 of 4 taps clamp right/bottom (`2.25x` quadrant bias) and stranding the precreated `64/16/4` pool.
    3. **> 1440p (`4K 2160p`) & ultrawide (`21:9`) degradation:** At `3840x2160`, `512x512` dropped to `7.5 x 4.22` screen px/texel (over-softening small bright edges), while square blur buffers stretched Hor+ bloom horizontally on `21:9`/`32:9` displays (`SceneGraph.cpp:146-154`). Meanwhile `FILTER_NEAREST` on blur passes `1/2` prevents naive fractional step scaling (`sqrt(2)` skips offsets `±2, ±5, ±9`, causing plaid ringing).
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `de4912a`):**
  1. Launch `Oblivion64.exe` (`origin/main` `de4912a`) with `bDoHighDynamicRange=1` at `720p`, `1080p`, `1440p`, `3440x1440` (`21:9`), or `3840x2160` (`4K`).
  2. Run `set gamehour to 13`, `fw 00038EEE 1`, `coc ChorrolChapelOfStendarr`, and view the Altar/Mara & right cyan stained glass windows -> pinched glare clips window panes (`RightWin >=250` RGB `5.81–6.32%`), leaves halos under-diffused onto dark stone arches, and stretches horizontally on `21:9`.
- **Hardened Fix (`ad92450`, [PR #54](https://github.com/new-coke/viblivion/pull/54)):**
  1. **Height-Tiered & Hor+ Ultrawide Blur Targets (`BSTextureManager.cpp`):** `GetHDRBlurTargetDimensions` picks **`256`** (`<= 768p`: `480p`/`720p`/`768p`), **`512`** (`769p..1440p`: `1080p`/`2K`/`3440x1440`), and **`1024`** (`> 1440p`: `4K+`), and scales `uiBlurW` proportionally above `16:9` (16-px aligned when `g_bBlurP20Flag` is active, e.g. **`688x512`** at `3440x1440`, maintaining `iSceneScale`-invariant sizing from backbuffer dimensions).
  2. **Variance-Conserving Integer À-Trous Blur (`BuildHDRBlurSchedule` in `HDRShader.cpp`):** Builds exact `sum(stride^2) == (blurH / 256)^2` integer stride schedules (`{1}` at `256`, `{1,1,1,1}` at `512`, `{1,1,1,1,2,2,2}` at `1024` — `7` ping-pong passes at 4K instead of `16`, `0.000000` comb ripple, exact discrete Gaussian variance parity for all `fBlurRadius=1..7` and `iNumBlurpasses>=0`).
  3. **Symmetric Luminance Pyramid & Live-Resize Cleanup (`HDRShader.cpp`):** Steps to the largest power-of-4 strictly `< max(W, H)` via `0.25f / dst` (`512/688/1024 -> 256 -> 64 -> 16 -> 4 -> 1`), restoring exact `[0.25, 0.25, 0.25, 0.25]` quadrant weights; releases `g_spHDRLuminanceTexture` in `ClearPassStages()` before `Reinitialize()` and trims unused `>256` pool RTs via `FreeUnusedSized`.
- **Verification (`15/15` Standalone `Oblivion64.exe` Runs `rc=0`, `0` RHI Errors, Plus `b28` `63`-Scenario Sweep):**
  - `RightWin` clipped white (`>=250` RGB) drops **`6.18% -> 3.37%`** at `480p`, **`5.81% -> 2.35%`** (`-59.6%`) at `720p`, **`6.21% -> 2.96%`** at `1080p`, **`6.29% -> 2.98%`** at `2K`, **`5.29% -> 2.98%`** at `21:9` (`3440x1440` Hor+ matches `2K` `1.27%`/`2.98%` identically), and **`6.32% -> 3.38%`** (`-46.5%`) at `4K` (`3840x2160`); Mara ROI MAD vs normalized `720p` vanilla-`256` ref drops `5.71 -> 2.81` (`1080p`), `6.05 -> 3.34` (`2K`), `6.61 -> 4.39` (`4K`).
  - `4K` with `iSceneScale=75` (`MSAA 0x` & `MSAA 4x`, `3840x2160` PNGs, `Full MAD 2.41 / 1.76` vs native `4K`) and `4K iNumBlurpasses=0` exit cleanly (`rc=0`, `0` RHI errors). Visual evidence: [pr_hdr_bloom_scaling.png](<artifacts_root>/artifacts/solid_5_issues/g20/pr_hdr_bloom_scaling.png) ([summary.md](<artifacts_root>/artifacts/solid_5_issues/g20/summary.md)), plus `b28` `s_wave2_magic_vampire_shrine` (`f09177` Altar Halo MAD `19.81 -> 3.90`, Plate `03`). Note: remaining `640x480` stained-glass washout on `f09177` (`Mara` `+74.9 B`, `Zenithar` `+30.1 B`) is a separate vanilla `1.2.0416` `2.x` envmap LOD fade bug tracked and fixed in **`G-32` / [PR #58](https://github.com/new-coke/viblivion/pull/58)**.

## Co-Located Visual Assets

![G-20 — issue70_1080p_before_vs_1line.gif](issue70_1080p_before_vs_1line.gif)
![G-20 — issue70_1440p_before_vs_1line.gif](issue70_1440p_before_vs_1line.gif)
![G-20 — issue70_4k_3way_before_1line_prog.gif](issue70_4k_3way_before_1line_prog.gif)
![G-20 — issue70_4k_4way_all_options.gif](issue70_4k_4way_all_options.gif)
![G-20 — issue70_4k_before_vs_1line.gif](issue70_4k_before_vs_1line.gif)
![G-20 — issue70_4k_before_vs_pr54_hdr_bloom_prog.gif](issue70_4k_before_vs_pr54_hdr_bloom_prog.gif)
![G-20 — issue70_720p_before_vs_1line.gif](issue70_720p_before_vs_1line.gif)
![G-20 — issue70_hdr_aa_pillars.gif](issue70_hdr_aa_pillars.gif)
![G-20 — issue70_multires_shimmer_3way.jpg](issue70_multires_shimmer_3way.jpg)
![G-20 — issue70_multires_shimmer_blink.gif](issue70_multires_shimmer_blink.gif)
![G-20 — issue70_multires_shimmer_blink_4way.gif](issue70_multires_shimmer_blink_4way.gif)
