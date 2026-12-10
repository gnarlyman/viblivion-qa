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
| **Evidence Level** | **Direct Tier-0 240 FPS Runtime `GetLOS` Proof (`NodeInFrustum`)** (`g96_ael_snap_240_b103` vs `g96_ael_snap_240_pr4` persistent Aelwin `00185fe1`: **3/5 snaps fail `player.GetLOS` `+4..+12 ms` on `main #103` -> 5/5 pass on PR4 `#111`**; `g96_pr4f2_*` `3/5 -> 5/5`; `s_look_around` & `s_facegen_racemenu_chargen` pass with zero regressions) |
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

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` under `[Display]` in `Oblivion.ini`.
2. From any save or New Game, run `coc WeyeExterior`, `tai`, `player.moveto 00185fe1` (Aelwin Merowald), step back ~`150 u` so Aelwin is clearly visible (`player.SetPos X 423`, `player.SetPos Y 63139`, `player.SetPos Z 962`, `Heading 90` or look straight at him), turn 180° away, then issue a rapid 180° snap onto him immediately followed by `player.GetLOS 00185fe1` within `4–12 ms` (via console batch or flicking mouse while checking LOS/cull triggers), and walk past an NPC who head-tracks you.
3. **Broken behavior (before fix):** `player.GetLOS 00185fe1` falsely reports `can't see Aelwin Merowald` for 1–3 frames (`4–12 ms`) after fast 240 FPS turns even while he stands in plain sight on screen (note: `Main::DrawWorld` still renders the NPC visually on screen, while frustum/LOS queries and `Animation`/`BSFadeNode` cull gates lag behind), and `BSFaceGenNiNode` head/eye tracking uses 15.6 ms 64 Hz `GetTickCount()` steps. **After fix:** `player.GetLOS` succeeds immediately on the turn frame (`5/5` snaps).

## Verification & Visual Evidence (`main #103` -> `PR4 #111`)

- **Persistent-NPC Tier-0 240 FPS `NodeInFrustum` / `player.GetLOS` Proof (`g96_ael_snap_240_b103` vs `g96_ael_snap_240_pr4`, `00185fe1` Aelwin Merowald in `WeyeExterior`):** Rotating 180° (`Heading 335 -> Heading 155`) 5 times onto Aelwin fails `player.GetLOS 00185fe1` for `1–3` frames (`+4..+12 ms`) on **3 out of 5 snaps** on `main #103` (including `+4 ms` screenshot `HarnessShot_11.004.png` and `+8 ms` `HarnessShot_11.808.png` where Aelwin is plainly visible on screen!), whereas **PR4 `#111` passes 5/5 snaps (`25/25` queries, `100%`) immediately on Frame 1 (`+4 ms`)**. Similarly, against spawned Skingrad Guard `0002937e` (`g96_pr4f2_240_b103` vs `g96_pr4f2_240_pr4`), `3/5` snaps fail at `+8 ms` (`4/5` in `+4..+12 ms` `g96_5x_b96`) -> `5/5` (`25/25`) pass on PR4 `#111`.
- **Regression & FaceGen checks:** `s_look_around` (`V#7573`/`V#7574`), `s_facegen_racemenu_chargen` (`V#7578`/`V#7579` — `0 px` diff vs `main #103` `V#7575`/`V#7576`), the 73-scenario 60 Hz Retail parity sweep (`0` regressions on combined stack `b102`), and 394k+ uncapped Tier-0 frames (`s_look_around` avg `1185.54 FPS`) all pass cleanly. *(Note: `BSFaceGenNiNode` live head/eye-tracking smooth stepping is backed by static code review of `appTimer.GetSeconds()` in `UpdateDownwardPass` plus `s_facegen_racemenu_chargen` `0 px` parity; an attempted close-up Skingrad Guard head-track screenshot check yielded `head_diff = 2 px` at `+8 ms` and `0 px` settled because `HarnessShot` PNG I/O stalls `> 16 ms` between consecutive shots and the guard faced away from the camera, so live 240 Hz vs 64 Hz head-tracking angle curves remain unmeasured at runtime.)*
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-96 NodeInFrustum +4 ms Snap Comparison Triptych](triptych_frustum_stale_los_240hz.png)
![Bug G-96 NodeInFrustum +4 ms Snap Blink GIF](blink_frustum_stale_los_240hz.gif)
![Bug G-96 NodeInFrustum Stale Culling Timeline](chart_frustum_stale_los_240hz.png)
