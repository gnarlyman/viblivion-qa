# G-136: "Loading area..." and a stall frame after a console teleport into a new outdoor cell (#113 threaded rendering)

**Classification:** Game Issue (`viblivion`), `Rendering / Vulkan` render thread (#113) × cell loading (`ModelLoader` / `IOManager`) — introduced by new-coke/viblivion#113 (threaded rendering), present on fork PR #16 (`10386f2`, build 175) and on #113 alone (`45bbd7e`, build 165). Not on `main` (151 `30628bd`), not on #115 alone (147), not in Retail.

**Status:** ROOT-CAUSED and FIXED on fork PR [gnarlyman/viblivion#21](https://github.com/gnarlyman/viblivion/pull/21). The branch is `fix/loading-area-after-menu-pr113`, commit `0a8f24a` on top of `10386f2`, built as build 204. See "Root cause" and "Fix verification" below. The standalone repro has only been checked through the harness console replay, not by hand.

## Root cause (traced with scratch diag builds 196/199/200/202/205, not pushed)

1. `src/TESShared/IOManager.cpp:1019` (`10386f2`): `IOManager::UpdateQueue` starts its 5 ms post-process budget with `QueryPerformanceCounter(&imaxTime)`.
2. `IOManager.cpp:1026-1029`: #113's `RenderThreadTouch(RT_TOUCH_LOADS)` after the first `Pop()` then waits for the render thread's in-flight frame, which can take up to about a frame. The budget is used up by the wait, so only **one** finished load is attached per frame while the render thread is busy.
3. In the repro (game hour 19.87), the first unpaused frame enables 6 lamp lights through `TESObjectREFR::Enable` (`TESObjectREFR.cpp:7829`, caller resolved from the PDB). They are spread over 4 cells, and one (`00003489`) is in the destination cell `0001BD1E`.
4. Next frame:

   | Build / run | UpdateQueue | `PlayerCharacter::Update` (`PlayerCharacter.cpp:5784`) |
   |---|---|---|
   | #16 diag, V#10220 | `post 6->5` | `IsFileQueuedForCell` = true, so `ShowLoadingMenu` + `LoadQueuedPriority` (the io 17 + ai 16 ms frame) |
   | main diag, V#10221 | `post 6->0` | `forCell 0` |
   | #16 + fix diag, V#10246 | `post 6->0` | `forCell 0` |

The console and `setpos` are incidental. The trigger is a burst of finished loads on the frame before an unpaused cell change, here the lights switching on at dusk. It is not menu mode itself: in menu mode `OnIdle` already syncs the render thread, so loads drain while a menu is open.

**Other menus and plain walking:**
- Diag runs found no queued references at any unpaused cell change:
  - `s_door_exit`, crossing 7BC4→7BC5 (V#10256);
  - `s_city_chorrol`, crossing 084C→084B (V#10257);
  - `s_cell_tour` (V#10258);
  - `s_walk` (V#10247);
  - `s_g67_wtap_inventory_probe` (V#10251; interior, no cell change).
- Not reproduced on a plain walk. It is only player-visible when loads finish right at a cell change (teleport/setpos, dusk light switch-on, possibly fast travel near a border). Long-distance travel is unverified.

## Fix

Commit `0a8f24a` changes `IOManager::UpdateQueue`: when `pPostProcessQueue->GetCount()` is nonzero, it calls `RenderThreadTouch(RT_TOUCH_LOADS)` **before** the budget starts. The existing touch stays and becomes a no-op once synced. This adds no new waits.

## Fix verification (`--shim --weather-sync`)

| Claim | Runs | Verdict |
|---|---|---|
| No "Loading area..." in `s_pr81_icmarket_flicker` | 204: V#10237, V#10238, V#10239, V#10265 (none). 175: V#10187, V#10204, V#10205, V#10276 (all). Retail R#6286 (none). | passed |
| No io+ai 33 ms stall frame at t≈117.96 s | 204: 0/3. 175: 3/3. | passed |
| No regression | 5-scenario sweep (`s_door_exit`, `s_city_chorrol`, `s_cell_tour`, `s_walk`, `s_pr81_icmarket_flicker`). 204 runs V#10262-10268, 175 runs V#10270-10277. Direct 175 vs 204 visual 98.6-100 %, every screenshot pair inspected and identical (`shots/reg_175_vs_204.png`). Headline vs Retail +0.24 to +0.37 pp for 204. | passed |
| Plain walk / inventory trigger it | see above | not reproduced (unverified for long travel) |

Reports:
- `sweep_204_reg.json`, `sweep_175_reg.json`, `cb_175_204.json`
- montages `shots/fix204_f1827.png`, `shots/fix204_f1857.png`, [`retail_175_fix_f1827.png`](retail_175_fix_f1827.png)

PR assets are on `gnarlyman/viblivion-qa` branch `assets/pr-loading-area-pr113` (`cc15844`).

## What the player sees

After teleporting with the console to a nearby outdoor spot in the Imperial City Market District and closing the console, the game freezes for one extra frame and shows **"Loading area..."** above the compass for 2-3 seconds. On `main` and in Retail the same steps show no message and no extra frame.

## Standalone repro (Oblivion64.exe, any save)

Paste into the console (`~`, then `Ctrl+V`):

```
coc ICMarketDistrict01
```

Wait for the load to finish, open the console again and paste:

```
set gamehour to 19.8722
player.setpos x 33432.81
player.setpos y 71352.04
player.setpos z 3342.82
player.setangle x 25.32
player.setangle z 184.47
```

Leave the console open for about 4 seconds, then close it. **Failing behavior (#113 / PR #16 builds):** "Loading area..." appears at the bottom of the screen for about 2-3 s as soon as play resumes. (The `setpos` moves the player from cell `0001BD1F` to `0001BD1E`; the cell change happens on the first unpaused frame.)

## Harness evidence

Scenario: [`s_pr81_icmarket_flicker`](https://github.com/gnarlyman/viblivion-qa/blob/main/scenarios/scripts/s_pr81_icmarket_flicker.txt) (`--shim --weather-sync`, Retail golden R#6286). Shots f1827 / f1857 / f1887 are 0.65-1.65 s after the cell change.

| Build | Runs | "Loading area..." in f1827-f1887 | f1827 visual match |
|---|---|---|---|
| 175 fork #16 `10386f2` | V#10187, V#10204, V#10205 | yes, all 3 shots, all 3 runs | 31.5 % |
| 165 #113 alone `45bbd7e` | V#10207 | yes | 32.8 % |
| 147 #115 alone | V#8992 | no | 84.0 % |
| 151 `main` `30628bd` | V#9274 | no | 90.2 % |
| Retail | R#6286 | no | — |

Screenshots: [`icmarket_f1827.png`](icmarket_f1827.png), `shots/icmarket_f1857.png`, `shots/icmarket_f1887.png` (Retail / main / #115 / #16), `shots/icmarket_f1827_175reruns.png` (three #16 runs + #115), `shots/icmarket_f1887_165.png` (#113 alone vs #16).

Frame timing (`FPSPhases.csv`): every #113 run has one extra 33-34 ms frame at t = 117.94-117.96 s with `io` = 17 ms + `ai` = 16-17 ms, which is the cell-change frame (state frame 1074 ≈ 102.033 s + 952/60 s). `main` and #115 have no such frame. That is the synchronous `ShowLoadingMenu()` (`Interface` idle + `appMain->Swap()`) plus `LoadQueuedPriority(IO_TASK_PRIORITY_VERY_HIGH)`.

## Suspected cause (initial hypothesis, superseded by "Root cause" above)

`PlayerCharacter::Update` (src/Oblivion/AI/PlayerCharacter.cpp ~5783 at `10386f2`): on a player cell change it calls `tes->ShowLoadingMenu()` and a blocking high-priority load **only if `pModelLoader->IsFileQueuedForCell(GetParentCell())`**. On #113 builds, files for the destination cell are still queued when play resumes, although the console was open for ~4 s; on `main` they have finished. So loads queued during menu mode (the `setpos` was executed with the console open) do not finish, or are not post-processed, while a menu is open on #113. Candidates to check: #113's `RenderThreadTouch(RT_TOUCH_LOADS)` in `IOManager::UpdateQueue` / `ModelLoader::UpdateAttachDistant3DQueue`, and any render-thread gating of the IO post-process queue during menu mode. If confirmed, the same stall + message would follow any menu (inventory, map, console) left open while the world around the player is streaming.

## Not this

- Not the shim frame skew (the one-frame shim skew on #113 builds, tracked separately): the message persists across three shots 30-60 frames apart and the extra load frame appears in the game's own `FPSPhases.csv`.
- Not PR #16-specific: #113 alone shows it.


Other montages and the analysis scripts stay in the local notes folder `E:\ViblivionQA\notes\bughunt_pr16\` (`shots/`).
