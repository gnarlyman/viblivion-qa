# S-175: MiddleHighProcess retains dangling raw NiNode* weapon/equipment bone pointers across Set3D unload/replacement and SetAnimation teardown

| Field | Value |
|---|---|
| **ID** | `S-175` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MiddleHighProcess` caches six raw non-refcounted `NiNode*` bone pointers (`pWeaponBone`, `pTorchBone`, `pShieldBone`, `pSheathedWeaponBone`, `pQuiverBone`, `pArrowBone` at `src/Oblivion/AI/MiddleHighProcess.h:633-638`) plus six file-static `p1stPerson*Bone` globals (`src/Oblivion/AI/MiddleHighProcess.cpp:800-805`) populated by `StoreBonePointers` (`:5833-5890`) and `SetArrowBone` (`:1084-1102`). When an actor's 3D skeleton is unloaded via `TESObjectREFR::Set3D(0)` (`src/TESShared/TESObjectREFR.cpp:3572-3637`), neither `MiddleHighProcess::SetAnimation(0)` (`:5796-5806`) nor `TESObjectREFR::RemoveWeapon()` (`:6799-6858`) clears `pWeaponBone..pArrowBone`; `PlayerCharacter::Set3D(0)` (`src/Oblivion/AI/PlayerCharacter.cpp:1029-1043`) likewise frees `sp1stPerson3D` without clearing `p1stPerson*Bone`; direct 3D replacement `TESObjectREFR::Set3D(newNode)` (`pNode != nullptr`) skips the `if (!pNode)` block altogether before freeing old `sp3D`; and `MiddleHighProcess::Revert` (`:3089-3097`) only calls `SetCurrentWeapon(0, 0)` when `CHANGE_REFR_INVENTORY` is set. Subsequently, `Main::OnIdle()` (`src/Oblivion/Misc/Main.cpp:2703-2706`) calls `MiddleHighProcess::ForceBoneScale()` (`:1347-1364`, unguarded by `pPlayer->Get3D()` at `:2706`), `Get*Bone(nullptr)` (`:331-363, :615-620`) returns the dangling pointers, and `StoreBonePointers(0, 0)` (`:5888`) passes stale `pWeaponBone` to `RemoveScabard`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/MiddleHighProcess.cpp:5833-5890`):** Armed actor equips a weapon; `StoreBonePointers` stores raw `NiNode*` pointers from `m_spData3D` / `sp1stPerson3D` into `pWeaponBone..pQuiverBone` / `p1stPerson*Bone`.
- **T1 (`src/TESShared/TESObjectREFR.cpp:3572-3637, 6799-6858`; `src/Oblivion/AI/PlayerCharacter.cpp:1029-1043`):** 3D is unloaded or replaced via `Set3D(0)` / `Set3D(newNode)` / `Update3D` / `Revert`; old `sp3D` / `sp1stPerson3D` drops to refcount 0 and is freed while bone pointers remain non-null.
- **T2 (`src/Oblivion/Misc/Main.cpp:2703-2706` -> `src/Oblivion/AI/MiddleHighProcess.cpp:1347-1364`):** Opening/ticking MenuMode with `g_bForceBoneScale` calls `ForceBoneScale()`, or `Get*Bone(nullptr)` / `StoreBonePointers(0, 0)` reads the stale slots.
- **T3 (`src/Oblivion/AI/MiddleHighProcess.cpp:1352-1363`):** `pWeaponBone->SetScale(1.0f)` writes to unmapped freed memory (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1`, enter `coc TestingHall`, spawn an armed creature without `BipedAnim` (`player.PlaceAtMe 00023E86 1`), let it equip/draw its weapon, invoke `<ref>.Update3D` (native x64 OBSE), open/close menu (`ForceBoneScale`), and `<ref>.Kill` (`DropAddOnObjects` -> `GetWeaponBone(0)` / `GetShieldBone(0)`); also test `player.Update3D` / `showracemenu` with equipped weapon+shield in MenuMode.
- **Confirming Oracle:** `0xC0000005` AV in `ForceBoneScale`, `RemoveScabard`, or `Get*Bone(nullptr)` consumer reading/writing freed `NiNode` memory.
- **Falsifying Oracle:** 10/10 runs complete without AV because every reachable 3D unload/rebuild path synchronously refreshes or destroys the process before any bone pointer read.

## Proposed Fix & Ripple Surface
- Clear `pWeaponBone..pArrowBone` when unloading/replacing 3rd-person 3D or resetting `MiddleHighProcess` (`TESObjectREFR::Set3D`, `MiddleHighProcess::Revert`, or `SetAnimation(0)`), clear `p1stPersonWeaponBone..p1stPersonArrowBone` in `PlayerCharacter::Set3D(0)` (or upgrade all 12 slots to `NiPointer<NiNode>` still cleared on 3D teardown to prevent scenegraph leaks), guard `pPlayer->Get3D()` at `Main.cpp:2706`, and clear stale bone slots in `StoreBonePointers` when `apManager == nullptr && ap3D == nullptr`.

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
