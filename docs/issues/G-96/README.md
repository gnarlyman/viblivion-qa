# G-96: High-FPS Render/FaceGen (`NodeInFrustum` / `BSFaceGenNiNode`, Audit B-3) — 64 Hz Frustum Cache & Head-Tracking Stutter

- **Status** — **Merged** [#114](https://github.com/new-coke/viblivion/pull/114) (`74618c4`) for head tracking. [#101](https://github.com/new-coke/viblivion/pull/101) closed unmerged. NPC head turns now use high-resolution frame time. #114 left the separate frustum-cache finding unchanged.
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Metadata

| Field | Value |
|---|---|
| **ID** | `G-96` (Static Audit `B-3`) |
| **Domain / Category** | Game Issue (`viblivion`) — Tier B FaceGen Head/Eye Tracking & Frustum Cache |
| **Status** | **Merged** [#114](https://github.com/new-coke/viblivion/pull/114) (`74618c4`) for head tracking. [#101](https://github.com/new-coke/viblivion/pull/101) closed unmerged. NPC head turns now use high-resolution frame time. #114 left the separate frustum-cache finding unchanged. |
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

Verified on unshimmed `Oblivion64.exe` (`[Display] iPresentInterval=0`, `iMaxFPS=240` vs. `60` / uncapped `0`) from both Level-1 New Game (even with Fortify Speed/Athletics buffs) and `weye` saves (`2+`-line blocks auto-execute on `Ctrl+V` when PR `#102` is present):

1. **Continuous NPC head & eye tracking (`G-96a` — immediately visible at 240 FPS):**
   - **(a)** Toggle **1st-person view (`R` if in 3rd-person)**. Open `` ` ``, paste Block 1, wait `~1.5 s` (`close ` `` ` `` ` if your save started outdoors`), then paste Block 2 (`keeps AI active without tai, normalizes strafe speed, places restrained Aelwin 00185fe1 directly ahead, and glides smoothly right via HoldKey 32`), watch Aelwin's eyes/head for `~1.2 s`, then paste Block 3:
   - **(b)** Console commands (`Ctrl+V`):
     ```text
     stopquest Tutorials
     stopquest MQ01
     player.PositionWorld 6200 63424 1024 4.7124 Tamriel
     fw 00038EEE 1
     set gamehour to 12
     ```
     Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, and paste:
     ```text
     player.SetPos X 6200
     player.SetPos Y 63424
     player.SetPos Z 1024
     player.SetAngle Z 270
     player.SetAngle X 0
     player.ForceAV Speed 40
     player.ForceAV Athletics 0
     SetGS fMoveNoWeaponMult 1.0
     SetGS fMoveRunMult 1.5
     SetGS fMoveRunAthleticsMult 0.0
     SetGS fMoveEncumEffect 0.0
     SetGS fMoveEncumEffectNoWea 0.0
     SetGS fMoveSneakMult 1.0
     prid 00185fe1
     enable
     moveto player
     SetRestrained 1
     SetPos X 6060
     SetPos Y 63424
     SetPos Z 1024
     SetAngle Z 90
     HoldKey 32
     ```
     Close `` ` `` and watch Aelwin's **head and eyes** track you for `~1.2 s` (`Y` glides `63424 -> ~63543.5`), then reopen `` ` `` and paste *(or swap `HoldKey 30` / `ReleaseKey 30` to glide back left)*:
     ```text
     ReleaseKey 32
     player.GetPos Y
     ```
   - **(c) Observed results:**
     - **Before (`240 FPS`):** Head and eyes freeze completely for `3/4` frames (**`75.8%` frozen frames**) and snap forward in coarse 64 Hz jumps up to `3.67°`.
     - **After (`240 FPS`):** Head and eye tracking updates smoothly on **every rendered frame (`0%` freezes**, `~0.955°` / `4.17 ms`).

2. **Internal `NodeInFrustum` / `GetLOS` `4–12 ms` snap check (`G-96b` — does NOT affect screen rendering):**
   - **(a)** Open `` ` ``, paste Block 1 (`sets 2.705 rad = 155° facing Weye cottage gate`), wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), paste Block 2 and close `` ` `` for `1+` unpaused frames (`so camera cullPlanes update`), then alternate Block 3 & Block 4 (`closing ` `` ` `` ` briefly between turns so unpaused frames update frustum planes`):
   - **(b)** Console commands (`Ctrl+V`):
     ```text
     stopquest Tutorials
     stopquest MQ01
     tai
     player.PositionWorld 490 63205 965 2.705 Tamriel
     fw 00038EEE 1
     set gamehour to 12
     ```
     Wait `~1.5 s` (`close ` `` ` `` ` if outdoors`), reopen `` ` ``, paste, and close `` ` `` briefly (`~0.2 s` unpaused render frame):
     ```text
     prid 00185fe1
     enable
     SetRestrained 1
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
     Reopen `` ` ``, paste Block 3 (`prints "<name> sees Aelwin Merowald"` and turns 180° away), close `` ` `` briefly (`~0.2 s`):
     ```text
     player.GetLOS 00185fe1
     player.SetAngle Z 335
     ```
     Reopen `` ` `` and paste Block 4 (`prints "<name> can't see Aelwin Merowald"` and faces Aelwin again; to observe the live `4–12 ms` snap lag, flick rapidly 180° back onto Aelwin while a per-frame script/quest evaluates `player.GetLOS 00185fe1`):
     ```text
     player.GetLOS 00185fe1
     player.SetAngle Z 155
     ```
   - **(c) Observed results:**
     - **Note:** On-screen rendering (`Main::DrawWorld`) is unaffected; only internal `GetLOS` and frustum-gated checks see the `4–12 ms` cache lag, and `cullPlanes` only refreshes on unpaused rendered frames (`closing ` `` ` `` ` briefly between SetAngle and GetLOS`).
     - **Before (`240 FPS`):** `NodeInFrustum` keeps stale pre-turn `cullPlanes` for `1–3` frames (`4–12 ms`), returning `0` (`FALSE`) on `5/5` snaps (`10/25` queries) even when Aelwin stands dead-center on screen.
     - **After (`240 FPS`):** Updates on the exact snap frame (`Main::QFrameCount()`), passing `5/5` (`25/25`, `100%`) on Frame 1 (`+4 ms`).

## Verification & Visual Evidence (`main #103` -> `PR #101 #111` + Tier-0 Trace)

- **Tier-0 240.0 FPS NPC head & eye tracking proof (`BSFaceGenAnimationData::UpdateEyeTracking`):** Attached a live Win32 debugger trace (`DebugActiveProcess`, zero shim/PNG overhead, true `240.0 / 240.1 FPS` = `4.17 ms/frame`) while strafing across a spawned Skingrad Guard (`0002937e`, 34-frame `-12° -> -45°` yaw sweep in `138 ms`). On `main #103`, head-tracking freezes for **`25/33` frames (`75.8%`, `0.000°` delta)** and snaps up to **`3.67°`/frame** at 64 Hz; on PR #101, it updates every single frame with **`0/33` (`0%`) freezes** at a smooth **`~0.955°` per `4.17 ms` frame** (`max 1.52°`).
- **Pinned Persistent-NPC Tier-0 240 FPS `NodeInFrustum` / `player.GetLOS` Proof (`g96_ael_pin_240_b103` vs `g96_ael_pin_240_pr4`, `00185fe1` Aelwin Merowald pinned after `tai` at `(570, 63033, 960)`, `SetAngle Z 335` in `WeyeExterior`):** Rotating 180° (`335° -> 155°` onto Aelwin dead-center on the crosshair) fails `player.GetLOS 00185fe1` for `1–3` frames (`+4..+12 ms`) on **5 out of 5 dense snaps** (`10/25` queries fail) plus **3 out of 3 `+4 ms` visual snap shots** (including `HarnessShot_49.404.png` where Aelwin stands dead-center on the crosshair!) on `main #103`, whereas **PR #101 `#111` passes 5/5 dense snaps (`25/25` queries, `100%`) and 3/3 `+4 ms` visual snaps (`100%`) immediately on Frame 1 (`+4 ms`)**. Similarly, against spawned Skingrad Guard `0002937e` (`g96_pr4f2_240_b103` vs `g96_pr4f2_240_pr4`), `3/5` snaps fail at `+8 ms` (`4/5` in `+4..+12 ms` `g96_5x_b96`) -> `5/5` (`25/25`) pass on PR #101 `#111`.
- **Regression & RaceMenu checks:** `s_look_around` (`V#7573`/`V#7574`), `s_facegen_racemenu_chargen` (`V#7578`/`V#7579` — `0 px` diff vs `main #103` `V#7575`/`V#7576`), the 73-scenario 60 Hz Retail parity sweep (`0` regressions on combined stack `b102`), and 394k+ uncapped Tier-0 frames (`s_look_around` avg `1185.54 FPS`) all pass cleanly.
- See [high_fps_physics_report.md](../../reports/high_fps_physics_report.md) and [physics_fps_audit.md](../../reports/physics_fps_audit.md).

![Bug G-96 NPC Head & Eye Tracking 240 FPS Staircase](chart_facegen_head_tracking_240hz.png)
![Bug G-96 NodeInFrustum +4 ms Snap Comparison Triptych](triptych_frustum_stale_los_240hz.png)
![Bug G-96 NodeInFrustum +4 ms Snap Blink GIF](blink_frustum_stale_los_240hz.gif)
![Bug G-96 NodeInFrustum Stale Culling Timeline](chart_frustum_stale_los_240hz.png)
