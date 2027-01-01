# Access violation in BSFaceGenModel::ApplyCoordinateToExistingMesh while a vampire's face is aged

**Class:** Game Issue (crash, FaceGen / vampirism). Owner: agy.

**Seen once:** `batch1_knight_227`, build 415 (`qa-live-rc13`, `e260a941`), 2027-01-01 12:34:15 MST, game process 8816 after many hours in one process (20 saves loaded in game, 6,472 cell loads, 2.9 GB private). Urzara opened "Wood Door to Bloodcrust Cavern"; the crash came while that cell loaded with its vampires.

**Crash:** 0xC0000005, read of address 0x2E at `Oblivion64.exe+0x24aa02`, `BSFaceGenModel::ApplyCoordinateToExistingMesh+0xad2`.

```
BSFaceGenModel::ApplyCoordinateToExistingMesh+0xad2   BSFaceGenModel.cpp:1138
TESNPC::SetAge+0x363                                  TESNPC.cpp:1591
TESNPC::SetVampirismEffect+0x1ae                      TESNPC.cpp:2105
(Actor.cpp:1824, Character::ApplyVampirismEffect)
VampirismEffect::Start+0x6b                           VampirismEffect.cpp:33
ActiveEffect / MagicTarget / Actor.cpp:4976 / TESObjectCELL.cpp:4083 / ProcessLists.cpp:3745
```

**Registers:** `rax = 0xE`, `rcx = rdi = 0x1C18B7B0B70`. The bytes at the crash are `mov rax,[rdi]; mov edx,1; mov rcx,rdi; call [rax+20h]` in a loop over `[rbx+48h]`: a call through the function table of an object whose first word is 0xE. That reads like an object that was freed already or overwritten. Which object it is has not been worked out.

**Dump:** `F:\ViblivionQA\dumps\kept\batch1_knight_227\Oblivion64.exe.8816.dmp`, symbols `E:\ViblivionQA\builds\qa-live-rc13\Oblivion64.pdb`.

**In-game steps:** not reproduced yet. To try: load near Bloodcrust Cavern, go in and out of it repeatedly (any place with vampires), in a long session.

The career went on by itself from its last save.

## Root Cause Correction & Fix (Fork PR `gnarlyman/viblivion#126`)

**Status:** Fixed in fork PR [`gnarlyman/viblivion#126`](https://github.com/gnarlyman/viblivion/pull/126) (`fix/g228-facegen-vblock-leak`, commit `7b79b295d1115a7e7394fd71125fb0491524848c`, Build `#420` `g228-verify`).

### PDB-Verified Dump Correction
Direct MDMP + `Oblivion64.pdb` inspection of `F:\ViblivionQA\dumps\kept\batch1_knight_227\Oblivion64.exe.8816.dmp` corrects the preliminary `0x2E` vtable note above:
- **Actual fault:** `0xC0000005` **NULL-pointer write** (`ExceptionInformation[0]=1`, target `0x0000000000000000`, `rcx=0, rdx=0`, `f2 0f 11 04 11` = `movsd [rcx+rdx], xmm0`) at `Oblivion64.exe+0x24aa02` (`src/TESShared/FaceGen/BSFaceGenModel.cpp:1138`), NOT a freed vtable read of `0x2E`.
- **Faulting objects:** `BSFadeNode` `(0005C064) -> Bloodcrust Vampire (0004872A)` (`TESNPC* 0x25d9519ac10`), `spHeadBiped->GetAt(0)` = `NiTriStrips 'FaceGenEars'` (`0x25e4f28ee90`), `NiTriStripsData* 0x25e3fe07f20` (`742` vertices, `m_pkVertex=0x25e5c4dbc80`), `BSFaceGenModel* 0x25def117e60` (`Meshes\Characters\Imperial\EarsHuman.egm`).
- **Locked-VB leak evidence:** `'FaceGenEars'` had `m_bVBLocked == 1, m_bVBLockWrite == 1`, while the other 7 `spHeadBiped` children and `spHeadSkinned` `'FaceGenFace'` had `m_bVBLocked == 0, m_bVBLockWrite == 1`.

### Original Oblivion Bug (Retail 1.2.0416 `0x00558840`, `0x0055C6E0`)
1. `BSFaceGenModel::ApplyCoordinateToExistingMesh` locked packed vertex data before `LoadEGMData()` / `Protector(&uiMeshProtect)` and had 6 early `return false;` paths that never called `UnlockPackedVertexData()`. When background `QueuedHead::Run()` (`ModelLoader.cpp:4276`, `DeleteCrit`) collided with main-thread `TESNPC::SetAge` (`TESNPC.cpp:1569`, `AccessCrit`) on the shared cached `EarsHuman.egm` `uiMeshProtect`, `!prot` leaked `m_bVBLocked=true` permanently.
2. On the next `VampirismEffect::Start -> SetVampirismEffect -> SetAge`, `LockPackedVertexData(true)` returned `false` leaving `iter.m_pvCurrentPosition = nullptr`; because `pextraBase && pextraBase->GetVertices()` was true, the null check in the `else` branch was skipped and line `1138` wrote to `0x0`.
3. Sibling leak in `BSFaceGenBaseMorphExtraData::BSFaceGenBaseMorphExtraData` (`BSFaceGenMorphData.cpp:289–307`): did not unlock when `LockPackedVertexData(true)` succeeded and `iter.m_pvCurrentPosition` was null.

### Fix & Verification
- **Fix:** Repurposed `uiMeshProtect` / `uiTextureProtect` as a non-blocking RW lock (`-1` exclusive writer in `Protector`, `>0` shared readers via file-local `ReadProtector`, preserving `sizeof(BSFaceGenModel)`). Moved `LoadEGMData`/`EGTData::Create` fallback under `BSFaceGenModelMap::AccessCrit` ahead of `LockPackedVertexData(true)`, added RAII `PackedVBUnlockGuard` and unconditional `if (!iter.m_pvCurrentPosition) return false;`, re-checked `pMeshData->pEGMData`, and fixed the `BSFaceGenBaseMorphExtraData` ctor leak.
- **Deterministic C++ race harness (`repro_g228_race_harness.cpp` in PR `#126`):**
  - Before (`origin/main` / `vib-stack-int` `BSFaceGenModel.obj`): `3/3` runs crash with `0xC0000005` (`3221225477`).
  - After (`7b79b295` / `vib-fix-1` `BSFaceGenModel.obj`): `3/3` runs exit `0` (`PASS: 10000/10000 concurrent morphs succeeded, m_bVBLocked=false`).
- **Live `Oblivion64.exe` Build `#420` (`g228-verify`, `pe_audit.ok=true`):**
  - `@repro` `V#15569` (`s_repro_idle_long`): `exit_code=0`, `clean_quit=true`, `Repro.log: PASS (2 passed, 0 failed, 0 errors)`, `0` console/script errors.
  - Regression `V#15568` (`s_look_around`): `exit_code=0`, `11/11` captures, `premise_ok=true`, `0` console/script errors.
  - Note: 3 Build `#415` 48-wave `@repro` runs (`V#15565`–`V#15567`) exited `0` because `TESNPC::SetAge` holds `AccessCrit` across its loop while `QueuedHead::Run()` acquires `AccessCrit` in `LoadEGMData`, narrowing the live collision window to ~15 µs.
