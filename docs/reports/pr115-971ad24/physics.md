# PR #115 physics replay follow-up

Archived captures compare main 322 at `66e2ce4` with PR 323 at `971ad24`. Both passes used the headless 60 FPS shim and Retail clock. Weather sync was on except in the mounted scenario, where both builds used the same unsynchronized setup. Position deltas use matching script frames from `shim_state.jsonl`. The [run ledger](runs.csv) includes the renderer settings and image scores. The five original scenarios were tested at 60 FPS. A separate set of 120 FPS mounted captures follows below.

| Scenario | Retail | Main first / repeat | PR first / repeat | 60 FPS result |
|---|---:|---:|---:|---|
| `s_phys_hover_ooze_landing` | 10530 | 12954 / 13164 | 12955 / 13165 | Passed touchdown on both builds |
| `s_phys_slope_uphill_drift` | 10528 | 12906 / 13144 | 12907 / 13145 | Passed the uphill route on both builds |
| `s_phys_chase_cam_lerp` | 9431 | 12972 / 13168 | 12973 / 13169 | Passed the camera sweep on both builds. Subpixel timing remains unverified. |
| `s_g144_horse_push_fps` | 11999 | 12868 / 13128 | 12869 / 13129 | Both pushes turned the horse as expected. Small rotation and player path differences repeated. |
| `s_phys_mounted_horse_gallop_turn_jump_slope` | 7192 | 13058 / 13095 | 13054 / 13092 | Harness premise failed. Mounted physics remains unverified. |

## Talos Bridge landing

The drop starts at Z=1950. The last airborne sample was Z=1027.90 on main and 1028.66 on the PR. Both reached the deck at Z=1023.90 on script-relative frame 1614 and stayed there. The maximum 3D position gap over the drop window was 0.779 units in each pair. The initial image similarity was only 52.22% in the first pair, with differences in the post-touchdown framing and landing pose. Similarity recovered to 98.60% by the fifth image. The near-ground samples contain no stall. [G-93](../../issues/G-93/README.md) · [Retail first shot](evidence/physics-10530-f02477.png) · [Main first shot](evidence/physics-12954-f02477.png) · [Main second shot](evidence/physics-12954-f02487.png) · [PR first shot](evidence/physics-12955-f02477.png) · [PR second shot](evidence/physics-12955-f02487.png)

## Weye uphill run

Over the 240 frames of forward input, main and PR gained 194.35 and 194.25 units of height and moved 322.56 and 322.62 units west. Maximum player separation was 0.151 units in both passes. The settled coordinates differed by 0.083 units. The finish captures show comparable placement under the cottage and different foliage detail despite a 69.45% direct image score at that frame. [G-93](../../issues/G-93/README.md) · [Main finish](evidence/physics-12906-f03174.png) · [PR finish](evidence/physics-12907-f03174.png)

## Talos Bridge chase camera

The player turned from west to north and both views followed. The position gap peaked at 0.459 units after the turn. A 275×136 pixel patch of bridge scenery gave a best integer match within one pixel on either axis across all six PR captures in each pass. The same patch matched Retail to main at zero integer shift throughout. At f02317 the PR aligned one pixel right and one pixel up relative to main, despite a direct image similarity of 61.28% for that frame. The test measures sampled framing and player position. It leaves the continuous camera transform and interpolation curve unverified. [G-95](../../issues/G-95/README.md) · [Retail at f02317](evidence/physics-9431-f02317.png) · [Main at f02317](evidence/physics-12972-f02317.png) · [PR at f02317](evidence/physics-12973-f02317.png) · [Retail late shot](evidence/physics-9431-f02345.png) · [Main late shot](evidence/physics-12972-f02345.png) · [PR late shot](evidence/physics-12973-f02345.png)

## White Horse push

