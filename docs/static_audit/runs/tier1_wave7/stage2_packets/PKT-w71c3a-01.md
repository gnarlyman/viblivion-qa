## EVIDENCE_PACKET: PKT-w71c3a-01

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-01`
- **Source Lead(s) / Ripples:** `L-w7-1c3a-01`, `RIP-017` (primary owner; `AU-1C-3b` defers here; horizontal sibling of `S-12`)
- **Rule / Axes / Severity:** `PB-001` | `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::pGrabbedObject` (`src/Oblivion/AI/PlayerCharacter.h:1512`; `src/Oblivion/AI/PlayerCharacter.cpp:2461-2462, 4096-4111, 4326-4327, 7138-7165, 9237-9411, 10512-10582`)
- **Line Shifts vs Stage-1:** `PlayerCharacter.h:1512` (Stage-1 `1500-1501`), `SaveGame:2461-2462` (`2452`), `UpdateDropSpring:4096-4111` (`4092`), `FinishInitLoadGame:4326-4327` (`4317`).
- **Open PR / Dedup Status:** `NONE` (not touched by `fork#16`, `#105`, `#115`; distinct from `S-12` `TelekinesisEffect::pRef`).

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::pGrabbedObject` (`PlayerCharacter.h:1512`) is a raw non-refcounted `TESObjectREFR*` that is **never scrubbed** by `TESObjectREFR::~TESObjectREFR`, `TESObjectREFR::Disable`, `ProcessLists::ReferDestructorNullOut`, `InterfaceManager::ClearReferencePointers`, or `PlayerCharacter::PickUpObject` (`delete apobjREFR;`).
- **Violated Invariant (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`):** A raw pointer cached on `pPlayer` must be cleared before its pointee (`0xFFxxxxxx` dropped/placed item or corpse) is destroyed.
- **Concrete Reachable UAF Sinks:**
  1. **`UpdateDropSpring` -> `CreateMouseSpring` (immediate virtual call UAF):** When an item is dropped from inventory (`DropObject` + `CreateDropSpring`) while its 3D/rigid body is not yet present (`FindHeaviestRigidBody(pRoot) == nullptr`), `CreateMouseSpring` (`:9406-9411`) still stores `this->pGrabbedObject = apObject; this->eGrabType = GRAB_INVENTORY_DROP;` with `spGrabSpring == nullptr`. If `apObject` is then deleted (`PickUpObject:2025`, `DeleteReference`, or `pcb`), the next frame's `UpdateDropSpring` (`:4099-4102`) invokes `CreateMouseSpring(pGrabbedObject, ...)` which immediately executes virtual `apObject->IsActor()` at `:9239` on freed memory (`0xC0000005`).
  2. **`SaveGame` UAF & `.ess` Corruption:** If a grabbed `0xFFxxxxxx` ref (`GRAB_NORMAL`, `GRAB_INVENTORY_DROP`, or `GRAB_TELEKINESIS`) is deleted via `PickUpObject` (`PlayerCharacter.cpp:2025`), console/script `DeleteReference`, or `pcb` before `DestroyMouseSpring()` runs (e.g., player grabs a dropped `0xFF` item and picks it up, or console runs `DeleteReference` + `save` while holding grab), `PlayerCharacter::SaveGame` (`:2461-2462`) dereferences freed `this->pGrabbedObject->GetFormID()` (`0xC0000005` under `--guard-heap 1`, or writes freed-heap garbage FormID into `.ess`).
  3. **`UpdateMouseSpring` (`GRAB_TELEKINESIS`) UAF:** At `:10570-10571`, `ppickedRef->Get3D()->GetWorldBound()` dereferences `pGrabbedObject` directly (if rigid body survived or before spring removal).
  4. **Secondary Defect (`CreateMouseSpring:9239-9242`):** Dereferences `apObject->IsActor()` 3 lines before checking `if (!apObject || !apObject->GetParentCell()) return;`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.h:1510-1515
