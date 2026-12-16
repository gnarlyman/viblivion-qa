# G-118: High-FPS Particle Starvation & Combat Stutters in NPC Spell Effect Shaders (`ParticleShaderProperty::UpdateParticles`)

| Field | Value |
|---|---|
| **ID** | `G-118` |
| **Domain** | Game Issue (`viblivion` High-FPS Parity — `TES4_FPS_UNLOCK`) / Rendering & Magic Shaders (`ParticleShaderProperty`) |
| **Category / Title** | `ParticleShaderProperty::UpdateParticles` Integer Truncation Starves & Burst-Stutters NPC Spell Effect Shaders Above `72–216 FPS` (Amplified by PR #113 FPS Gains) |
| **Status** | **FORK PR OPEN — [`gnarlyman/viblivion#24`](https://github.com/gnarlyman/viblivion/pull/24) (2026-12-16). FIX ON FORK — [`gnarlyman/viblivion` `fix/particle-spawn-high-fps`](https://github.com/gnarlyman/viblivion/tree/fix/particle-spawn-high-fps) `b0c26d4` (on `origin/main` `04cedf5`); verified 60/144/240 FPS (see "Fix" below). Still open on `main`. Not reproduced on #115 (fixed 60 Hz effect tick).** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113) (amplifies exposure via higher combat FPS + [`G-119`](../G-119/README.md) combat shader-trim hitches) |

---

## Summary

In `oblivion` / `viblivion` when running above `~72–216 FPS` (depending on the spell shader's particle lifetime), active-effect spell shaders on NPCs and mages — such as Fire Damage (`000852FE`), Frost Damage (`0008982B`), Shield, and Summon aura particles — **starve completely or stutter in erratic puffs** after the initial `0.5–1.5 s` burst wears off.

Although the root truncation bug already exists on `origin/main` (exposed whenever `TES4_FPS_UNLOCK` runs at high FPS), [PR #113](https://github.com/new-coke/viblivion/pull/113)'s `+41%–72%` frame-rate speedup pushes more scenes across the `72–216 FPS` starvation cliff while its synchronous `TrimmedOf` shader/pipeline hitches ([`G-119`](../G-119/README.md)) cause occasional slow combat frames that suddenly emit short particle bursts when frame times momentarily exceed the threshold.

Under `RenderThread=1`, live Conjurer mid-cast combat and defeat (`InterruptCast`, projectiles, membrane swirls, summon rings) showed **no RenderThread-specific orb flicker or cast-origin corruption**; and under `VIBLIVION_OPT=RenderThread=0`, PR #113 matched `origin/main` bit-for-bit across both `60` and `240 FPS`.

---

## Root Cause (`src/BSShader/ParticleShaderProperty.cpp:569-625`)

Inside `ParticleShaderProperty::UpdateParticles(float afTime, bool abNeedsOffset, bool abGenerateNew)`:

```cpp
float fDelta = fabs(afTime - fTimer);
SInt32 iCount = ParticleShader::GetNumParticles();          // 120 when eShaderLevel >= 2
SInt32 iMax = (SInt32)(fMaxParticleRatio * iCount);         // e.g. 0.9 * 120 = 108
SInt32 iLimit = (iCount >= iMax) ? iMax : iCount;
SInt32 iSpawn = (SInt32)(iLimit * (fDelta / fLifetime));    // integer truncation!
...
fTimer = afTime;                                            // unconditionally advances timer!
```

1. **Integer truncation with no remainder carry-over:** Whenever a single frame's `fDelta` is smaller than `fLifetime / iLimit` (i.e. when `FPS > iLimit / fLifetime`), `iLimit * (fDelta / fLifetime) < 1.0`, so `iSpawn` truncates to `0`. Because line 624 unconditionally sets `fTimer = afTime`, the elapsed `fDelta` is thrown away and **never accumulates**.
2. **Real FPS cutoffs (`iCount = 120`, `fMaxParticleRatio = 0.9` -> `iLimit = 108`):**
   - **Frost / Shield / Summon shaders (`fLifetime = 1.5 s`):** continuous particle emission dies above **`72–80 FPS`** (`108 * 0.00833 / 1.5 = 0.60 -> 0` already at `120 FPS`).
   - **Fire Damage `000852FE` (`fLifetime = 0.5 s`):** halves density at `120 FPS` and **starves completely to `0` particles above `216 FPS`** (`108 * 0.004167 / 0.5 = 0.90 -> 0` at `240 FPS`) once `Init()`'s initial `fDelta = 0.166 s` particles expire.
3. **Why it looks like "stutter" in variable-FPS combat:** Smooth combat frames spawn `0` particles, then any slightly slower frame (`fDelta >= fLifetime / iLimit`) spawns `1` particle, creating intermittent flicker/stuttering puffs.

---

## Standalone In-Game Reproduction Steps (`Oblivion64.exe` only, any save)

1. Launch `Oblivion64.exe` with `Display:iPresentInterval=0` and `Display:iMaxFPS=240` (or `0` uncapped on a fast desktop).
2. Load any save, open the console (`~`), run `coc YellowTickCave02` (or stand in front of any NPC), click an NPC in the console (or run `player.placeatme 000277F0 1 160 0` and click Earana), type `tai`, and run:
   ```text
   pms 000852FE 6
   ```
   *(6-second Fire Damage effect shader; `pms 0008982B 6` shows Frost starving already at `120 FPS`).*
3. Observe after the first `~0.5 s` (`fLifetime = 0.5 s`): at `240 FPS` (and `120 FPS` for Frost `0008982B`), **all flame particles vanish completely** for the remaining `~5.5 s` while the shader is active.
4. Run `SetNumericINISetting "iMaxFPS:Display" 60` and repeat `pms 000852FE 6`: dense flames burn continuously for the full `6 s`.

---

## Verification Evidence (`s_yt_particle_fps_shim`, `YellowTickCave02`, `1280x720`)

Controlled close-up of `Earana` (`000277F0`) under Fire Damage `000852FE` (`mean_abs_diff` / changed pixels vs clean unlit baseline at `+1.50 s` after `Init()` burst expires, shot `f02819`):

| Build / Mode | FPS | `+0.20 s` (`Init()` burst `f02741`) | `+1.50 s` (`f02819` steady-state) | Visual Result |
| :--- | :---: | :--- | :--- | :--- |
| **`origin/main` (`b624331c`)** | `60` | `53.70` / `108,516 px` (`run 17`) | **`56.39` / `113,856 px`** | Roaring continuous flames |
| **`origin/main` (`b624331c`)** | `240` | `51.13` / `127,961 px` (`run 18`) | **`10.51` (particle region = 0)** | Flames dead (orange membrane only) |
| **PR #113 (`RenderThread=0`)** | `60` | Bit-identical to `main@60` (`run 19`) | **`56.39` / `113,856 px`** | Bit-identical to `main@60` |
| **PR #113 (`RenderThread=0`)** | `240` | Bit-identical to `main@240` (`run 20`) | **`10.51` (particle region = 0)** | Bit-identical to `main@240` |
| **PR #113 (`RenderThread=1`)** | `60` | Continuous flames (`run 21`) | Continuous flames | Clean flames at 60 FPS |
| **PR #113 (`RenderThread=1`)** | `120` | Continuous (`run 22`) | **`39.29` / `116,694 px`** *(Frost `0008982B` already `0`)* | Halved Fire; dead Frost |
| **PR #113 (`RenderThread=1`)** | `240` | `46.80` / `88,374 px` (`run 23`) | **`3.33` / `4,959 px`** | Zero fire particles |

Live Conjurer mid-cast combat & defeat (`s_yt_combat_midcast`, `run 24` @ `60 FPS`, `run 30` @ `240 FPS`) ran cleanly with no `RenderThread=1` orb flicker or cast-origin corruption.

### Visual Comparison (`+1.50 s` Fire Damage EFSH `000852FE` on `Earana`, `f02819`)

| `origin/main` @ `60 FPS` | PR #113 (`RT=1`) @ `120 FPS` |
| :---: | :---: |
| ![main 60 FPS](g118_fire_60fps_base_f02819.png) | ![PR113 RT=1 120 FPS](g118_fire_120fps_rt1_f02819.png) |

| `origin/main` @ `240 FPS` (Starved) | PR #113 (`RT=1`) @ `240 FPS` (Starved) |
| :---: | :---: |
| ![main 240 FPS](g118_fire_240fps_base_f02819.png) | ![PR113 RT=1 240 FPS](g118_fire_240fps_rt1_f02819.png) |

---

## Fix (fork branch `fix/particle-spawn-high-fps`, `b0c26d4`)

The earlier suggestion (hold `fTimer` back) does not work: `fTimer` is also the shader's time (`ParticleShader.cpp`, `fVars[0] = fTimer`), so it must advance every frame. The fix adds a separate `fSpawnTime` (`#ifdef VIBLIVION`; `TES4_FPS_UNLOCK` is not defined in `main`'s build, so a first prototype guarded by it compiled to nothing, build 167). For frames shorter than 15 ms, particles spawn on whole 1/60 s steps of the effect clock, each step spawning the vanilla 60 FPS count; the remainder carries in `fSpawnTime`. `InitParticleData` and `RewindTimer` keep it in step. Frames of 15 ms or longer take the vanilla path, so 60 FPS is unchanged.

**Verification** (`@repro` [`g118_240_repro.txt`](g118_240_repro.txt), `WarehouseLock`, third person, `player.pms 000852FE 6` then `0008982B 6`, 640x480, `--shim`; fire = mean abs diff vs pre-cast frame, averaged over 8 shots 250 ms apart; burst = consecutive frames that changed):

| Build | 60 FPS | 144 FPS | 240 FPS |
|---|---|---|---|
| `main` `04cedf5` (b164) | V#9663: 23.41, burst 7/7 | V#9664: 21.49 | V#9665: **1.52 (no fire), burst 0/7** |
| fix `5f08dac` = `b0c26d4` tree (b173) | V#9718, V#9720: **23.41, bit-identical to main** | V#9721: 25.08 | V#9716, V#9719: **25.96, burst 7/7** |
| #115 `f896df4` (b163) | V#9678: 23.34 | V#9679: 26.70 | V#9680: 24.30, burst 6/7 |

| `main` @ 60 (V#9663) | `main` @ 240 (V#9665) | fix @ 240 (V#9716) | #115 @ 240 (V#9680) |
|:---:|:---:|:---:|:---:|
| ![](g118_v9663_main_60_fire3.png) | ![](g118_v9665_main_240_fire3.png) | ![](g118_v9716_fix_240_fire3.png) | ![](g118_v9680_pr115_240_fire3.png) |

**#115:** its fixed 1/60 s simulation tick runs `UpdateTempEffects` with a 1/60 s delta, so effect particles spawn at the 60 FPS rate at any frame rate and the starvation does not occur. The fix is still needed on `main` and on any stack without #115; on top of #115 it is inert (deltas are never under 15 ms). Frost differences are too small to measure in this framing.

Doubt: one run per FPS on main; fix runs repeat bit-identically (V#9716 = V#9719, V#9718 = V#9720).

### Multi-FPS check (2 runs per cell)

Same script and metric (scripts with `@fps 60/144/240`, `--shim --shim-fps` to match). Fire = mean abs diff vs the pre-cast frame over 8 shots; burst = consecutive frames that changed.

| Build | 60 FPS | 144 FPS | 240 FPS |
|---|---|---|---|
| `main` `04cedf5` (b164) | V#9663, V#9786: 23.41, burst 7/7 | V#9664, V#9788: 21.49, burst 7/7 | V#9665, V#9785: **1.52, burst 0/7 (no fire)** |
| fix `b0c26d4` tree (b173) | V#9718, V#9720: 23.41, burst 7/7 | V#9721, V#9787: 25.08, burst 7/7 | V#9716, V#9719: **25.96, burst 7/7** |

Every repeat was bit-identical to its pair (same metrics and per-frame burst pixel counts), so run-to-run noise is zero under `@fps`. Verdict: **passed**. At 240 FPS the fix restores fire (1.52 → 25.96). At 60 FPS it is identical to `main`. At 144 FPS fire is slightly higher with the fix (25.08 vs 21.49), because `main` already loses some particles at 144. Frost stays near 2.3–2.7 in all cells, which is too small to judge in this framing.
