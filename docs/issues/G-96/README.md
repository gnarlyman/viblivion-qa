# G-96: High-FPS Render/FaceGen (`NodeInFrustum` / `BSFaceGenNiNode`, Audit B-3) — 64 Hz Frustum Cache & Head-Tracking Stutter

- **Status:** **STAGED (`wt_high_fps_physics` @ `6259d1d`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-96` (Static Audit `B-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Render Frustum Cache & FaceGen Tracking |
| **Status** | **PREVIEW PR4 READY (`gnarlyman/viblivion`, branch `preview/pr-high-fps-frustum-facegen` @ `98983d9`)** |
| **Evidence Level** | **Direct Tier-0 240 FPS Runtime `GetLOS` Proof (`NodeInFrustum`)** (`g96_pr4f2_240_b103` vs `g96_pr4f2_240_pr4`: **3/5 snaps fail `player.GetLOS` at `+8 ms` on `main #103` -> 5/5 pass on PR4 `#111`**; `s_look_around` & `s_facegen_racemenu_chargen` pass with zero regressions) |
| **Source Location** | `src/TESShared/GlobalFunc.cpp:1327-1334`, `src/Oblivion/Misc/Main.cpp:789-794`, `src/TESShared/FaceGen/BSFaceGenNiNode.cpp:421-457` |
| **Guarding Scenarios** | `s_look_around`, `s_facegen_racemenu_chargen` |

## What the Player Sees

1. During fast 240 FPS mouse flicks, objects near the screen edges can briefly pop or mis-cull because camera frustum culling planes stay **3–4 frames stale** (updating only at 64 Hz `GetTickCount()` ticks).
2. Nearby NPC head and eye tracking stutters in **jerky 64 Hz micro-steps** (`0, 0, 0, 16 ms`) instead of tracking smoothly at 240 Hz.

## Root Cause & Fix

Because `BSTimer::UpdateHiRes()` intentionally keeps `appTimer.GetTime()` on 15.6 ms `GetTickCount()` ticks (64 Hz) for vanilla RNG/menu parity (`LockPickMenu::Random(appTimer.GetTime())`):
1. `NodeInFrustum` cached `cullPlanes` keyed only on `appTimer.GetTime()`, leaving camera frustum culling planes **3–4 frames stale during fast 240 FPS mouse flicks**. Fix (`6259d1d`): key cache on `Main::QFrameCount()` (`Main::iFrameCounter`) alongside `appTimer.GetTime()`.
2. `BSFaceGenNiNode::UpdateDownwardPass` stepped NPC head/eye tracking by `(iCurrentFaceGenTime - iLastFaceGenTime) * 0.001f`, stuttering in jerky 64 Hz jumps (`0, 0, 0, 16 ms`). Fix (`6259d1d`): step using `appTimer.GetSeconds()` when `appTimer.QEnabled() && (1/60) - appTimer.GetSeconds() > 1e-3f`, keeping 60 Hz `GetTickCount()` FaceGen parity 100% unchanged.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` in `Oblivion.ini`.
2. Flick the camera rapidly near screen-edge objects, and walk past an NPC who tracks your character's head.
3. **Broken behavior (before fix):** Frustum planes lag up to 3–4 frames behind camera rotation, and NPC head/eye tracking updates in 15.6 ms 64 Hz steps instead of per-frame 240 Hz steps.

## Verification & Visual Evidence (`main #103` -> `PR4 #111`)

- **Tier-0 240 FPS `NodeInFrustum` / `player.GetLOS` Proof (`g96_pr4f2_240_b103` vs `g96_pr4f2_240_pr4`):** Rotating 180° onto a spawned Skingrad Guard (`0002937e`, `d = 250 u`) 5 times in a row fails `player.GetLOS` at `+8 ms` on **3 out of 5 snaps** on `main #103` (and **4 out of 5 snaps** for `1–3` frames = `4.2–12.5 ms` in the denser `+4..+12 ms` burst `g96_5x_b96`), whereas **PR4 `#111` passes 5/5 snaps (`25/25` queries, `100%`) immediately at `+4 ms` / `+8 ms`**.
- **Regression & FaceGen checks:** `s_look_around` (`V#7573`/`V#7574`), `s_facegen_racemenu_chargen` (`V#7578`/`V#7579` — `0 px` diff vs `main #103` `V#7575`/`V#7576`), the 73-scenario 60 Hz Retail parity sweep (`0` regressions), and 394k+ uncapped Tier-0 frames (`s_look_around` avg `1185.54 FPS`) all pass cleanly. *(Note: `BSFaceGenNiNode` live head/eye-tracking smooth stepping is backed by the `appTimer.GetSeconds()` switch in `UpdateDownwardPass`, while `s_facegen_racemenu_chargen` guards RaceMenu FaceGen regression parity rather than live head-tracking angle curves.)*
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-96 NodeInFrustum Stale Culling Timeline](chart_frustum_stale_los_240hz.png)
