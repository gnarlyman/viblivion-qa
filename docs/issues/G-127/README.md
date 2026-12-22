# G-127: #115 animates particle flames at 60 Hz above 60 FPS

| Field | Value |
|---|---|
| **ID** | `G-127` |
| **Domain** | Game Issue (`viblivion`): Rendering / animation cadence (#115 fixed-step simulation) |
| **Status** | **Covered by [#115](https://github.com/new-coke/viblivion/pull/115)** (`ea6d9bc`). [fork #27](https://github.com/gnarlyman/viblivion/pull/27) closed. Fire particles moved only on simulation ticks. Identical frame pairs at 240 FPS fell from 4/15 to 0/15 on build 270. |
| **Related** | [`new-coke/viblivion#115`](https://github.com/new-coke/viblivion/pull/115) (read only), [`G-118`](../G-118/README.md) |

## Finding

#115 moves `UpdateTempEffects`, `UpdateProcessLists`, `UpdateCellAnimations` and `RunAnimations` into a fixed 1/60 s tick. `SimInterp` interpolates node transforms between ticks, but not particle systems. So above 60 FPS, a brazier flame (and effect-shader particles) only changes on frames that run a tick. At 240 FPS, three of every four frames repeat the previous flame. On `main`, every frame changes. The flames look like 60 FPS animation on a high-refresh display. Nothing is missing or wrong in the content.

## Evidence

`@repro` [`g127_repro.txt`](g127_repro.txt): `WarehouseLock`, first person, still camera, `PlaceAtMe 0001353F` (brazier), 16 screenshots with `@wait 1f` between them. Each screenshot step spans about 3 rendered frames. The table counts pairs of successive shots with no pixel change over 20 (about 200 to 350 flame pixels change otherwise).

| Build | Runs | Unchanged pairs | Pattern |
|---|---|---|---|
| `main` `04cedf5` (b164) | V#9750, V#9748 | 0/15, 0/15 | changes every shot |
| #115 `f896df4` (b163) | V#9749, V#9751 | 4/15, 4/15 | every 4th pair identical, as expected for 3-frame samples of a 4-frame tick |

The two repeats of each build are identical, which meets H-31. In the [`G-118`](../G-118/README.md) fire test on #115 at 240 FPS, one of the 7 consecutive-frame pairs was also unchanged (V#9680).

![#115 240 FPS](g127_v9749_pr115_b1.png)

## Possible fix

Advance particle-system and effect-shader particle time by the frame delta outside the tick, or interpolate them as `SimInterp` does for nodes. Spawn counts then need the [`G-118`](../G-118/README.md) handling. Not prototyped (time-boxed).

## Doubts

The test used 240 FPS only and has not been checked at 144 FPS. Camera, actor animation and UI cadence on #115 were not covered in the time box, apart from what these still-camera shots show.

## Fix (fork branch `fix/g127-particles-per-frame-pr16`, `1651bea`, base #16 `10386f2`, build 223)

- **The original repro showed no flame.** `SE32Brazier` 0001353F is an unlit bowl hidden under the HUD. Its "every 4th pair identical" result came from the first-person hands.
- **New repro.** [`g127v2_240.txt`](g127v2_240.txt) (also [`_144`](g127v2_144.txt), [`_60`](g127v2_60.txt)): an open fire `ActivatorFlameNode6` 0006717F placed 150 u ahead, HUD hidden, 16 shots one frame step apart. The metric counts consecutive pairs whose fire box changes by under 20 levels.
- **How the fix works:**
  - During the tick, `NiPSysUpdateCtlr::Update` notes each particle system it updated, holding a reference.
  - In `Main::OnIdle`, after `RenderThreadSync()` (render thread idle), main advances them with `Do_UpdateSystem` by `fInterpAlpha` of a tick.
  - Emission stays on the tick, so spawn counts are unchanged.
  - Effect-shader particles get the same lead added to the draw timer (`ParticleShader::fTimerLead`).
  - The lead is off for frames of 15 ms or longer, in menus, and for tiny alphas.
  - Size: +116 lines in 7 files, all under `#ifdef VIBLIVION`.

| Claim | Verdict | Runs |
|---|---|---|
| 240 FPS fire changes every frame | **passed** | b175 V#10853, V#10861: 4/15 unchanged; fix b223 V#10901, V#10902: 0/15; main b164 V#10862: 0/15 |
| 60 FPS unchanged vs #16 | **passed** | V#10908 (b223) vs V#10875 (b175): all 16 shots bit-identical |
| Spell fire on an actor at 240 FPS (G-118 script) | **passed** | b175 V#10878: 29.40, 6/7 frames change; fix V#10909, V#10879, V#10822: 29.65–30.18, 7/7 |
| No change at 60 FPS on 6 magic/particle scenarios | **passed** | b223 vs b175, all identical: V#10911–V#10916 |
| 144 FPS | **unverified** | each 1-frame shot step there spans about 3 frames, so all builds show 0/15 |

![fire strip 240 FPS](g127_fire_strip_240.png)

The fire strip: rows are b175, fix b219 (the same lead before the 60 FPS gate was added) and main; columns are consecutive shots.

**Not fixed, still at 60 Hz on #115/#16:**
- first-person arms (4/15 unchanged pairs at 240 FPS on b175 and on the fix)
- flipbook / texture-transform flame animation
- fire-light flicker (not checked)

The tests used the harness's `bPhysicsInterpolation=0`.