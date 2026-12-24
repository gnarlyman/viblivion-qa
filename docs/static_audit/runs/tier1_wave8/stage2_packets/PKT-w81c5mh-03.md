## EVIDENCE_PACKET: PKT-w81c5mh-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-03`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L07"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.h:633-638`, `src/Oblivion/AI/MiddleHighProcess.cpp:331-363, 1347-1364, 5796-5890` (`MiddleHighProcess::ForceBoneScale`, `SetAnimation`, `StoreBonePointers`, `Get*Bone`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-131` / `G-189`, which is a null-pointer deref in `Actor::DropAddOnObjects` on unarmed creatures; this is a raw `NiNode*` UAF after 3D skeleton replacement/destruction.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess` caches six raw non-refcounted `NiNode*` skeleton bone pointers (`pWeaponBone`, `pTorchBone`, `pShieldBone`, `pSheathedWeaponBone`, `pQuiverBone`, `pArrowBone`) plus six file-static `p1stPerson*Bone` globals (`MiddleHighProcess.cpp:800-805`) pointing inside an actor's `m_spData3D` / `sp1stPerson3D` scenegraph. None of `MiddleHighProcess::SetAnimation`, `MiddleHighProcess::Revert` (when `!(aiFlags & CHANGE_REFR_INVENTORY)`), `TESObjectREFR::Set3D(newNode)` (3D rebuild/replacement), or `PlayerCharacter::Set3D(0)` clears these raw pointers when the underlying `NiNode` skeleton is freed. Opening any menu triggers `Main::OnIdle()` -> `MiddleHighProcess::ForceBoneScale()`, dereferencing all six raw `NiNode*` pointers (`->SetScale(1.0f)`), and `Get*Bone(nullptr)` returns them directly.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:633-638`
```cpp
    NiNode* pWeaponBone;                  // FC. Name src: OR PDB
    NiNode* pTorchBone;                 // 100. Name src: OR PDB
    NiNode* pShieldBone;                 // 104. Name src: OR PDB
    NiNode* pSheathedWeaponBone;                 // 108. Name src: OR PDB
    NiNode* pQuiverBone;                 // 10C. Name src: OR PDB
    NiNode* pArrowBone;                     // 110. Name src: OR PDB
```

`src/Oblivion/AI/MiddleHighProcess.cpp:331-363, 615-620`
```cpp
NiNode* MiddleHighProcess::GetWeaponBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return bWeaponBow ? pTorchBone : pWeaponBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_WEAPON);
}

NiNode* MiddleHighProcess::GetTorchBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pTorchBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_TORCH);
}

NiNode* MiddleHighProcess::GetShieldBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pShieldBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_SHIELD);
}

NiNode* MiddleHighProcess::GetQuiverBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pQuiverBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_QUIVER);
}
```
```cpp
NiNode* MiddleHighProcess::GetArrowBone(BipedAnim* apBiped)
{
    if (apBiped == pPlayer->GetBiped(true))
        return p1stPersonArrowBone;
    return pArrowBone;
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1347-1364` & `src/Oblivion/Misc/Main.cpp:2690-2708`
```cpp
void MiddleHighProcess::ForceBoneScale()
{
    if (bBipedAnimUpdateSkins)
        return;
    float fScale = 1.0f;
    if (pWeaponBone)
        pWeaponBone->SetScale(fScale);
    if (pTorchBone)
        pTorchBone->SetScale(fScale);
    if (pShieldBone)
        pShieldBone->SetScale(fScale);
    if (pSheathedWeaponBone)
        pSheathedWeaponBone->SetScale(fScale);
    if (pQuiverBone)
        pQuiverBone->SetScale(fScale);
    if (pArrowBone)
        ((NiAVObject*)pArrowBone)->SetScale(fScale);
}
```
```cpp
    if (Interface::GetMenuMode())
    {
        if (g_bForceBoneScale)
        {
            ReferenceProcessList* phighList = g_processManager.GetReferenceProcessList(PROCESS_TYPE_HIGH);
            for (BSSimpleList<MobileObject*>* pmobList = phighList->GetHead(); pmobList;
                 pmobList = pmobList->m_pkNext)
            {
                if (pmobList->IsEmpty())
                    break;
                Actor* pActor = (Actor*)pmobList->m_item;
                if (!pActor->GetCurrentProccesType() && pActor->Get3D())
                    ((MiddleHighProcess*)pActor->GetCurrentAIProcess())->ForceBoneScale();
            }
            ((MiddleHighProcess*)pPlayer->GetCurrentAIProcess())->ForceBoneScale();
        }
        g_bForceBoneScale = false;
    }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:5796-5806` & `src/TESShared/TESObjectREFR.cpp:3572-3637`
```cpp
void MiddleHighProcess::SetAnimation(Animation* apAnim)
{
    Animation* pOld = pAnimation;
    if (pOld)
    {
        if (pOld == apAnim)
            return;
        delete pOld;
    }
    this->pAnimation = apAnim;
}
```
```cpp
    NiPointer<NiNode> sp3D = (NiNode*)(NiAVObject*)m_spData3D;
    if (sp3D)
    {
        ...
        if (!pNode)
        {
            ...
            SetAnimation(0);
            if (pactor)
            {
                RemoveWeapon();
                RemoveShield(0);
                RemoveTorch();
                RemoveAmmo();
            }
            SetBiped(0);
            ...
        }
        ...
        sp3D = 0;
        DetachHavok();
        SetDeviceThreadMode(3);
        m_spData3D = 0;
```

