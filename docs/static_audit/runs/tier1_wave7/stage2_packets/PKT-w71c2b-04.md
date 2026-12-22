## EVIDENCE_PACKET: PKT-w71c2b-04

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-04`
- **Source Leads:** `L-w7-1c2b-11`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:9796-9855` (`Actor::DropAddOnObjects`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from all `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** In `Actor::DropAddOnObjects()` (`Actor.cpp:9796-9855`), both the shield-drop branch (`9802-9804`) and the torch-drop branch (`9825-9827`) unconditionally dereference `NiNode* pnode = pCurrentProcess->GetShieldBone(GetBiped())` and `NiAVObject* pnode = pCurrentProcess->GetTorchBone(GetBiped())` without checking `if (pnode)`—in direct contrast to the weapon-drop branch right below (`9847`: `if (pnode)`). In addition, `pinventory` and `pchange` (`9806-9808`, `9820-9827`) are dereferenced without null checks.
- **Violated Invariant:** `Creature` does **not** override `GetBiped()`, inheriting `TESObjectREFR::GetBiped()` (`TESObjectREFR.cpp:6119-6122`) which returns `0` (`nullptr`). Therefore `MiddleHighProcess::GetShieldBone(0)` (`MiddleHighProcess.cpp:349-354`) returns `pShieldBone`, and `GetTorchBone(0)` (`340-345`) returns `pTorchBone`. However, `MiddleHighProcess::SetCurrentWeapon()` (`MiddleHighProcess.cpp:1049-1064`) explicitly zeroes `pShieldBone = 0; pTorchBone = 0;` whenever `!pWeapon` (and `StoreBonePointers` at `5875-5876` leaves them `0` on any creature skeleton lacking `"Shield"` or `"Torch"` bones). Consequently, killing any `Creature` that has a shield or torch equipped while unarmed (or after weapon disarm/unequip, or on a creature skeleton lacking those bones) returns `pnode == nullptr` and immediately crashes at `Actor.cpp:9803` or `Actor.cpp:9826`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:9796-9854
void Actor::DropAddOnObjects()
{
    ItemChange* pshieldItem = pCurrentProcess->GetCurrentShield(true);
    if (pshieldItem && !pshieldItem->IsFirstExtraLeveledCreature())
    {
        NiNode*pnode = pCurrentProcess->GetShieldBone(GetBiped());
        NiPoint3 point = pnode->GetWorldTranslate();
        NiPoint3 rotate;
        pnode->GetWorldRotate().ToEulerAnglesXYZ(rotate.x, rotate.y, rotate.z);
        InventoryChanges* pinventory = m_Extra.GetContainerChanges();
        ItemChange* pchange = pinventory->GetWornItem(BO_SHIELD, false);
        TESObjectREFR::SetDroppedItemData(this, DropObject(pshieldItem->GetContainerObject(), pchange->GetExtraDataList()->m_item, 1, &point, &rotate));
        delete pchange;
    }
    bool btorchNotWorn = false;
    ItemChange* ptorchItem = pCurrentProcess->GetCurrentTorch(true);
    if (!ptorchItem)
    {
        ptorchItem = pCurrentProcess->GetCurrentTorch(false);
        btorchNotWorn = true;
    }
    if (ptorchItem)
    {
        InventoryChanges* pinventory = this->m_Extra.GetContainerChanges();
        ItemChange* pchange = pinventory->GetWornItem(BO_TORCH, false);
        if (btorchNotWorn)
            UnEquipObject(pchange->GetContainerObject(), 1, 0, 0, 0, 0);
        else
        {
            NiAVObject* pnode = pCurrentProcess->GetTorchBone(GetBiped());
            NiPoint3 point = pnode->GetWorldTranslate();
            NiPoint3 rotate;
            pnode->GetWorldRotate().ToEulerAnglesXYZ(rotate.x, rotate.y, rotate.z);
            TESObjectREFR::SetDroppedItemData(this, DropObject(ptorchItem->GetContainerObject(), pchange->GetExtraDataList()->m_item, 1, &point, &rotate));
        }
        delete pchange;
    }
    ItemChange* pweaponItem = pCurrentProcess->GetCurrentWeapon(true);
    TESObjectWEAP* pboundWeapon = pCurrentProcess->GetLastBoundWeapon();
    if (pweaponItem && IsWeaponDrawn() && !pweaponItem->IsFirstExtraLeveledCreature()
        && pweaponItem->GetContainerObject() != pboundWeapon)
    {
        ...
        if (pnode)
        {
            NiPoint3 point = pnode->GetWorldTranslate();
            ...
```
```cpp
// src/TESShared/TESObjectREFR.cpp:6119-6122 (inherited by Creature)
BipedAnim* TESObjectREFR::GetBiped()
{
    return 0;
}

// src/Oblivion/AI/MiddleHighProcess.cpp:340-354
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

// src/Oblivion/AI/MiddleHighProcess.cpp:1049-1064 (SetCurrentWeapon)
    if (pAnimation && pWeapon)
    {
        ...
        StoreBonePointers(...);
    }
    else
    {
        pWeaponBone = 0;
        pTorchBone = 0;
        pShieldBone = 0;
        pSheathedWeaponBone = 0;
        pQuiverBone = 0;
        pArrowBone = 0;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004` / Scope Precision:**
  - All three callers of `DropAddOnObjects` (`Actor.cpp:4940`, `6002`, `14488`) guarantee `pCurrentProcess != nullptr` (HighProcess), so `pCurrentProcess` itself is not null.
  - Note that the `btorchNotWorn` branch (`9810-9823`) is **not** a guaranteed crash in normal `CheckShieldTorch` flow: `ItemChange::SetWorn(false, false, false)` (`InventoryChanges.cpp:1596-1623`) only unlinks `pExtra` from `pTorch->pExtraObjectList` without clearing `EXTRA_WORN` on the inventory's `ExtraDataList*`, so `pinventory->GetWornItem(BO_TORCH, false)` still finds `pchange`.
  - In contrast, `pnode == nullptr` at `9803` (`GetShieldBone`) and `9826` (`GetTorchBone`) is **100% reachable** on vanilla creatures (`Creature::GetBiped() == 0`) with a shield or torch equipped and no weapon equipped (`pShieldBone == 0` / `pTorchBone == 0`) or without shield/torch bones, whenever `Actor::Kill` (`Actor.cpp:14486-14488`, e.g., `iDeathDropWeaponChance = 100` or `!HasRagDoll()`) calls `DropAddOnObjects()`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp`).
- **Steps:**
  ```
  setgs iDeathDropWeaponChance 100
  player.placeatme 0002370E 1
  ```
  (Select the spawned vanilla Rat `0002370E` or Goblin/Skeleton creature with no weapon equipped, or unequip its weapon, then:)
  ```
  additem 0001C60B 1
  equipitem 0001C60B
  kill
  ```
  (Iron Shield `0001C60B`, or Torch `0002CF9F`.)
- **Oracle:** Immediate `0xC0000005` null dereference in `Actor::DropAddOnObjects` at `Actor.cpp:9803` (shield) or `Actor.cpp:9826` (torch). Fix: add `if (pnode)` guards (matching line `9847`) plus null checks on `pinventory`, `pchange`, and `pchange->GetExtraDataList()`.

---
