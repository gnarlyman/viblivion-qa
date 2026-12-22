## EVIDENCE_PACKET: PKT-w71c2a-03

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-03`
- **Source Lead(s):** `L-w7-1c2a-04`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4091-4105` (`Actor::DamageEquipment`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
When a non-player actor's drawn weapon or equipped shield breaks (`fhealth <= 0.0f`) in `Actor::DamageEquipment` (`Actor.cpp:4089-4106`), line `:4101` explicitly guards `node` against `nullptr` (`NiPoint3 pos = node ? node->GetWorldTransform().m_Translate : GetLocationOnReference();`), but line `:4103` immediately dereferences `node->GetWorldTransform().m_Rotate.ToEulerAnglesZXY(rot.z, rot.x, rot.y);` unconditionally. `MiddleHighProcess::GetShieldBone(GetBiped())` and `GetWeaponBone(GetBiped())` (`MiddleHighProcess.cpp:331-355`) return `nullptr` whenever the actor has no 3D/biped loaded (e.g., an NPC in `MiddleHighProcess` with an active `DisintegrateWeaponEffect` / `DisintegrateArmorEffect` cast before leaving High range, or a weapon/shield-wielding creature or custom-skeleton NPC whose skeleton lacks `Weapon`/`Shield`/`Torch` bone, or a bow-using creature where `pTorchBone` is null). Additionally, line `:4092` omits the `pCurrentProcess` null guard present in `:4091` before calling `pCurrentProcess->GetCurrentShield(1)`.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4086-4111`):**
```cpp
    apEquipment->SetItemHealth(fhealth, m_Extra.GetContainerChanges(), apEquipment->pExtraObjectList->GetItem(), true);
    if (parmor)
        ResetArmorRating();
    if (fhealth <= 0.0f)
    {
        if ((apEquipment->GetContainerObject() && apEquipment->GetContainerObject()->GetFormType() == WEAP_ID && pCurrentProcess && pCurrentProcess->GetWeaponDrawn())
            || (parmor && parmor->FillsBipedSlot(BO_SHIELD, false) && pCurrentProcess->GetCurrentShield(1)))
        {
            if (this != pPlayer && !apEquipment->GetContainerObject()->GetQuestObject())
            {
                NiAVObject* node;
                if (parmor)
                    node = this->pCurrentProcess->GetShieldBone(GetBiped());
                else
                    node = pCurrentProcess->GetWeaponBone(GetBiped());
                NiPoint3 pos = node ? node->GetWorldTransform().m_Translate : GetLocationOnReference();
                NiPoint3 rot;
                node->GetWorldTransform().m_Rotate.ToEulerAnglesZXY(rot.z, rot.x, rot.y);
                TESObjectREFR::SetDroppedItemData(this, DropObject(apEquipment->GetContainerObject(), apEquipment->pExtraObjectList->GetItem(), 1, &pos, &rot));
                return true;
            }
            UnEquipObject(apEquipment->GetContainerObject(), 1, apEquipment->pExtraObjectList->GetItem(), false, true, false);
        }
        return true;
    }
    return bresult;
```

**Callee (`src/Oblivion/AI/MiddleHighProcess.cpp:331-355`):**
```cpp
NiNode* MiddleHighProcess::GetWeaponBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return bWeaponBow ? pTorchBone : pWeaponBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_WEAPON);
}
...
NiNode* MiddleHighProcess::GetShieldBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pShieldBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_SHIELD);
}
```

**Caller (`src/Oblivion/Magic/DisintegrateArmorEffect.cpp:54-63` & `DisintegrateWeaponEffect.cpp:23-31`):**
```cpp
void DisintegrateArmorEffect::Start()
{
    if (GetTarget())
    {
        Actor* pactor = this->pTarget->GetTargetAsActor();
        if (pactor)
        {
            pArmor = pactor->GetRandomWornArmor();
            if (this->pArmor)
            {
                pactor->DamageEquipment(pArmor, fMagnitude, true);
```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven for `node == nullptr`. `Actor.cpp:4101` itself acknowledges `node` can be null (`node ? ... : GetLocationOnReference()`). When an actor is in `MiddleHighProcess` (unloaded 3D: `GetBiped() == nullptr`, `pWeaponBone == pShieldBone == nullptr` after `Set3D(0)`) or is a creature/custom skeleton lacking `Shield`/`Weapon` bone, `GetShieldBone`/`GetWeaponBone` returns `nullptr`, and `DisintegrateArmorEffect`/`DisintegrateWeaponEffect` (which tick on `MiddleHighProcess`+ per `FP-009`) or melee hits drive `DamageEquipment` directly to `:4103`.
- **Honest scope pruning:** Stage-1's secondary concern about `apEquipment->pExtraObjectList->GetItem()` (`:4086, :4104, :4107`) is caller-guarded (`GetWornItem` and `AddWorn` always allocate `pExtraObjectList` on worn `ItemChange` entries).

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any save; find a shield-wielding NPC (e.g., an Imperial Guard) or spawn a creature equipped with a shield/weapon whose skeleton lacks a `Shield` bone.
2. Cast a high-magnitude Disintegrate Armor (or Disintegrate Weapon) spell on a shield-bearing NPC whose 3D is unloaded in `MiddleHighProcess` (e.g., via delayed/over-time Disintegrate spell and stepping through a load door into an adjacent interior so the NPC demotes to `MiddleHighProcess` while the effect ticks, or targeting a creature with a shield/no `Shield` bone).
3. Observe `0xC0000005` null read AV at `Actor::DamageEquipment` (`Actor.cpp:4103`) on `node->GetWorldTransform()`.

---