`src/Oblivion/AI/PlayerCharacter.cpp:1029-1043`
```cpp
    Character::Set3D(apObject);
    if (!apObject)
    {
        delete p1stPersonBipedAnim;
        p1stPersonBipedAnim = 0;
        delete p1stPersonAnimation;
        p1stPersonAnimation = 0;
        sp1stPerson3D = 0;
        p1stPersonCamera = 0;
        p3rdPersonCamera = 0;
        p1stPersonBip = 0;
        pModelLoader->ReleaseFile(sFirstPersonSkeleton.uValue.str);
        Interface::ToggleReticle(0);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `MiddleHighProcess::StoreBonePointers` (`MiddleHighProcess.cpp:5833-5890`) & `SetArrowBone:1084-1102` | `NO` | Stores raw `NiNode*` pointers into `pWeaponBone..pArrowBone` and static `p1stPerson*Bone`. |
| Teardown Sink 1 | `MiddleHighProcess::SetAnimation` (`MiddleHighProcess.cpp:5796-5806`) | `NO` | Deletes old `Animation` without clearing `pWeaponBone..pArrowBone` or `p1stPerson*Bone`. |
| Teardown Sink 2 | `TESObjectREFR::Set3D(pNode)` (`TESObjectREFR.cpp:3572-3637`) | `NO` | When `pNode != nullptr` (3D replacement/rebuild), skips `if (!pNode)` block and releases old `sp3D`/`m_spData3D` without clearing bone pointers. |
| Teardown Sink 3 | `MiddleHighProcess::Revert` (`MiddleHighProcess.cpp:3084-3156`) | `PARTIAL` | Calls `SetCurrentWeapon(0, 0)` ONLY inside `if (aiFlags & CHANGE_REFR_INVENTORY)` (`:3089-3097`); skips clearing otherwise. |
| Teardown Sink 4 | `PlayerCharacter::Set3D(0)` (`PlayerCharacter.cpp:1030-1042`) | `NO` | Frees `sp1stPerson3D` and `p1stPersonAnimation` without clearing static `p1stPerson*Bone`. |
| Deref Sinks | `Main::OnIdle` (`Main.cpp:2704,2706`) -> `ForceBoneScale` (`MiddleHighProcess.cpp:1347-1364`); `ForceWeaponDrawnSheathed` (`:2880`); `Get*Bone(nullptr)` (`:331-363`) | `NO` | Unconditionally calls `p*Bone->SetScale(1.0f)` on non-null raw pointers or returns them to callers. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor (or `pPlayer`, or armed Creature such as a Skeleton/Dremora) equips a weapon, causing `MiddleHighProcess::SetCurrentWeapon` -> `StoreBonePointers` (`MiddleHighProcess.cpp:5833-5890`) to populate raw `NiNode*` pointers `pWeaponBone..pQuiverBone` (and `pArrowBone` for bows) pointing to nodes inside `m_spData3D`.
- **T1:** The actor's 3D is rebuilt/replaced via `Set3D(newNode)` (e.g., `Update3D`, `showracemenu` skeleton swap, or `Set3D(0)` -> reload when `RemoveWeapon` does not clear `SetCurrentWeapon`), or `Revert` runs without `CHANGE_REFR_INVENTORY`. The old `NiNode` tree (`sp3D`) drops to refcount `0` and is freed (`TESObjectREFR.cpp:3634-3637`), while `pWeaponBone..pArrowBone` remain non-null pointing to freed `NiNode`s.
- **T2:** Player opens any menu (`Tab` / `Esc` / console / dialogue) triggering `Main::OnIdle()` (`Main.cpp:2704, 2706`) -> `MiddleHighProcess::ForceBoneScale()` (`MiddleHighProcess.cpp:1352-1363`), or `ForceWeaponDrawnSheathed` (`:2880`), or `Actor::DropAddOnObjects` / `MagicShaderHitEffect` calls `GetWeaponBone(0)`/`GetShieldBone(0)`.
- **T3:** `pWeaponBone->SetScale(1.0f)` writes to freed `NiNode` memory -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All 6 `MiddleHighProcess` raw `NiNode*` fields (`pWeaponBone..pArrowBone`) and all 6 file-static `p1stPerson*Bone` globals (`MiddleHighProcess.cpp:800-805`).
- **Sink Call-Site Siblings:** `Actor::DamageEquipment` (`Actor.cpp:4098,4100`), `Actor::Disarm` (`Actor.cpp:4240,4242`), `Actor::DropAddOnObjects` (`Actor.cpp:9801,9825,9844,9846`), `MagicShaderHitEffect.cpp:697,762`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- On the `TESObjectREFR::Set3D(0)` path (`:3607`), `RemoveWeapon()` is called — if `RemoveWeapon()` on `Actor` invokes `SetCurrentWeapon(0, 0)` (which was not confirmed to be the `Actor.cpp:10294` site), then `Set3D(0)` itself would clear the pointers. However, `Set3D(newNode)` (`pNode != nullptr`, skipping `:3588-3625`), `SetAnimation(...)`, `PlayerCharacter::Set3D(0)` (`sp1stPerson3D`), and `Revert` without `CHANGE_REFR_INVENTORY` all bypass `RemoveWeapon()` and `SetCurrentWeapon(0, 0)` completely. Stage-3 should weigh reachability of `Set3D(newNode)` / `Update3D` / `Revert` without immediate re-invocation of `SetCurrentWeapon`.

---
