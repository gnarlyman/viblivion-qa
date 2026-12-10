# G-96: High-FPS Render/FaceGen (`NodeInFrustum` / `BSFaceGenNiNode`, Audit B-3) — 64 Hz Frustum Cache & Head-Tracking Stutter

- **Status:** **STAGED (`wt_high_fps_physics` @ `6259d1d`) — Ready for PR**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-96` (Static Audit `B-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B Render Frustum Cache & FaceGen Tracking |
| **Status** | **STAGED (`E:\ViblivionQA\worktrees\wt_high_fps_physics`, branch `fix/high-fps-physics-audit` @ `6259d1d`)** — Stacked on `origin/main` (`9147eb3`) + PR #92 (`868ee95`) |
| **Evidence Level** | **240 Hz Matrix Executed (`b102`) Without Isolated `shim_state.jsonl` Frustum/FaceGen Probe Delta** (`s_look_around`, `s_facegen_racemenu_chargen`, 73-scenario 60 Hz sweep & 394k+ Tier-0 frames pass) |
| **Source Location** | `src/TESShared/GlobalFunc.cpp:1324`, `src/Oblivion/Misc/Main.cpp:365`, `src/TESShared/FaceGen/BSFaceGenNiNode.cpp:422-452` |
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

## Verification (`build_id=96` -> `build_id=102`)

- `s_look_around`, `s_facegen_racemenu_chargen`, the 73-scenario 60 Hz Retail parity sweep (`0` regressions), and 394k+ uncapped Tier-0 frames (`s_look_around` avg `1185.54 FPS`, `0.8435 ms` frame time) all pass cleanly.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).
