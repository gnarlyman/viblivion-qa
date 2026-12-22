# G-190 · Weye exterior crashes while drawing the autosave thumbnail

**Game Issue candidate (`viblivion`) / Rendering / Shader** · Open, 2026-12-22. Seven door exits crashed on a host with missing game data. Attribution on an intact installation remains unverified.

## What happened

All seven `weye_exit` sessions reached `WeyeExterior` (`00007BC4`) from `Weye` (`000313B2`). Activation started at frame 175, the shim detected the cell change at 181 and captured the exterior at 198. The game exited after the next action, before observation 7. The [door frame](smoke_cleanup_1_t0005.png) already shows a black world behind the HUD. The [last capture](smoke_cleanup_1_t0006.png) is black.

Each exception was a null read (`0xC0000005`, both parameters zero) on the thread logged as `mainTid`. All seven dumps contain the same sequence of game addresses in stack order, consistent with `Autosave` → `SaveGame` → `SaveHeader` → `TakeSaveGameScreenShot` → `Main::DrawWorld` → `BSBatchRenderer::RenderTransformPassList`. The last function sets a pixel shader in its SpeedTree leaf path. The symbolized locations span the render-state lookup and the adjacent `SetPixelShader` call. The dumps do not identify the specific geometry.

| Sessions | Build and shim SHA-256 prefix | Dump PID / main thread ID | Fault RVA and PDB line in ParallaxShader.cpp |
| --- | --- | --- | --- |
| `smoke_cleanup_1`, `_2`, `_3` | 323 · `971ad24775` · `abfba69d` | 8740 / 25760, 21656 / 4652, 22496 / 30308 | `0x6a4c62` · 3265 |
| `smoke_cleanup_b135_1`, `_2` | 135 · `5a9f1a04` · `abfba69d` | 26952 / 11028, 17060 / 13712 | `0x676d88` · 2809 |
| `smoke_b135_oldshim_1`, `_2` | 135 · `5a9f1a04` · `121f3c7f` | 25552 / 7360, 8900 / 22832 | `0x676d88` · 2809 |

[First dump](stack.txt) · [All eight dump reports including the earlier audit](stack_all.txt) · [Offline symbolizer](../../../tools/symbolize_dmp.py). Only the exception is a confirmed instruction location. The other lines are stack candidates, including data and possibly stale addresses. The tool compares 16 captured bytes with the matching executable. All eight fault locations match.

## Missing game data and comparison captures

The configured Steam installation had 28 files and no subdirectories in `Data`. Its last write was 04:36:01 UTC. `RendererInfo.txt` selects package 13, HDR on, Bloom off and AA 0. `ShaderBuffer::Load` looks under `Data\Shaders`, which was missing along with `shaderpackage013.sdp`. The archive manifest check passed. The directory timestamp alone cannot identify how these files went missing.

| [sig_c42 at 04:11 UTC](sig_c42_t1000.png) | [sig_c44 at 04:42 UTC](sig_c44_t1000.png) |
| --- | --- |
| ![Visible Scamp and terrain](sig_c42_t1000.png) | ![Scamp label and HUD over a flat brown background](sig_c44_t1000.png) |

Both sessions used build 323 and shim `756afb4b`. Their manifests differ only in session ID and creation time. The renderer reports are identical. At frame 1000 the same Scamp label appears in both. In `sig_c43`, `sig_c44` and `sig_c45`, all 20 evenly spaced samples per session showed one flat color across the upper central region (x 128–511, y 96–191). At frame 1000 in `sig_c44` it was RGB (47, 18, 0). The working session logged LandFuse shader recognition, the blank session did not. Missing shaders are a plausible explanation for both symptoms. A matched intact-data control is needed to establish causality.

## Controls and classification

- Both shims crashed with the same mock plan, unseeded starting position and save hash prefix `4310669a8834`. The 20 older `R1_s1_r1` through `R1_s5_r4` sessions passed with build 135 and the older shim. They used a different driver, seeded positions, senses and timeline. The shim parsed 36 PDB offsets in the current runs, 33 in the old-shim smoke runs and 45 in the sampled R1 logs. These counts do not isolate a cause.
- The exterior crosshair pointed at `00185FE1` in six crashes. `smoke_cleanup_b135_2` crashed with target zero. The reference is Aelwin Merowald (`ACHR` → `NPC_` base `00185FE0`), initially placed inside Weye. The base model `Characters\_Male\skeleton.nif` contains no render geometry. No evidence ties the failing material to the actor.
- [Wave 7, run 4](../../static_audit/runs/tier1_wave7/summary_report.md) hit the same function during `player.moveto 00185FE1` on `81c0ecd` (audit build 1, local symbols from build 355, PID 16272, RVA `0x695566`, line 3305). Its stack contains a regular world draw without the autosave sequence. The installation state of that run is unknown.
- The signature differs from [G-104](../G-104/README.md) light-list access, [G-154](../G-154/README.md) shader teardown and [G-156](../G-156/README.md) save-record sizing. No matching G-158 through G-189 entry was found. Upstream `4928a2d` has the same ParallaxShader.cpp as `81c0ecd`, which already includes [#150](https://github.com/new-coke/viblivion/pull/150). No identified open PR addresses this failure. Current main was not run.

## Standalone reproduction candidate

1. In `Oblivion64.exe`, enable **Save on Travel** and load the save inside Aelwin Merowald's house in Weye. If the save is named `weye`, open the console and enter `load weye`.
2. Face **Door to Weye** and activate it.
3. Observe the game exit as the exterior loads and the travel autosave starts.

The automated door route reproduced seven times. The standalone route remains unverified. The [earlier audit script](../../static_audit/runs/tier1_wave7/repro/s128_resurrect.txt) used a different transition.
