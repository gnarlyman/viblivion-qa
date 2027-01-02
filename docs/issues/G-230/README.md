# The player is thrown out of the world while walking: 4.6 million units a frame, and a crash when the land runs out of cell numbers

**Class:** Game Issue (physics, `bhkCharacterController` suspected; root cause open). Second fault: null pointer in `TES::LoadGridCell`.
**Seen:** `vanilla_new_evil_124` (Veyrala), build 415 (`e260a941`), 2027-01-02 04:29, Realm of Boethia (cell `0009ABA8`). Access violation at `Oblivion64.exe+0x164ea0`.
**Dump:** `F:\ViblivionQA\dumps\kept\vanilla_new_evil_124\Oblivion64.exe.21200.dmp`

## What happened
Running over open ground, no enemy near, full health, no blow, nothing cast.

| Frame | Position | |
|---|---|---|
| 6060774 | (2805, -6206, 251) | running, about 6 units a frame |
| 6060786 | (2846, -6144, 271) | last normal place |
| 6060788 | (656733, 9338623, 648042) | thrown |
| 6060790 | (1190736, 16970096, 648040) | |
| 6060806 | (3582781, 51155000, 648036) | about 1.8 million units a frame from here on |
| 6060842 | (9330470, 133295616, 648028) | last before the crash |

The direction stays the same, and health does not change. The run went to (41, 62), the throw to (0.07, 1.00). So it is not the run made faster. The height jumps by 648,000 once and then only sinks by 0.2 a frame.

## The crash
Each frame a new 5x5 grid of cells is made. The last cell number is 0x7FFF, at 134,213,632 units. Beyond that `TESDataHandler::GetCellFromCellCoord(..., 1)` returns 0, and `TES::LoadGridCell` calls `pcell->SetHasTempData(true)` on it without a look (`TES.cpp:3204` on `origin/main` `4b5297a4`, 3207 in build 417 `b77785ea`). So 417 and `main` have it too.

Stack: `TESObjectCELL::SetHasTempData` < `TES::LoadGridCell` (TES.cpp:3211) < `TES::GridArrayLoad` (3918) < TES.cpp:4230 < `Main`.

## Not known
- What threw Veyrala. The next session (build 417) ran over the same ground from the save before it, and nothing happened. So there is no sure way to repeat it yet.
- A check for null there only turns the crash into a character lost in the void. The throw is the fault to find. The dump still holds the character controller's speed and contacts.

Nearest save before it: `E:\ViblivionQA\ai_sessions\_nodes\vanilla_new_evil_124_t08015`. Every frame's keys: `E:\ViblivionQA\ai_sessions\vanilla_new_evil_124\shim.log` (last 60 KB).

## Resolution & Forensics (gnarlyman/viblivion#127, Build `#423`, `038fc2ac`)

### Root Cause (3-link chain proven from `Oblivion64.exe.21200.dmp` + `V#15571` / `V#15573`)
1. **Scaled-model & `pModelMap` lifetime races corrupted a static convex collision shape:** `TESObject::LoadGraphics`, `UnClone3D`, `Clone3D`, `QueuedModel::Run`/`Finish`, `QueueModel`, `LoadFile`, and `ClearUnusedModels` mutated `pModelMap` refcounts and `TESBoundObject::spNodeA` without serialization against zero-refcount eviction. Three surviving `hkPredGskAgent3` pairs in `pExteriorWorld` linked `colB` (`0x10cfc50f688`, `m_collisionFilterInfo = 0xd02c2001` = scaled `L_STATIC`) to both normal coordinates (`[-25917..+13685, -15341..+4013]`) and corrupted vertex `22` at `(824389.8125, 14977999.0, 5813506.0)` (`m_maxDimA = 0xff`).
2. **Havok `hkGsk` float32 overflow/cancellation turned separation into penetration:** `LastManifold[1]` (`0x10c9a2eade0`) recorded `dist = -16,088,579.0` with `norm == +unit(B - A)` (`(0.0512154, 0.931026, 0.361341)`), matching `hkGsk::handlePenetration(simplexSize = 1)`. On huge/corrupted edges (`~1.61e7`), unscaled `p1 x p0` and `edge x c` overflowed `n2 = lengthSquared3()` to `+INF` (`inf <= inf` entered `handlePenetration()`), and SSE `_mm_rsqrt_ss` `normalize3(+INF)` yields `NaN`.
3. **Out-of-range exterior cell null dereferences & 16-bit coord wrap:** Beyond cell coord `0x7FFF` (`134,213,632` units), `TESDataHandler::GetCellFromCellCoord(..., 1)` returns `NULL`, crashing `TES::LoadGridCell` (`TES.cpp:3214`, `Oblivion64.exe+0x164ea0` in `V#15571`). After guarding `LoadGridCell`, `V#15573` exposed `TESWaterSystem::UpdateWaterDepth` (`TESWater.cpp:694-696`, `Oblivion64.exe+0x159bb0` -> `TESObjectCELL::GetDataX`), plus unguarded `pGridCellA->Get()->pCell` reads in `TES::UpdateCellLOD` (`TES.cpp:778`) and `TES::CreateFurnitureList` (`TES.cpp:3072`).

