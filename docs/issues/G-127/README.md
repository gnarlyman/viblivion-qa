# G-127: #115 animates particle flames at 60 Hz above 60 FPS

| Field | Value |
|---|---|
| **ID** | `G-127` |
| **Domain** | Game Issue (`viblivion`): Rendering / animation cadence (#115 fixed-step simulation) |
| **Status** | **OPEN, minor: verified on #115 `f896df4` (b163) at 240 FPS; not on `main` `04cedf5` (b164)** |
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
