# G-126: Skinned meshes drawn after the render-thread release use the wrong bone pose (#113 race; #16 stale reuse)

| Field | Value |
|---|---|
| **ID** | `G-126` |
| **Domain** | Game Issue (`viblivion`): Rendering / Vulkan / Shader (threaded rendering, skinning) |
| **Status** | **Merged** [#113](https://github.com/new-coke/viblivion/pull/113) (`94508f4`). Reuse skin matrices only for the captured frame and camera origin after refraction. Prototype counters fell from 1,083 races or 311 stale poses to zero of each. |
| **Related** | EchoEclipseWolf's wrong-pose report on [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113) (read only), fork PR #16 `dadda4b`, [`G-119`](../G-119/README.md) |

## What goes wrong

With the render thread on, main snapshots the scene (`WorldSnap`) and computes each snapshotted skin's bone matrices, then releases the render thread (`bFrozen = true`) and starts animating the next frame. An offscreen pass that runs after the release ends its own VB frame. Examples are refraction (Chameleon or Invisibility) and `RenderNormals` → `StopOffscreen`. Every snapshotted skin then looks out of date. `CalculateBoneMatrices` recomputes it from bones main is already moving, so the body is drawn in a pose from partway through the next frame.

- **#113 alone (`45bbd7e`):** the race happens.
- **Fork `dadda4b`:** while frozen, it kept a skin's existing matrices whatever frame they came from. That fixes the race. But a skin that was not computed in this frame's snapshot keeps matrices from an older frame and is drawn in an old pose.
- **Fix `b016f18`:** keep the matrices only for a skin stamped with this frame's snapshot VB frame and drawn from the same camera origin (`PosAdjust`). Any other skin is computed as it was before `dadda4b`.

## Evidence (QA counter builds, not shipped)

`@repro` [`g126_repro.txt`](g126_repro.txt): `WarehouseLock`, first person, Earana placed, three melee hits, then `player.cast 000A97CB player` (Chameleon), one more hit and a strafe, 60 FPS `--shim`. The counters log to `BoneDiag.log` once per call to `CalculateBoneMatrices` that passes the frame-ID check, sampled about every 2 s. The table shows the final sample.

| Build | Run | Snapshotted skins recomputed after release (race) | Older-frame matrices reused (stale) | Unsnapped skins recomputed |
|---|---|---|---|---|
| #113 + counters `f353932` (b169) | V#9699 | **1083** | 0 | 0 |
| fork `dadda4b` + counters `7d9ca72` (b170) | V#9698 | 0 | **311** | 1 |
| `dadda4b` + fix + counters `005d153` (b172) | V#9717 | **0** | **0** | 312 |

Without Chameleon (`setav Chameleon 50` does not start refraction), every counter stays 0 on both builds (V#9684, V#9685). So the trigger is the refraction pass, as reported.

The pushed head `b016f18` (b174, no counters) ran the same script cleanly (V#9725):

![fix, Chameleon active](g126_v9725_fix_cham1.png)

## Multi-FPS check (144 and 240 FPS)

Same script with `@fps 144` / `@fps 240` and `--shim --shim-fps` to match. Final `BoneDiag.log` sample: race = snapshotted skins recomputed after release, stale = older-frame matrices reused, unsnapped = skins not in the snapshot, recomputed live.

| Build | FPS | Runs | Race | Stale | Unsnapped |
|---|---|---|---|---|---|
| #113 + counters (b169) | 60 | V#9699 | 1083 | 0 | 0 |
| | 144 | V#9789, V#9790 | **2580, 2580** | 0, 0 | 0, 0 |
| | 240 | V#9795, V#9796 | **4287, 4287** | 0, 0 | 1242, 0 |
| `dadda4b` + counters (b170) | 60 | V#9698 | 0 | 311 | 1 |
| | 144 | V#9791, V#9792, V#9828, V#9829 | 0 ×4 | 0 ×4 | 0 ×4 |
| | 240 | V#9797, V#9798 | 0, 0 | 0, **1235** | 0, 1 |
| fix + counters (b172) | 60 | V#9717 | 0 | 0 | 312 |
| | 144 | V#9793, V#9794, V#9824–V#9827 | **0 ×6** | **0 ×6** | 0 ×6 |
| | 240 | V#9799, V#9800, V#9818–V#9823 | **0 ×8** | **0 ×8** | 1236 in V#9819 and V#9821, else 0 |

- **The race (#113) scales with frame rate:** 1083 → 2580 → 4287, the same in each repeat. `dadda4b` and the fix both remove it at every rate (0 in all 20 high-FPS runs).
- **The stale-reuse case is intermittent.** It is about 1235 skin reads from one event that happens in some runs only (combat timing; 60: 1 of 1, 144: 0 of 4, 240: 1 of 2 on b170). On b169 the same event shows as about 1242 unsnapped recomputes, and on the fix as 1236 unsnapped recomputes with **0 stale** (2 of 8 runs at 240). So the fix took its intended path in the runs where the case occurred. With the plain script it did not occur in any of the 10 runs at 144, so it was forced there (below).
- **Pushed head with no counters (b175 `10386f2`), 240 FPS:** V#9801 and V#9830 ran cleanly. The Chameleon screenshots show Earana in a normal pose, with no stretched or torn limbs.

![b175 at 240 FPS, Chameleon active (V#9830)](g126_v9830_b175_240_cham1.png)

**What triggers the stale case.** In the plain script the runs split into two timelines. In the runs with the case (V#9798, V#9819, V#9821), the `cham_*` screenshots are pixel-identical across b170 and b172, and Earana faces the player when Chameleon starts. In the other runs she has her back to the player. The extra skin is counted from the first frozen frames, before the post-Chameleon swing. [`g126_stale_repro.txt`](g126_stale_repro.txt) forces this timeline: `player.setangle z 0`, then `$npc.setangle z 180` after placement and again before the cast, with `@expect` checks on the angle. Controls at 144 FPS, one run per build:
- **Post-Chameleon hit removed:** the case still occurs. b170 V#9836 gives stale 1310. b172 V#9835 gives stale 0 and 1311 unsnapped.
- **The three earlier hits removed:** everything is 0 on both builds (V#9838, V#9837).

So the skin comes from the front-on hits before Chameleon. It is not in the render-thread snapshot, which fits a skinned blood decal on Earana. The counters cannot name the skin, so the decal remains an inference.

| Build | Forced script, 144 FPS | Race | Stale | Unsnapped (live recompute) |
|---|---|---|---|---|
| `dadda4b` + counters (b170) | V#9831, V#9834 | 0, 0 | **1339, 1339** | 1, 1 |
| fix + counters (b172) | V#9832, V#9833 | 0, 0 | **0, 0** | 1340, 1340 |

Verdict: **passed** at 144 and 240, for both the race and the stale case.

## Doubts

- The 312 unsnapped recomputes in b172 are skins that are not in the snapshot. They are computed from live bones, as before `dadda4b`, so they may still tear slightly. The 144 FPS controls (see Multi-FPS check) tie them to the hits before Chameleon with Earana facing the player, which fits a skinned blood decal. The exact skin is still not named.
- A frame-to-frame visual A/B of the pose was not captured. The evidence is the counters plus a sane screenshot.
- If one snapshot ever spans two VB frames, snapshot skins from the earlier VB frame would be recomputed live, as in #113. That never happened in these runs (race counter 0).