### Fix (`gnarlyman/viblivion#127`, `stack:threading-render` 12 of 12, `#ifdef VIBLIVION`)
- `hkGsk.cpp`: `hkGsk_scaleDownIfLarge` (`L_inf > 1e4`, zeroes NaN) before cross/dot products, `edge x p0` in `process_point_edge`, and exact closest-separation fallback for separated reduced simplices (`m_dimA + m_dimB < 4`).
- `ModelLoader.{h,cpp}`, `TESObject.cpp`, `TESObjectREFR.cpp`: `s_kModelMapRefCrit` + `s_kClonedNodesCrit` locking via `AcquireModel`, `AcquireModel3D`, `AddOrAcquireScaledModel`, `ReleaseModelAndCheckRemoved`, scaled prototype pinning across `spNodeA.Remove`, base refcount release on collision, and off-lock cleanup of discarded `QueuedModel` losers.
- `ExteriorCellLoader.cpp`, `TES.cpp`, `TESWater.cpp`: bounds check `[-32768, 32767]` in `QueueCellLoad`; null `pcell` guards in `LoadGridCell`, `UpdateCellLOD`, `CreateFurnitureList`, and `UpdateWaterDepth`.

### Verification
- Build `#423` (`g230-fix-verify-3`, `038fc2ac`): `build_x64.py --link` `0` errors, `pe-audit` `ok: true` (`10/10` DLLs), 8/8 files CRLF-clean.
- Before `V#15571` (`#415`, `repro_g230_boethia_and_grid_bounds.txt`): crashed `0xC0000005` at `Oblivion64.exe+0x164ea0`.
- Intermediate `V#15573` (`#422`): survived `0x164ea0`, crashed at `Oblivion64.exe+0x159bb0` (`TESWaterSystem::UpdateWaterDepth`).
- After `V#15576` (`#423`, `repro_g230_boethia_and_grid_bounds.txt`): `status=ok`, `exit_code=0`, `clean_quit=true`, `Repro.log: PASS (5 passed, 0 failed, 0 errors)`.
- After `V#15578` (`#423`, `repro_g230_boethia_scaled_stress.txt`, `--guard-heap 1`): `status=ok`, `exit_code=0`, `clean_quit=true`, `Repro.log: PASS (5 passed, 0 failed, 0 errors)`.
- After `V#15577` (`#423`, `s_look_around`, `--weather-sync`): `status=ok`, `exit_code=0`, `clean_quit=true`, `11/11` shots, `2/2` saves, `0` errors.
- C++ harness (`g230_throw_and_scaled_clone_repro.exe`): 1A `1554/2000` (`-16346313.0`) -> `0/0`; 1B `2261/10000` -> `0/0`; 1C `mismatch=0` (`max_delta=0.00000191`); 1D `raw_finite=0` -> `scaled_finite=1`; 2A `2000/2000` -> `0/0`; 2B `2000/2000` -> `0`.
- Note: `git merge-tree` of `038fc2ac` vs `fork/fix/g200-prototype-clone-bhk-race` exits `0`, and our G-230 delta vs `fork/integration/qa-live` exits `0` (parent `#125` has a pre-existing conflict in `src/TESShared/TESRace.cpp` against `integration/qa-live`).