protected:
    NiPointer<class bhkMouseSpringAction> spGrabSpring; // 574 Name src: OR PDB. Name src: OR PDB
    TESObjectREFR* pGrabbedObject;                // 578. Name src: OR PDB
    PlayerCharacter::GrabbingType eGrabType;                  // 57C. Name src: OR PDB
    float fGrabObjectWeight;                   // 580. Name src: OR PDB
    float fGrabDistance;                   // 584. Name src: OR PDB

// src/Oblivion/AI/PlayerCharacter.cpp:2458-2464 (PlayerCharacter::SaveGame)
        if (pSaveLoadGame->GetCurrentVersion() >= 0x40)
        {
            UInt32 igrabbedObjectID = 0;
            if (pGrabbedObject)
                igrabbedObjectID = this->pGrabbedObject->GetFormID();
            SaveNumericID(&igrabbedObjectID, 4);
        }

// src/Oblivion/AI/PlayerCharacter.cpp:4096-4112 (PlayerCharacter::UpdateDropSpring)
bool PlayerCharacter::UpdateDropSpring(float afTimeDelta)
{
    if (eGrabType == PlayerCharacter::GRAB_INVENTORY_DROP)
    {
        Controls* input = appMain->GetControls();
        if (!spGrabSpring)
        {
            CreateMouseSpring((TESObjectREFR*)pGrabbedObject, PlayerCharacter::GRAB_INVENTORY_DROP, GetScale() * fPlayerDropDistance.uValue.f);
        }
        if (spGrabSpring)
        {
            if (!input->GetUserAction((USERACTIONS)UACTN_USE, (TOGGLE_FLAGS)TF_RELEASED) && (input->GetUserAction(UACTN_USE, TF_PRESSED) || input->GetUserAction(UACTN_USE, TF_NORMAL)))
                PlayerCharacter::UpdateMouseSpring(afTimeDelta);
            else
                DestroyMouseSpring();
        }
    }
    return this->eGrabType == PlayerCharacter::GRAB_INVENTORY_DROP;
}

// src/Oblivion/AI/PlayerCharacter.cpp:9237-9250 & 9405-9412 (PlayerCharacter::CreateMouseSpring)
void PlayerCharacter::CreateMouseSpring(TESObjectREFR* apObject, PlayerCharacter::GrabbingType aeGrabType, float afDistance)
{
    if (!bAllowHavokGrabTheLiving.uValue.b && apObject->IsActor() && !apObject->IsDead(false))
        return;
    if (!apObject || !apObject->GetParentCell())
        return;
...
    else
    if (aeGrabType == PlayerCharacter::GRAB_INVENTORY_DROP)
    {
        this->pGrabbedObject = apObject;
        this->eGrabType = PlayerCharacter::GRAB_INVENTORY_DROP;
        this->fGrabDistance = afDistance;
    }
}

// src/Oblivion/AI/PlayerCharacter.cpp:2022-2031 (PlayerCharacter::PickUpObject — deletes 0xFF ref without DestroyMouseSpring)
        else
        {
            if (!bwearit)
                AddReferenceItem(apobjREFR, aicount, 0, 0);
            delete apobjREFR;
            if (!bwearit)
            {
                Interface::UpdateInventory(0);
                return;
            }
        }

// src/TESShared/TESObjectREFR.cpp:3240-3274 (TESObjectREFR::~TESObjectREFR — no pGrabbedObject scrub)
        if (!pDataHandler->GetClearingData())
        {
            if (GetTargeted())
                g_processManager.ReferDestructorNullOut(this);
            g_processManager.FinishMagicHitEffect(this);
        }
        if (IsRecentPCDrop())
            pPlayer->ClearDroppedReference(this);
...
    if (InterfaceManager::Instance(0, 1))
        InterfaceManager::Instance(0, 1)->ClearReferencePointers(this);
    if (Main::pDebugTextReference == this)
        Main::pDebugTextReference = 0;
    if (HUDReticle::pCurrentEnemy == this)
        HUDReticle::SetEnemyActor(0);
    if (pPlayer)
        pPlayer->RemoveConflictingObject(this);

