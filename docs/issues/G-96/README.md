# G-96: High-FPS Render/FaceGen (`NodeInFrustum` / `BSFaceGenNiNode`, Audit B-3) — 64 Hz Frustum Cache & Head-Tracking Stutter

- **Status:** **OPEN UPSTREAM (Draft — [`new-coke/viblivion#101`](https://github.com/new-coke/viblivion/pull/101), branch `fix/high-fps-facegen-frustum-cache` @ `98983d9`, promoted from `gnarlyman/viblivion#6`)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-96` (Static Audit `B-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B FaceGen Head/Eye Tracking & Frustum Cache |
| **Status** | **OPEN UPSTREAM (Draft — [`new-coke/viblivion#101`](https://github.com/new-coke/viblivion/pull/101), branch `fix/high-fps-facegen-frustum-cache` @ `98983d9`, promoted from `gnarlyman/viblivion#6`)** |
| **Evidence Level** | **Direct Tier-0 240.0 FPS Runtime Head-Tracking Curve (`BSFaceGenNiNode`) + 240 FPS `GetLOS` Proof (`NodeInFrustum`)** (live Win32 `UpdateEyeTracking` trace over a 34-frame `-12° -> -45°` strafe past Skingrad Guard `0002937e`: **`25/33` (`75.8%`) frozen frames with up to `3.67°` snaps on `main #103` -> `0/33` (`0%`) freezes & smooth `~0.955°` / `4.17 ms` frame (`max 1.52°`) on PR #101**; plus `g96_ael_pin_240_*`: **5/5 dense snaps + 3/3 `+4 ms` visual snaps fail `player.GetLOS` on `main #103` -> 5/5 + 3/3 (`100%`) pass on PR #101**) |
| **Source Location** | `src/TESShared/GlobalFunc.cpp:1327-1334`, `src/Oblivion/Misc/Main.cpp:789-794`, `src/TESShared/FaceGen/BSFaceGenNiNode.cpp:421-457` |
| **Guarding Scenarios** | `s_look_around`, `s_facegen_racemenu_chargen` |

## What the Player Sees

1. **Choppy NPC head and eye movement when walking past NPCs at high FPS (main continuous player-facing fix):** Whenever you walk or strafe around NPCs at 120–240 FPS, their heads and eyes do not turn smoothly with you from frame to frame. Instead, they freeze completely for 3–4 frames (`0.000°` across **`75.8%`** of frames at 240 FPS) and then lurch forward in coarse ~64 Hz jumps (up to **`3.67°`** per tick). After the fix, NPC head and eye tracking updates smoothly on every rendered frame (`0%` frozen frames, `~0.96°` per `4.17 ms` frame).
2. **4–12 ms internal delay on AI/script sight checks during fast mouse flicks (`NodeInFrustum` — does NOT affect screen rendering or pop-in):** `NodeInFrustum` does **not** control what draws on screen (`Main::DrawWorld` renders directly from live camera matrices, so it does not cause objects or shadows to pop in or disappear visually). What it gates is internal off-screen visibility queries (`player.GetLOS` / AI sight checks and frustum-culled animation/fade checks): during an ultra-fast 240 FPS mouse snap, `NodeInFrustum` keeps stale pre-turn frustum planes for `1–3` frames (`4–12 ms`) until the 64 Hz tick advances. After the fix, internal sight/visibility checks match the rendered frame immediately.

## Root Cause & Fix

Because `BSTimer::UpdateHiRes()` intentionally keeps `appTimer.GetTime()` on 15.6 ms `GetTickCount()` ticks (64 Hz) for vanilla RNG/menu parity (`LockPickMenu::Random(appTimer.GetTime())`):
1. `NodeInFrustum` cached `cullPlanes` keyed only on `appTimer.GetTime()`, leaving camera frustum culling planes **3–4 frames stale during fast 240 FPS mouse flicks**. Fix (`6259d1d`): key cache on `Main::QFrameCount()` (`Main::iFrameCounter`) alongside `appTimer.GetTime()`.
2. `BSFaceGenNiNode::UpdateDownwardPass` stepped NPC head/eye tracking by `(iCurrentFaceGenTime - iLastFaceGenTime) * 0.001f`, stuttering in jerky 64 Hz jumps (`0, 0, 0, 16 ms`). Fix (`6259d1d`): step using `appTimer.GetSeconds()` when `appTimer.QEnabled() && (1/60) - appTimer.GetSeconds() > 1e-3f`, keeping 60 Hz `GetTickCount()` FaceGen parity 100% unchanged.

## Standalone `Oblivion64.exe` Reproduction Steps

1. Launch `Oblivion64.exe` with `iPresentInterval=0` and `iMaxFPS=240` (or `iMaxFPS=0`) under `[Display]` in `Oblivion.ini`.
2. From any save (or after starting a New Game and finishing character creation), open the console (`` ` ``) and teleport to `WeyeExterior`:
   ```text
   coc WeyeExterior
   ```
   `coc WeyeExterior` closes the console automatically while loading. Once in Weye, reopen the console (`` ` ``), set daytime so Aelwin Merowald is outdoors, and pin Aelwin Merowald (`00185fe1`) dead-center in front of the player:
   ```text
   set gamehour to 12
   tai
   prid 00185fe1
   MoveTo player
   SetPos X 570
   SetPos Y 63033
   SetPos Z 960
   SetAngle Z 335
   player.SetPos X 490
   player.SetPos Y 63205
   player.SetPos Z 965
   player.SetAngle Z 155
   ```
   Close the console (`` ` ``) so `UpdateCamera` centers Aelwin directly on the crosshair.
3. **For continuous NPC head & eye tracking (immediately visible at 240 FPS):** Spawn or stand beside an NPC outdoors with AI active (no `tai`) and strafe steadily back and forth across their field of view at 240 FPS while watching their face closely. On `main`, their head and eyes noticeably hold still for several frames and snap forward at 64 Hz; with PR #101, head and eye tracking glides smoothly every frame.
4. **For internal `NodeInFrustum` / `GetLOS` timing (4–12 ms internal check only):** With Aelwin pinned above, reopen `` ` ``, turn 180° away (`player.SetAngle Z 335`, close `` ` ``), then **flick the mouse rapidly 180° back onto Aelwin** at 240 FPS. *(Note: On-screen rendering is already unaffected because `Main::DrawWorld` does not use this cache to pop world objects in/out; only internal AI/script `GetLOS` and frustum-gated checks see `1–3` stale frames / `4–12 ms` inside a single `15.6 ms` `GetTickCount()` tick, so confirming `GetLOS` manually requires an active per-frame script/quest `GetLOS` check rather than opening `` ` `` after the flick.)*
5. **Broken behavior (before fix):** `BSFaceGenNiNode` steps NPC head/eye tracking on coarse `15.6 ms` 64 Hz `GetTickCount()` ticks (`75.8%` frozen frames at 240 FPS), and during fast 240 FPS flicks `NodeInFrustum` reuses pre-turn `cullPlanes` for `1–3` frames (`4–12 ms`) causing `player.GetLOS` / internal visibility queries to report an on-screen NPC as off-screen. **After fix:** `BSFaceGenNiNode` uses per-frame `appTimer.GetSeconds()` deltas above 60 Hz (`0%` frozen frames), and `NodeInFrustum` updates immediately on the snap frame (`Main::QFrameCount()`).

## Verification & Visual Evidence (`main #103` -> `PR #101 #111` + Tier-0 Trace)

- **Tier-0 240.0 FPS NPC head & eye tracking proof (`BSFaceGenAnimationData::UpdateEyeTracking`):** Attached a live Win32 debugger trace (`DebugActiveProcess`, zero shim/PNG overhead, true `240.0 / 240.1 FPS` = `4.17 ms/frame`) while strafing across a spawned Skingrad Guard (`0002937e`, 34-frame `-12° -> -45°` yaw sweep in `138 ms`). On `main #103`, head-tracking freezes for **`25/33` frames (`75.8%`, `0.000°` delta)** and snaps up to **`3.67°`/frame** at 64 Hz; on PR #101, it updates every single frame with **`0/33` (`0%`) freezes** at a smooth **`~0.955°` per `4.17 ms` frame** (`max 1.52°`).
- **Pinned Persistent-NPC Tier-0 240 FPS `NodeInFrustum` / `player.GetLOS` Proof (`g96_ael_pin_240_b103` vs `g96_ael_pin_240_pr4`, `00185fe1` Aelwin Merowald pinned after `tai` at `(570, 63033, 960)`, `SetAngle Z 335` in `WeyeExterior`):** Rotating 180° (`335° -> 155°` onto Aelwin dead-center on the crosshair) fails `player.GetLOS 00185fe1` for `1–3` frames (`+4..+12 ms`) on **5 out of 5 dense snaps** (`10/25` queries fail) plus **3 out of 3 `+4 ms` visual snap shots** (including `HarnessShot_49.404.png` where Aelwin stands dead-center on the crosshair!) on `main #103`, whereas **PR #101 `#111` passes 5/5 dense snaps (`25/25` queries, `100%`) and 3/3 `+4 ms` visual snaps (`100%`) immediately on Frame 1 (`+4 ms`)**. Similarly, against spawned Skingrad Guard `0002937e` (`g96_pr4f2_240_b103` vs `g96_pr4f2_240_pr4`), `3/5` snaps fail at `+8 ms` (`4/5` in `+4..+12 ms` `g96_5x_b96`) -> `5/5` (`25/25`) pass on PR #101 `#111`.
- **Regression & RaceMenu checks:** `s_look_around` (`V#7573`/`V#7574`), `s_facegen_racemenu_chargen` (`V#7578`/`V#7579` — `0 px` diff vs `main #103` `V#7575`/`V#7576`), the 73-scenario 60 Hz Retail parity sweep (`0` regressions on combined stack `b102`), and 394k+ uncapped Tier-0 frames (`s_look_around` avg `1185.54 FPS`) all pass cleanly.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-96 NPC Head & Eye Tracking 240 FPS Staircase](chart_facegen_head_tracking_240hz.png)
![Bug G-96 NodeInFrustum +4 ms Snap Comparison Triptych](triptych_frustum_stale_los_240hz.png)
![Bug G-96 NodeInFrustum +4 ms Snap Blink GIF](blink_frustum_stale_los_240hz.gif)
![Bug G-96 NodeInFrustum Stale Culling Timeline](chart_frustum_stale_los_240hz.png)