From 0° on both approaches, the main turns were −70.21° and +61.33° and the PR turns were −70.66° and +61.67°. Both pairs returned identical angles. Retail turned −70.34° and +61.51°. The horse's final X on the first approach was 6655.39 Retail, 6654.87 main and 6653.28 PR. On the second approach it was 6648.03 Retail, 6648.47 main and 6648.19 PR. Maximum main-to-PR player separation was 5.99 units during the first approach and the final gap after the second was 4.28 units. The post-push player and horse framing differs slightly. The 60 FPS measurements leave the documented 240 FPS over-rotation unverified on this revision. [G-144](../../issues/G-144/README.md) · [Retail A angle](evidence/physics-11999-f03206.png) · [Retail B angle](evidence/physics-11999-f04329.png) · [Main after A](evidence/physics-12868-f03070.png) · [PR after A](evidence/physics-12869-f03070.png)

## Bay Horse route

The mount premise failed. Both V builds show the player on foot with fists raised and the horse separately visible in the shot labeled gallop. Retail and both V builds also show the horse riderless in the shot labeled turning and jump. The matched on-foot jump peaked at script-relative frame 2091, Z=394.08 on main and 394.14 on the PR. Maximum player separation across the route was 0.278 units and final separation was 0.097. The horse itself ended 234.49 units apart in the first pair and 138.55 in the repeat. Main alone differed by 367.18 units between passes. The final saved horse reference `0004E28F` had no rider in all four V runs. The replay gives no verdict on mounted gallop, mounted turning, mounted jump, slope pitch or dismount. [Main at gallop label](evidence/physics-13058-f02760.png) · [PR at gallop label](evidence/physics-13054-f02760.png) · [Retail at jump label](evidence/physics-7192-f02915.png) · [Main at jump label](evidence/physics-13058-f02915.png) · [PR at jump label](evidence/physics-13054-f02915.png) · [Repeat main at jump label](evidence/physics-13095-f02915.png) · [Repeat PR at jump label](evidence/physics-13092-f02915.png)

## Mounted controls on Talos Bridge at 120 FPS

**~~Dismount camera failed on frame review.~~ FIXED & VERIFIED (`V325`/`V326`).** The movement checks below passed. [Follow-up with main, original PR, local failure, and `V325`/`V326` fix captures](LOCAL-REVIEW.md#failed--game-issue--dismount-camera--fixed--verified-v325--v326) documents the cross-parent saddle-to-cell blend root cause and verifies continuous bridge framing across all 87 dismount frames at 60, 120, and 240 FPS.

The separate [Motion Lab captures](riding.json) used release builds 17 and 18 from main 322 and PR 323. The route placed the Bay Horse in a known position, faced it and used the player's Activate binding. The screenshots show the player in the saddle. They cover a flat bridge. The original slope and quadruped pitch remain unverified. The motion clock is simulated and the captures do not measure physical display pacing.

| Action | Main Motion Lab run | PR Motion Lab run | Result |
|---|---|---|---|
| Gallop | [452](evidence/ride-452.png) | [456](evidence/ride-456.png) | Traveled 632.38 vs 627.37 units from sample 4770 to 5110. |
| Steering | [453](evidence/ride-453.png) | [457](evidence/ride-457.png) | Turned -62.30 vs -62.58 degrees over that interval. |
| Jump | [458](evidence/ride-458.png) | [459](evidence/ride-459.png) | Peak Z 1114.57 at 4932 vs 1114.53 at 4934. Both settled at 1023.10. |
| Dismount | [455](evidence/ride-455.png) | [454](evidence/ride-454.png) | Both riders stepped off beside the horse and returned to deck height. |

The four pairs captured 922 consecutive images per build with zero repeated luminance pairs, no missing optical flow and zero screenshot timeouts. Slow or near-still frames are included. On all four routes, the horse had already turned to 1.6755 radians on main and 1.6232 on the PR before the movement input. The roughly three-degree heading difference explains much of the gallop endpoint offset. The starting headings prevent a strict straight-line path parity claim. The travel values above are endpoint distances. Each route ran once on each build, so the small distance and timing differences remain descriptive.
