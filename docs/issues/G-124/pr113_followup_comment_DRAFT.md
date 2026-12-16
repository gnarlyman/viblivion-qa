<!-- DRAFT: not posted; awaiting user approval -->

### Follow-up: a correction, and three more things I found on this PR's stack

### 1. Correction: the blue-white trunk does show on #113 alone

My earlier comment said that with this PR alone the window is usually closed. That is wrong for strong wind. My bisect used clear weather, where the wind changes little between frames, so a pass drawn with the next frame's matrices still matches the depth. A thunderstorm changes it enough to break it.

Night thunderstorm at the Bravil planter tree (`fw 00038EF1`), uncapped, 120 consecutive screenshots per run:

| Build | Runs | Glitched frames (of 120) |
|---|---|---|
| 165, #113 `45bbd7e` | V#9667, V#9669 | **8, 8** |
| 166, #113 + wind-matrix staging fix | V#9668, V#9670 | **0, 0** |

- Clear-night repro on the same two builds: 0 and 0 in all four runs (V#9627 to V#9630), as I said before.
- Real FPS is unchanged by the fix, within host noise (about 207 to 277).
- The race is in this PR's code. #115 makes it much more frequent, but it is not required.

Tested fix: gnarlyman/viblivion `fix/g124-speedtree-wind-pr113` `4cece9f`.

### 2. Wrong skinned poses after a refraction pass (G-126)

This is the wrong-pose report from EchoEclipseWolf on this PR. I could reproduce it with a Chameleon spell.

**Cause**
- Main snapshots the scene (`WorldSnap`), computes each snapshotted skin's bone matrices, then releases the render thread and starts animating the next frame.
- An offscreen pass that runs after the release (refraction for Chameleon or Invisibility, or `RenderNormals` then `StopOffscreen`) ends its own VB frame.
- Every snapshotted skin then looks out of date, so `CalculateBoneMatrices` recomputes it from bones that main is already moving. The body is drawn in a pose from partway through the next frame.

**Counters on #113 alone** (QA counter builds, not shipped; Warehouse Lock, Chameleon cast, 60 FPS):

| Build | Run | Snapshotted skins recomputed after release | Older-frame matrices reused | Unsnapped skins recomputed |
|---|---|---|---|---|
| #113 + counters (b169) | V#9699 | **1083** | 0 | 0 |
| fork `dadda4b` + counters (b170) | V#9698 | 0 | **311** | 1 |
| `dadda4b` + fix + counters (b172) | V#9717 | **0** | **0** | 312 |

- Without Chameleon, every counter stays 0 (V#9684, V#9685), so the trigger is the refraction pass.

**"Freeze the snapshot matrices" is not enough.** While the render thread is released, keep each skin's existing matrices. That removes the race (race counter 0). But a skin that was not computed in this frame's snapshot then keeps matrices from an older frame, and is drawn in an old pose (311 reuses above).

**Fix approach**
- Keep a skin's matrices only if it is stamped with this frame's snapshot VB frame and is drawn from the same camera origin (`PosAdjust`).
- Compute every other skin as before.
- Result: race 0, stale 0 in the counter build. The pushed head ran the same script cleanly (V#9725).

Tested fix: gnarlyman/viblivion `codex/combined-pr113-pr115` `b016f18`.

### 3. First-sight shader hitches that this PR makes worse (G-119)

The report was a stutter "anytime a scamp gets summoned". Only the first cold summon or cold combat spell hitches. Repeats are clean. Asset loading, audio and render-thread locks are not the cause (loader lock wait at most 0.030 ms, render-thread touch wait at most 0.01 ms per frame).

**Cause**
- The no-clip and trimmed (`TrimmedOf`) variants are new in #113. Each is a new shader module and so a new pipeline key.
- They are not in the precompiled pre-raster library (only `m.module` is) and not in the shipped manifest, which is keyed with `noClip=0`.
- On first sight, `PrepareDraw` therefore does a full `shaderc` compile plus a pipeline build on the draw thread, in the middle of the frame.

**Numbers**

| Case | `main` `b624331c` | #113 |
|---|---|---|
| Cold Weye scamp summon, first summon | 6.1 and 6.6 ms | 20.6 to 24.3 ms and 13.4 to 16.2 ms |
| Live Yellow Tick Cave combat, worst frame | 8.9 ms | 60.0 ms (`RenderThread=0`), 84.1 ms (`RenderThread=1`); 106.8 ms in another run |
| Combat frames over 15 ms | 0 of 10,819 | 4 of 14,670 (`RT=0`), 6 of 23,741 (`RT=1`) |

Repro script `g119_repro.txt` (Warehouse Lock, three scamp summons, fire and frost spells, 60 FPS, cold cache), frames over 5 ms that compiled a pipeline or shader:

| Build | Runs | Frames over 5 ms | Worst |
|---|---|---|---|
| #113 `45bbd7e` (b143) | V#9686, V#9704, V#9710 | 3, 3, 2 | 233.5, 67.5, 135.2 ms |
| #113 + fix `d89a6e2` (b168) | V#9694, V#9711, V#9712 | **0, 0, 0** | n/a |

**Fix approach**
- Until the variant's pipeline exists, draw with the regular pipeline (`noClip=0`, the pre-#113 key).
- Build the variant (`TrimmedOf` plus the prewarm pipeline) on a worker thread, deduplicated per key, and publish it through the existing prewarm merge at `Present`.
- A generation bump in `PurgeModule` discards stale results.
- Cost: one extra background pipeline per variant. `VK_RHI_SYNC_VARIANTS=1` restores the old path.

Tested fixes:
- On this PR alone: gnarlyman/viblivion `fix/g119-variant-async-pr113` `d89a6e2`.
- With #115: `codex/combined-pr113-pr115` `10386f2`.

### 4. G-118: particle spawn truncation (also on `main`)

`ParticleShaderProperty::UpdateParticles` truncates the per-frame spawn count to an integer and drops the remainder. Spell effect particles (fire at 240 FPS, frost already at 120) die out above roughly 72 to 216 FPS. This exists on `main`; #113's higher FPS puts more scenes past the cutoff. Tested fix: gnarlyman/viblivion `fix/particle-spawn-high-fps` `b0c26d4` (240 FPS fire: 1.52 on `main` V#9665, 25.96 with the fix V#9716; 60 FPS bit-identical to `main`).

### 5. G-121: macOS impact (code reading only, no macOS run)

- On MoltenVK there is no graphics-pipeline-library path (`m_bGPL = false`), so every pipeline is a monolithic Metal compile. A watchdog capture on `main` showed about 396 ms for one pipeline.
- Each #113 no-clip or trimmed variant is a new key, so on macOS each is a full compile of that size, not the 1 to 3 ms of a fast link.
- The G-119 fix above should remove these added stalls on every driver, MoltenVK included. It does not fix the base first-sight stall on `main`.
- LandFuse fused terrain shaders are created on first sight and cannot be prewarmed at startup, so they would hit the same cost outdoors.

### Not checked

- G-124: wind sway was compared only on the #113+#115 builds: the fix is pixel-identical to the unfixed build at 60 FPS, and its motion matches `main`. It was not checked in live play. The fix on this PR alone was tested only for the glitch and for FPS, not for sway.
- G-126: the fix was tested only on the #113+#115 stack, not on this PR alone.
- G-124: leaf wind timers (`fRockTime`, `fRustleTime`) are read from code only, not staged. Two uncapped runs of the fixed build were pixel-identical, so I left them alone.
- G-126: the 312 unsnapped skin recomputes in b172 were not identified (skinned decals is a guess) and may still tear slightly. No frame-to-frame visual A/B of the pose; the evidence is the counters plus a normal screenshot.
- G-119: two fixed runs on #113 (V#9711, V#9712) still had 4 and 8 non-compile frames over 5 ms. They look like host noise but are unexplained. `main` timings under my harness are clock-virtualized, so `main` could not be compared directly.
- G-118: one run per FPS on `main`. Frost differences were too small to measure.
- G-121: no macOS run; whether MoltenVK serializes the background compile against the draw queue is untested.
- One run is noisy; the counts above are from repeated runs of each build, but the host was shared.
