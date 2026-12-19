# r113 review: render-thread siblings of the "Loading area..." stall

Scope: code review of new-coke/viblivion#113 (45bbd7e), as carried in fork PR gnarlyman/viblivion#16 (10386f2). Diff
04cedf5..45bbd7e plus the BSShader/FpsUnlock/NiDX9 files, all read only. The known console-setpos "Loading area..."
stall (fixed by another worker in 0a8f24a, build 204) is excluded.

## Result: no new confirmed game bug

### Runs

| Run | Build | What | Result |
|---|---|---|---|
| V10283 | 175 (#16) | `_scratch/churn1.txt` | PASS, no hitch over 150 ms in world, no RT watchdog, screenshots clean |
| V10284 | 151 (main 30628bd) | same script (control) | PASS, same |

What `churn1.txt` exercises, all in game mode with no @fps:
- spawns and spell casts
- fast weather and hour changes
- disable/enable and kill/resurrect churn
- equip/unequip and view toggles
- same-world setpos

Screenshots are in `E:\ViblivionQA\artifacts\vib_run_10283\Repro_c0*.png` and `...\vib_run_10284\`. The red tint in c03-c05 is the weather (000836D5 at 20:30) and appears on both builds.

### Candidates reviewed (ranked), all unconfirmed or dismissed
1. **Local map render on main without RenderThreadTouch.** Dismissed for players.
   - Where: `TESObjectCELL::TakeLocalMapPicture` (TESObjectCELL.cpp:5775).
   - Callers:
     - `MapMenu.cpp:1542/1561`: runs in menu mode, where the RT swap is skipped.
     - `Script::TestLocalMap` (TESScriptFunctions.cpp:10183): a debug console command. The console itself is menu mode, so this is only reachable from scripts or the harness console.
   - Fix idea, if wanted: `RenderThreadTouch(RT_TOUCH_GENERAL)` at the top of TakeLocalMapPicture.
2. **SpeedTree global camera and time set by `BSTreeManager::Update` while the RT draws** (BSTreeManager.cpp:419/449, no touch). Possible one-frame LOD or billboard mismatch. Not observable in the runs. Low priority.
3. **FaceGen MUTABLE packed-vertex writes during the RT draw.**
   - `UpdateAllChildrenMorphData` does call `RenderThreadTouch` (BSFaceGenNiNode.cpp:260). Covered.
4. **HUD effect-icon pending hold** (HUDMainMenu): ordering only. A held value can overwrite a newer one within a frame. Benign.
5. **Dismissed as safe:**
   - `CalculateLightValue` skip (MiddleHighProcess.cpp:5707)
   - pFactory deferral
   - bound-volume deferral (applied at every sync)
   - DeleteActiveEffectIcons
   - BSTextureManager::Update
   - WinMain inactive path
   - quit/reset sync
6. **Not #113:**
   - s_oblivion_plane missing scamp: also on 147 (#115 alone).
   - The #112 Detach revert in the 04cedf5..45bbd7e diff comes from the merge-base: #113 is based before #112. Correction (lead, 2026-12-16): #16 `10386f2` does **not** contain #112 `30628bd` either; the `ChangeProcessLevel` guard it adds to `TESObjectCELL.cpp` is absent on #16, so #16 still has the G-53 crash on quit while a summon fades out until it is rebased on `main`.

Limitations: one run per build. These are stress or crash checks, not pixel parity; harness frame skew on #113 builds was not compared.