// src/Oblivion/Interface/InterfaceManager.cpp:1955-1968 (ClearReferencePointers — no pGrabbedObject scrub)
void InterfaceManager::ClearReferencePointers(TESObjectREFR* apRef)
{
    if (pPickRef == apRef) this->pPickRef = 0;
    if (pReticleRef == (TESObjectREFR*)apRef) this->pReticleRef = 0;
    if (pCrossHairRef == (TESObjectREFR*)apRef) this->pCrossHairRef = 0;
    if (pActivateRef == (TESObjectREFR*)apRef) this->pActivateRef = 0;
    if (pTelekinesisRef == (TESObjectREFR*)apRef) this->pTelekinesisRef = 0;
    HUDInfoMenu::ClearLastObjectIfItIs(apRef);
}

// src/Oblivion/AI/PlayerCharacter.cpp:7138-7165 (DestroyMouseSpring) & src/BSHavok/bhkWorld.h:487-490
void PlayerCharacter::DestroyMouseSpring()
{
    bhkMouseSpringAction* pAction = spGrabSpring;
    if (pAction)
    {
        TESObjectCELL* pcell = GetParentCell();
        bhkWorld* pw;
        if (pcell)
        {
            if (pcell->GetInterior()) pw = (bhkWorld*)pcell->GetExtra()->GetBHKWorld();
            else pw = (bhkWorld*)TESObjectCELL::spExteriorWorld;
        }
        else pw = 0;
        spGrabSpring->Remove();
        pw->MarkForWrite();
        hkUnaryAction* pHkAction = spGrabSpring ? (hkUnaryAction*)spGrabSpring->phkObject : 0;
        hkEntity* pEntity = pHkAction ? pHkAction->getEntity() : 0;
        if (pEntity) pEntity->activate();
        pw->UnMarkForWrite();
    }
    spGrabSpring = 0;
    eGrabType = PlayerCharacter::GRAB_NONE;
    pGrabbedObject = 0;
}
// bhkWorld.h:487,490:
void MarkForWrite() { if (this) GethkWorld()->markForWrite(); }
void UnMarkForWrite() { if (this) GethkWorld()->unmarkForWrite(); }
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-001`:** `LoadGame:3150` -> `InitLoadGame:2713-2715` properly swizzles `pGrabbedObject` via `GetFormByNumericID`; this bug is runtime UAF on live deletion, not two-phase swizzle.
- **`Revert()` check:** `PlayerCharacter::Revert` (`:1848`) DOES call `DestroyMouseSpring()` (clearing `pGrabbedObject = 0`), so world-reset `Revert` is safe; the defect is strictly missing scrubs in `~TESObjectREFR` / `Disable` / `PickUpObject`.
- **`DestroyMouseSpring` `pw = 0; pw->MarkForWrite()` (`FP-011` analog):** Verified `bhkWorld::MarkForWrite` and `UnMarkForWrite` (`BSHavok/bhkWorld.h:487,490`) contain `if (this)` null-this guards retained by MSVC x64 (latent standard C++ UB for Clang/GCC, not a Windows x64 crash). Not claimed as a crash.
- **`UpdateMouseSpring:10514`:** Even if `~TESObjectREFR` detaches Havok bodies so `spGrabSpring->GetRigidBody()` later returns 0, `SaveGame:2462` and `UpdateDropSpring:4101` (where `spGrabSpring` is already null!) dereference freed `pGrabbedObject` before `DestroyMouseSpring()` ever runs.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with `--guard-heap 1` from any save.
2. Drop an item or spawn a `0xFFxxxxxx` clutter item via `player.placeatme 000181C4 1` (e.g., ceramic cup), aim at it, and press/hold Grab (`Z`) so `pGrabbedObject` holds the `0xFF` ref.
3. While still holding grab (or immediately after inventory-drop grab), open console (`~`), click the grabbed ref (or use its `0xFF` ID), run `disable` + `DeleteReference` (or `player.additem` / activate-pickup while grabbed) and immediately run `save test_grab_uaf`.
4. **Expected failure:** Immediate `0xC0000005` UAF read in `PlayerCharacter::SaveGame` (`:2462` `pGrabbedObject->GetFormID()`) or on next tick in `PlayerCharacter::CreateMouseSpring` (`:9239` `apObject->IsActor()`).

---
