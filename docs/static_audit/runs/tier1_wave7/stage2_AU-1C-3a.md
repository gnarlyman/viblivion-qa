### DECISIONS_JSON
```json
{
  "slice_id": "AU-1C-3a",
  "audit_unit_id": "AU-1C-3-1",
  "killed_leads": [
    {
      "lead_id": "L-w7-1c3a-07",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "TESShared/BSSimpleList.inl:39-43: template <class T> inline void BSSimpleList<T>::AddHead(T item) { if (!item) return; ... }. No specialization exists for BSSimpleList<TESTopic*>. Thus PlayerCharacter::LoadGame (PlayerCharacter.cpp:3274) silently skips nullptr when GetFormByNumericID returns 0 for removed plugins, and SaveGame:2586 never sees a null m_item."
    },
    {
      "lead_id": "L-w7-1c3a-10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "Sole caller Actor.cpp:15063 is guarded at Actor.cpp:15030-15032 by ItemChange* parrowItem = pCurrentProcess->GetCurrentAmmo(true); if (parrowItem && pweapon && !parrowItem->pContainerObj->GetQuestObject()). Intervening ArrowProjectile::ArrowProjectile (ArrowProjectile.cpp:1566-1650) and AddReference do not modify pCurrentProcess->pAmmo. MiddleHighProcess::GetCurrentAmmo(true) (MiddleHighProcess.cpp:416-426) requires pAmmo->GetWorn(0), and ItemChange::GetWorn(bool) (InventoryChanges.cpp:1549-1565) returns false unless pExtraObjectList != nullptr && pExtraObjectList->GetItem() != nullptr."
    },
    {
      "lead_id": "L-w7-1c3a-11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "PlayerCharacter::Update:4926 calls RefreshActivateREFR() on the same frame against live 3D; TESObjectREFR::Disable (TESObjectREFR.cpp:6088-6092) calls Set3D(0) when nulling pCurrentProcess and Enable (TESObjectREFR.cpp:7862-7877) allocates LowProcess/HighProcess before queuing 3D. Mounted horses cannot lack 3D/process in Update because Creature::Set3D(0) (Creature.cpp:128-134) and Creature::~Creature (Creature.cpp:111-125) dismount the rider (note separate ripple in TESObjectREFR::Disable -> Creature::Set3D -> GetOffHorseQuick). Update ticks only while the player is in a loaded cell with an active CharController."
    },
    {
      "lead_id": "L-w7-1c3a-13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "PlayerCharacter::PickUpObject:1995 checks if (pCurrentProcess->GetCurrentAmmo(1)), which via MiddleHighProcess::GetCurrentAmmo(true) -> ItemChange::GetWorn(0) (InventoryChanges.cpp:1549-1565) guarantees non-null pExtraObjectList->m_item and non-null InventoryChanges (EXTRA_CONTAINER_CHANGES holds worn ammo). Static pContainerOwner (PlayerCharacter.cpp:1943) is overwritten at :1977 immediately before its sole read at :1980-1981. All callers of PickUpObject (TESObject.cpp:148 -> TESObjectREFR.cpp:7833-7838, BookMenu.cpp:73 -> Close:137-149, TESDataHandler.cpp:4347) never dereference apobjREFR after return (dangling pGrabbedObject across delete apobjREFR at :2025 is covered by PKT-w71c3a-01)."
    },
    {
      "lead_id": "L-w7-1c3a-14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "TESShared/MessageHandler.cpp:284-293: MessageHandler::Error() immediately calls ExitProcess(0). Thus null p1stPersonCamera or null p1stPersonArt in PlayerCharacter::Load3D (PlayerCharacter.cpp:2228-2231) terminates before reaching :2235 or :2241. GetHavokWorld(pcon) (PlayerCharacter.cpp:2203-2209) has a latent null deref when hkObject is null, but its sole caller Load3D:2285 runs immediately after InitHavok() (:2281)."
    }
  ],
  "survived_packets": [
    "PKT-w71c3a-01",
    "PKT-w71c3a-02",
    "PKT-w71c3a-03",
    "PKT-w71c3a-04",
    "PKT-w71c3a-05",
    "PKT-w71c3a-06",
    "PKT-w71c3a-07",
    "PKT-w71c3a-08",
    "PKT-w71c3a-09",
    "PKT-w71c3a-10"
  ],
  "ripple_checks": [
    {
      "ripple_id": "RIP-017",
      "status": "COVERED_BY_PKT",
      "ref": "PKT-w71c3a-01"
    },
    {
      "ripple_id": "RIP-149",
      "status": "COVERED_BY_PKT",
      "ref": "PKT-w71c3a-05"
    }
  ],
  "new_ripples": [
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/TESShared/TESObjectREFR.cpp:6088-6092 (TESObjectREFR::Disable)",
      "reason": "Deletes pCurrentProcess (sets nullptr) on a mounted horse before calling virtual Set3D(0) -> Creature::Set3D (Creature.cpp:131) -> GetRider()->GetOffHorseQuick() -> Actor.cpp:8949 phorse->GetCharController() null-derefs pCurrentProcess.",
      "parent_pkt": "PKT-w71c3a-02"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/TESShared/TESActorBase.cpp:314 & src/TESShared/TESClass.cpp:305",
      "reason": "Sibling LoadGame full-name deserializers passing save-loaded buffers directly to SetFullName without forced NUL termination; check UInt8 length wrap and uninitialized stack buffer read.",
      "parent_pkt": "PKT-w71c3a-06"
    },
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/Oblivion/Interface/Menus/QuickKeysMenu.cpp:807 & SpellPurchaseMenu.cpp:513 & HighProcess.cpp:9148",
      "reason": "Unchecked GetCostliestEffect((MagicSystem::Range)3, false)->... dereferences on effectless/disabled spells (plus unbounded sprintf into picon in QuickKeysMenu.cpp:807).",
      "parent_pkt": "PKT-w71c3a-08"
    },
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/Oblivion/AI/PlayerCharacter.cpp:6130-6131 (PlayerCharacter::SaveInitialState)",
      "reason": "Calls CreateBuffer(isize + 4) from 16-bit PlayerCharacter::GetSaveSize (tracks RIP-127 for AU-1C-3b).",
      "parent_pkt": "PKT-w71c3a-04"
    }
  ]
}
```

---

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

## EVIDENCE_PACKET: PKT-w71c3a-02

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-02`
- **Source Lead(s):** `L-w7-1c3a-02`
- **Rule / Axes / Severity:** `PB-001` | `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:**
  - Global `Actor* pHorseAlpha` (`PlayerCharacter.h:1949`; `PlayerCharacter.cpp:2164, 8830, 8848, 8853-8864, 10908`; `Actor.cpp:13219`)
  - `PlayerCharacter::pLastRiddenHorse` (`PlayerCharacter.h:1489`; `PlayerCharacter.cpp:1070, 2432-2433, 7907, 7922`; `Actor.cpp:14311, 15543, 15601`; `TESObjectREFR.cpp:6067`; `OBSE/Commands_Player.cpp:332-333`)
  - `PlayerCharacter::pLastDoorActivated` (`PlayerCharacter.h:1509`; `TESObjectDOOR.cpp:918`; `PlayerCharacter.cpp:2475-2476`; `Actor.cpp:4629, 4758, 6332`; `OBSE/Commands_Player.cpp:372-373`)
  - `PlayerCharacter::pForceActivateRef` (`PlayerCharacter.h:1553`; `TESObjectDOOR.cpp:281, 1522`; `PlayerCharacter.cpp:4933-4936`)
- **Open PR / Dedup Status:** `OVERLAPS_OPEN_PR(#115, fork#16)_STILL_PRESENT` (PR `#115` and `fork#16` edit lines `8856-8859` inside `if (!phorse && pHorseAlpha)` in `UpdateChaseCamera` without adding any teardown/revert scrub for `pHorseAlpha`).

### (2) Defect Claim & Violated Invariant
Four live raw actor/reference pointers on `PlayerCharacter` / global state lack destructor and `Revert()` scrubs and survive pointee destruction (`~Actor` / `~TESObjectREFR` / `pcb` cell eviction / world reset):
1. **Global `Actor* pHorseAlpha`:** Written in `UpdateChaseCamera` (`:8830, 8848`) whenever the player rides a horse in 3rd person and camera proximity lowers `fPlayerCameraAlpha < 1.0f`. Never cleared in `~Actor`, `~TESObjectREFR`, `Disable`, `Kill`, `ReferDestructorNullOut`, or `PlayerCharacter::Revert`. If the horse is deleted (`DeleteReference` / `pcb` on a `0xFF` horse) or the game reverts/loads a save while `fHorseAlpha < 1.0f`, the next frame's `UpdateChaseCamera` (`:8853-8862`) calls virtual `pHorseAlpha->UpdateAlpha()` on freed memory (`0xC0000005` UAF).
2. **`Creature* pLastRiddenHorse`:** Cleared only in `Actor::Kill` (`Actor.cpp:14311-14312`) and `TESObjectREFR::Disable` (`TESObjectREFR.cpp:6067-6068`), **never** in `Actor::~Actor`, `TESObjectREFR::~TESObjectREFR`, `ProcessLists::ReferDestructorNullOut`, or `PlayerCharacter::Revert`. Mounting and dismounting a dynamic `0xFFxxxxxx` horse (`PlaceAtMe` / summoned horse), moving away, and running `pcb` (`TESObjectCELL::UnLoadAllTempData` destroys the `0xFF` horse without calling `Kill()` or `Disable()`) leaves `pLastRiddenHorse` dangling; next `SaveGame` (`:2433`), fast-travel (`:7907`), door teleport (`Actor.cpp:15543`), or OBSE `GetLastRiddenHorse` (`Commands_Player.cpp:333`) triggers immediate UAF.
3. **`TESObjectREFR* pLastDoorActivated` & `TESObjectREFR* pForceActivateRef`:** Neither is scrubbed in `~TESObjectREFR`, `Disable`, `ReferDestructorNullOut`, or `Revert()`. Activating a dynamic `0xFF` teleport door followed by deletion/`pcb` leaves `pLastDoorActivated` dangling for `SaveGame:2476`, `Actor.cpp:4629/4758/6332`, and OBSE `GetLastDoorActivated`; a destroyed/reverted door pending in `pForceActivateRef` (`TESObjectDOOR::AutoDoorCallback:281`) triggers virtual `pForceActivateRef->Activate(...)` on freed memory at `PlayerCharacter::Update:4935`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2164 & 8827-8865 (UpdateChaseCamera)
Actor* pHorseAlpha;
...
            if (phorse)
            {
                fHorseAlpha = fPlayerCameraAlpha;
                pHorseAlpha = phorse;
                phorse->UpdateAlpha();
            }
...
    // A horse the player dismounted fades back in on its own.
    if (!phorse && pHorseAlpha)
    {
        fHorseAlpha = fHorseAlpha + appTimer.GetSeconds() * 4.0;
        if (fHorseAlpha > 1.0f)
            fHorseAlpha = 1.0f;
        pHorseAlpha->UpdateAlpha();
        if (fHorseAlpha == 1.0f)
            pHorseAlpha = 0;
    }

// src/Oblivion/AI/PlayerCharacter.cpp:1794-1858 (PlayerCharacter::Revert — omits pHorseAlpha, pLastRiddenHorse, pLastDoorActivated, pForceActivateRef)
void PlayerCharacter::Revert(UInt32 aiFlags)
{
    Character::Revert(aiFlags);
    if (!pSaveLoadGame->GetRevertBefore())
        return;
    m_Extra.RemoveCrimeGoldExtra();
    fautoVanityDelay = 0.0f;
    PlayerCharacter::pPrisonContainer = 0;
    fCrimeGoldSE = 0.0f;
    float* data = pchargenskilluses;
    pPrisonMarker = 0;
    iNumberActorsInCombat = -1;
    bAutoVanityMode = 0;
    bVanityMode = 0;
    bInSEWorld = false;
    ...
    DestroyMouseSpring();
    ... // pHorseAlpha, pLastRiddenHorse, pLastDoorActivated, pForceActivateRef never cleared
}

// src/Oblivion/AI/Actor.cpp:11041-11072 (Actor::~Actor — omits pHorseAlpha, pLastRiddenHorse)
Actor::~Actor()
{
    if (!GetTemporary())
    {
        pPlayer->RemoveActorFromPlayercombatList(this);
        ...
        if (!unloading)
        {
            ...
            g_processManager.ReferDestructorNullOut(this);
            ... // neither ~Actor nor ReferDestructorNullOut clears pHorseAlpha or pLastRiddenHorse
        }
    }
}

// src/Oblivion/AI/PlayerCharacter.cpp:2431-2434, 2473-2477, 4933-4937
        UInt32 ilastRiddenHorseID = 0;
        if (pLastRiddenHorse)
            ilastRiddenHorseID = this->pLastRiddenHorse->GetFormID();
        SaveNumericID(&ilastRiddenHorseID, 4);
...
        if (pSaveLoadGame->GetCurrentVersion() >= 0x57)
        {
            UInt32 ilastDoorActivated = 0;
            if (pLastDoorActivated)
                ilastDoorActivated = pLastDoorActivated->GetFormID();
            SaveNumericID(&ilastDoorActivated, 4);
        }
...
    if (pForceActivateRef)
    {
        pForceActivateRef->Activate(this, 0, 0, 1);
        pForceActivateRef = 0;
        return;
    }

// src/TESShared/TESObjectDOOR.cpp:274-283 & 916-921
void TESObjectDOOR::AutoDoorCallback(NiAVObject* apDoor3D)
{
    TESObjectREFR* pdoorref = TESObjectREFR::FindReferenceFor3D(apDoor3D);
    if (pdoorref && pdoorref->GetObjectReference()->GetFormType() == DOOR_ID && !pdoorref->GetDestroyed())
    {
        HighProcess* pprocess = dynamic_cast<HighProcess*>(pPlayer->GetCurrentAIProcess());
        if (pprocess && pprocess->GetFadeState() != BaseProcess::FADE_TELEPORT_OUT)
            pPlayer->SetForceActivateRef(pdoorref);
    }
}
...
        if (pActionActor == pPlayer)
        {
            pPlayer->pLastDoorActivated = apItemActivated;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Fields from Stage-1 `L-w7-1c3a-02` verified SAFE / excluded from claim:**
  - `pGrabbedObject`: cleared in `Revert` via `DestroyMouseSpring()` (`:1848`); deletion UAF tracked in `PKT-w71c3a-01`.
  - `pClosesConversation`: scrubbed in `DialoguePackage::~DialoguePackage` (`DialoguePackage.cpp:101-102`).
  - `pPlayerCombatList`: scrubbed in `Actor::~Actor` (`Actor.cpp:11045`) and `PlayerCharacter::Revert` (`:1831-1835`).
  - `PlayerCharacter::pBarterContainer` (`PlayerCharacter.h:1481`): dead member initialized to `0` at `:4419` and never referenced again (`TESDataHandler::pBarterContainer` is already tracked by `S-90`).
  - `static pContainerOwner` (`:1943`): overwritten at `:1977` immediately before its sole read at `:1980-1981`.
  - `pPrisonMarker` / `pPrisonContainer`: cleared in `Revert` (`:1804, 1809`), `SetEscaped(false)` (`:3458-3459`), `LeaveJail` (`:7834-7835`), and hold persistent ESM jail refs.
- **`FP-010`:** `Actor::~Actor` `if (!GetTemporary())` guards only `FORM_Temporary` (`0x4000`), not `0xFFxxxxxx` `PlaceAtMe` horses purged by `pcb`; regardless, `~Actor` never clears `pHorseAlpha` or `pLastRiddenHorse`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with `--guard-heap 1` from any exterior save.
2. **Repro A (`pLastRiddenHorse` `pcb` UAF):** Run `player.placeatme 00032BF5 1` (Paint Horse), mount it, immediately dismount, run `coc TestingHall`, then `pcb`, then `save test_horse_uaf`. Expect immediate `0xC0000005` UAF in `PlayerCharacter::SaveGame` (`:2433` `pLastRiddenHorse->GetFormID()`).
3. **Repro B (`pHorseAlpha` UAF):** Mount the `0xFF` horse in 3rd person, back camera against a wall so horse fades (`fHorseAlpha < 1.0f`), dismount, and in the same pause/console tick load another save (`load <save>`) or `coc TestingHall` + `pcb`. Expect `0xC0000005` UAF at `PlayerCharacter::UpdateChaseCamera:8862` (`pHorseAlpha->UpdateAlpha()`).

---

## EVIDENCE_PACKET: PKT-w71c3a-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-03`
- **Source Lead(s):** `L-w7-1c3a-03`
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::LoadGame` (`src/Oblivion/AI/PlayerCharacter.cpp:3081-3090`, ctor `:4431-4437`, `Revert:1819-1829`; `src/TESShared/TESSaveLoadGame.cpp:452-460`)
- **Line Shifts vs Stage-1:** `3081-3090` (Stage-1 `3072-3081`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::pchargenskilluses` is always pre-allocated to exactly `21` floats (`0x15 * 4 = 84` bytes) in `PlayerCharacter::PlayerCharacter()` (`:4431`) and reallocated to `0x15` floats in `PlayerCharacter::Revert()` (`:1822`). When `PlayerCharacter::LoadGame` (`:3081-3090`) deserializes save version `>= 0x63`, it reads an unchecked 1-byte `UInt8 ccount` from the `.ess` stream and—because `pchargenskilluses` is already non-null—calls `LoadGameData(pchargenskilluses, ccount * 4)` (`TESSaveLoadGame::LoadGameData` performs raw `memcpy(apData, m_pBuffer, aiSize)` with no upper bound). Any save with `ccount > 21` (up to `255`) writes up to `1,020` bytes into an `84`-byte `FormHeap` buffer, overflowing the heap by up to **936 bytes**.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:4431-4437 (PlayerCharacter::PlayerCharacter)
    pchargenskilluses = new float[0x15];
    SInt32 i = 0;
    do
    {
        pchargenskilluses[i] = 0.0f;
        i++;
    } while (i < 0x15);

// src/Oblivion/AI/PlayerCharacter.cpp:1819-1829 (PlayerCharacter::Revert)
    if (data)
    {
        delete[] data;
        pchargenskilluses = 0;
        pchargenskilluses = new float[0x15];
        SInt32 i = 0;
        do
        {
            pchargenskilluses[i] = 0.0f;
            i++;
        } while (i < 0x15);
    }

// src/Oblivion/AI/PlayerCharacter.cpp:3081-3090 (PlayerCharacter::LoadGame)
    if (pSaveLoadGame->GetCurrentVersion() >= 0x63)
    {
        UInt8 ccount;
        LoadGameData(&ccount, 1);
        if (ccount)
        {
            if (!pchargenskilluses)
                pchargenskilluses = new float[ccount];
            LoadGameData(pchargenskilluses, ccount * 4);
        }
    }

// src/TESShared/TESSaveLoadGame.cpp:452-460 (TESSaveLoadGame::LoadGameData)
void TESSaveLoadGame::LoadGameData(void* apData, UInt32 aiSize)
{
    memcpy(apData, m_pBuffer, aiSize);
#ifdef XENON
    NiEndian::Swap32((char*)apData, aiSize / 4);
#endif
    AdvanceBuffer(aiSize);
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- None of `FP-001..FP-013` apply. `pchargenskilluses` is never freed to null except in `~PlayerCharacter`; `Revert` immediately reallocates `new float[0x15]`. Neither `TESSaveLoadGame::LoadGame` nor `LoadGameData` validates `ccount <= 0x15` or checks `aiSize` against remaining slab bytes.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Save a normal game (`save base_chargen`), locate the `PlayerCharacter` (`FormID 0x00000014`) change record in `base_chargen.ess`, patch the `UInt8 ccount` byte (normally `0x15`) at the `pchargenskilluses` offset to `0xFF` (optionally extending the change record size/padding by `936` bytes so `m_pBuffer` read stays in-bounds).
2. Load the patched `.ess` in `Oblivion64.exe --guard-heap 1` via `load base_chargen_patched`.
3. **Expected failure:** Immediate `0xC0000005` heap write AV inside `memcpy` called from `TESSaveLoadGame::LoadGameData` <- `PlayerCharacter::LoadGame:3088` writing past the 84-byte `pchargenskilluses` page.

---

## EVIDENCE_PACKET: PKT-w71c3a-04

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-04`
- **Source Lead(s):** `L-w7-1c3a-04` (distinct override companion to `S-1`, `S-59`, `S-85`; sink callsite includes `RIP-127` `PlayerCharacter.cpp:6131`)
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::GetSaveSize` (`src/Oblivion/AI/PlayerCharacter.cpp:2052-2149`), `TESSaveLoadGame::SaveGame` (`src/TESShared/TESSaveLoadGame.cpp:1018-1034`), `PlayerCharacter::SaveInitialState` (`src/Oblivion/AI/PlayerCharacter.cpp:6129-6136`)
- **Line Shifts vs Stage-1:** `2052-2149` (Stage-1 `2043-2140`).
- **Open PR / Dedup Status:** `NONE` (distinct override from `S-1` `ExtraDataList::GetSaveSize`, `S-59` `TESSaveLoadGame::SaveGame`/`UnloadForm` initial-data addition, and `S-85` `InventoryChanges::GetSaveSize`).

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::GetSaveSize` (`PlayerCharacter.cpp:2052-2149`) accumulates the entire player record size into a 16-bit `UInt16 isize`—combining ~1.5 KB of fixed player fields, `Character::GetSaveSize(aiFlags)` (including inventory, extra data, and actor state), `Animation::GetAnimationSaveSize(this, p1stPersonAnimation)`, `pPlayerCombatList * 4`, `RandomDoorSpaceMap * 5`, `ConflictingObjects * 4`, `ActiveEffect::GetActiveEffectListSaveSize`, `pAttributeSkillCounts * 8`, `listTopics * 4`, `listQuestLog * 6`, `EffectSettingCollection::GetKnownEffectsSaveSize()`, `FaceGen`, `FullName`, and custom class data.
- Even when `Character::GetSaveSize` alone is below 64 KB (e.g., 50 KB), adding `PlayerCharacter`'s own lists (e.g., large `listTopics`, `listQuestLog`, `ActiveEffectList`, `pAttributeSkillCounts`) wraps `UInt16 isize` modulo `65,536`.
- Callers `TESSaveLoadGame::SaveGame` (`TESSaveLoadGame.cpp:1018-1033`) and `PlayerCharacter::SaveInitialState` (`PlayerCharacter.cpp:6130-6136`) allocate `CreateBuffer(isize)` (or `isize + 4`) with the wrapped small 16-bit value, then invoke `PlayerCharacter::SaveGame`, which writes the full `>= 65,536`-byte payload sequentially past the end of the non-reallocating `FormHeap` buffer -> **~64 KB heap buffer overflow** and truncated `.ess` record.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2052-2149 (PlayerCharacter::GetSaveSize — key accumulations)
UInt16 PlayerCharacter::GetSaveSize(UInt32 aiFlags)
{
    UInt16 isize = 0;
    ...
    isize += 0x240;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x31)
        isize += 0x120;
    isize += 0xC;
    isize += Character::GetSaveSize(aiFlags);
    ...
    if (pSaveLoadGame->GetCurrentVersion() >= 0x63)
    {
        isize += 2;
        if (pPlayerCombatList)
            isize += pPlayerCombatList->ItemsInList() * 4;
    }
    ...
    if (pSaveLoadGame->GetCurrentVersion() >= 0x6F)
        isize += RandomDoorSpaceMap.GetCount() * 5 + 2;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x73)
    {
        isize += 2;
        isize += ConflictingObjects.ItemsInList() * 4;
    }
    isize += ActiveEffect::GetActiveEffectListSaveSize(
        reinterpret_cast<BSSimpleList<ActiveEffect*>*>(pActiveEffectList), this) + 0x54;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x58)
    {
        isize += 4;
        if (pAttributeSkillCounts)
            isize += pAttributeSkillCounts->ItemsInList() * 8;
    }
    ...
    isize += 0x62;
    isize += listTopics.ItemsInList() * 4 + 2;
    isize += EffectSettingCollection::GetKnownEffectsSaveSize() + listQuestLog.ItemsInList() * 6;
    TESNPC* pnpc = (TESNPC*)GetObjectReference();
    isize += pnpc->GetFaceGenSaveSize(this);
    const char* pfullname = GetFullName();
    isize += (UInt8)(strlen(pfullname) + 1) + 1;
    ...
    return isize;
}

// src/TESShared/TESSaveLoadGame.cpp:1018-1034 (TESSaveLoadGame::SaveGame)
            UInt16 isize = pform->GetSaveSize(header.iFlags);
            isize += GetInitialDataSaveSize(pform, header.iFlags);
            WriteFile(pNewFile, &isize, 2);
            if (isize)
            {
                UInt8* buffer = (UInt8*)CreateBuffer(isize);
                SaveInitialData(pform, header.iFlags);
                pform->SaveGame(header.iFlags);
                if (buffer + isize != m_pBuffer)
                    MessageHandler::pHandler->Assert("SaveGame() call did not properly fill buffer.");
                SaveBuffer(pNewFile, buffer, isize);
                DestroyBuffer(buffer);
            }

// src/Oblivion/AI/PlayerCharacter.cpp:6129-6136 (PlayerCharacter::SaveInitialState)
    UInt32 iflags = pSaveLoadGame->GetChangeFlags(this, 0);
    UInt16 isize = GetSaveSize(iflags);
    pInitialStateBuffer = pSaveLoadGame->CreateBuffer(isize + 4);
    SaveGameData(&iflags, 4);
    pSaveLoadGame->SetUseNumericIDArray(0);
    SaveGame(iflags);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-008`:** `CreateBuffer(isize)` is non-reallocating, which makes the undersized `isize` wrap a deterministic heap buffer overflow (writes past the allocated slab).
- **Stage-1 drill-down check (`pAttributeSkillCounts`):** `BSSimpleList::AddHead`/`AddTail` (`TESShared/BSSimpleList.inl:41,61`) reject `nullptr`, so `pAttributeSkillCounts` cannot contain null items and does not cause a separate count drift; the defect is strictly `UInt16 isize` wraparound.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe --guard-heap 1` on a save with a large player inventory / active effects / known topics (or use a small `.esp`/console batch adding active effects / topics / inventory items so `Character::GetSaveSize` is ~50–60 KB and total `PlayerCharacter` payload exceeds 65,535 B).
2. Run `save test_pc_wrap`.
3. **Expected failure:** `UInt16 isize` wraps modulo 65,536; `PlayerCharacter::SaveGame` overflows the undersized `CreateBuffer(isize)` slab and immediately hits a `0xC0000005` heap write AV under `--guard-heap 1`.

---

## EVIDENCE_PACKET: PKT-w71c3a-05

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-05`
- **Source Lead(s) / Ripples:** `L-w7-1c3a-05`, `RIP-149` (closes `PlayerCharacter.cpp:3539` callsite sibling of `S-71`; related to `S-47` & `S-71`)
- **Rule / Axes / Severity:** `PB-008` | `CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::RestoreInitialState` (`src/Oblivion/AI/PlayerCharacter.cpp:3511-3545`), callers `Script::RevertWorld` (`src/TESShared/TESScriptFunctions.cpp:4040-4053`) and `WinMain` `bResetGame` (`src/Oblivion/Misc/Main.cpp:5268-5305`)
- **Line Shifts vs Stage-1:** `3511-3545`, `LoadQueuedData(0)` at `:3539` (matches `RIP-149`; Stage-1 wrote `3502-3538` / `3530`). Note `Main.cpp:6108` is inside `#ifdef XENON` (`FP-003`), while `Main.cpp:5291` and `TESScriptFunctions.cpp:4051` are live Windows x64 callers.
- **Open PR / Dedup Status:** `NONE` (distinct from `S-71` which only covers `PurgeSavedDataForLocation`/`LoadQueuedData` inside `TESSaveLoadGame.cpp`, and `S-47` which only covers `WinMain` `bResetGame`; neither covers `RestoreInitialState` directly mutating `m_pBuffer`/`m_bUseNumericIDArray` or the mid-gameplay `Script::RevertWorld` console entry point).

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::RestoreInitialState` (`PlayerCharacter.cpp:3511-3545`) performs two unsynchronized mutations against global `TESSaveLoadGame` state while `pIOManager` and `BackgroundCloneThread` remain running:
1. Lines `3528-3532`: Temporarily redirects `pSaveLoadGame->m_pBuffer` to `pInitialStateBuffer` via `SetBufferPointer`, advances it through `LoadGameData`/`LoadGame`, flips `m_bUseNumericIDArray` (`0` -> `1`), and zeroes `m_pBuffer` (`SetBufferPointer(0)`) **without acquiring `TESSaveLoadGame::SaveGameCriticalSection` and without pausing `pIOManager`**.
2. Line `3539` (`RIP-149`): Invokes `pSaveLoadGame->LoadQueuedData(0)` (`TESSaveLoadGame.cpp:4284-4310`), which mutates `m_pBuffer` across `LoadAnimations`/`LoadAttachedAnimations`/`LoadCharControllers`/`LoadHavokData` without `SaveGameCriticalSection` or pausing `pIOManager`.
- Both active Windows x64 callers—especially `Script::RevertWorld` (`TESScriptFunctions.cpp:4040-4053`, callable mid-gameplay via console `RevertWorld` while exterior streaming is active) and `WinMain` `bResetGame` (`Main.cpp:5291`)—never pause `pIOManager` or cancel queued `ModelLoader` tasks before calling `RestoreInitialState`. Concurrent `BackgroundCloneThread` execution of `TESObjectREFR::Load3D` -> `RestoreSavedAnimationData` races directly on `pSaveLoadGame->m_pBuffer` (null-pointer / wild-pointer read AV or stream corruption).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:3511-3545 (PlayerCharacter::RestoreInitialState)
void PlayerCharacter::RestoreInitialState(UInt32 aiFlags)
{
    if (appMain->GameReload())
        return;
    if (!pInitialStateBuffer)
    {
        Warning(" PlayerCharacter::RestoreInitialState(): Attempting to restore player's initial state, but the initial state buffer is empty");
        return;
    }
    pSaveLoadGame->ResetCurrentVersion();
    pSaveLoadGame->m_cCurrentVersion = pSaveLoadGame->m_cMinorVersion;
    bShowDeathMessage = 0;
    bool brestoreLoadingState = pSaveLoadGame->GetLoading();
    pSaveLoadGame->SetLoading(true);
    RevertStateInfo* prevertStateInfo = pSaveLoadGame->GetRevertStateInfo(this);
    pSaveLoadGame->m_iRevertState = TESSaveLoadGame::REVERT_BEFORE;
    Revert(aiFlags & TESSaveLoadGame::REVERT_BEFORE);
    pSaveLoadGame->SetBufferPointer((UInt8*)pInitialStateBuffer);
    UInt32 iflags;
    LoadGameData(&iflags, 4);
    pSaveLoadGame->SetUseNumericIDArray(0);
    LoadGame(iflags, aiFlags);
    pSaveLoadGame->SetBufferPointer(0);
    pSaveLoadGame->m_iRevertState = 0x60000000;
    Revert(aiFlags & 0x60000000);
    pSaveLoadGame->ProcessRevertStateInfo(this, prevertStateInfo);
    InitLoadGame(iflags, aiFlags);
    FinishInitLoadGame(iflags, aiFlags);
    pSaveLoadGame->LoadQueuedData(0);
    pSaveLoadGame->SetUseNumericIDArray(1);
    ForceChange(iflags);
    Interface::UpdateActorValue(ActorValue::VALUE_NONE);
    Interface::UpdateActorValue(ActorValue::FATIGUE);
    Interface::UpdateActorValue(ActorValue::HEALTH);
    Interface::UpdateActorValue(ActorValue::MAGICKA);
    pSaveLoadGame->SetLoading(brestoreLoadingState);
}

// src/TESShared/TESScriptFunctions.cpp:4040-4053 (Script::RevertWorld — live console caller, never pauses pIOManager)
bool Script::RevertWorld(SCRIPT_FUNCTION_ARGS)
{
    UInt32 iflags = pSaveLoadGame->GetChangeFlags(pPlayer, 0);
    pSaveLoadGame->SetLoading(true);
    pSaveLoadGame->RevertCurrentChanges(false);
    pSaveLoadGame->PerformDeferredDeletions();
    pSaveLoadGame->SetLoading(false);
    pSaveLoadGame->PerformDeferredInitActorPackages();
    g_processManager.InitPackageLocations();
    pDataHandler->UpdateAutoCalcNPCs();
    pPlayer->RestoreInitialState(iflags);
    return true;
}

// src/TESShared/TESSaveLoadGame.cpp:4284-4310 (TESSaveLoadGame::LoadQueuedData — no SaveGameCriticalSection)
void TESSaveLoadGame::LoadQueuedData(bool abUpdateWorld)
{
    if (!GetLoading())
        return;
    LoadAnimations();
    LoadAttachedAnimations();
    LoadCharControllers();
    ...
    LoadHavokData();
    FinalizeQueuedForms();
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** `Main.cpp:6108` is `#ifdef XENON` and excluded; `Main.cpp:5291` and `TESScriptFunctions.cpp:4051` are active on Windows x64.
- **Buffer lifetime check:** `pInitialStateBuffer` is allocated once in `SaveInitialState` (`Main.cpp:5192`) and freed only in `~PlayerCharacter` (`:4636`), so it does not dangle itself; the hazard is strictly the concurrent unlocked mutation of `TESSaveLoadGame::m_pBuffer` and queued load lists against `BackgroundCloneThread`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe --guard-heap 1` pinned to 2 cores (affinity `0x3`).
2. Rapidly alternate exterior cell streaming (`coc ICWaterfront`, `coc WeynonPriory`) to keep `BackgroundCloneThread` executing `Load3D` / `RestoreSavedAnimationData`, and while cells are streaming execute console `RevertWorld` (or Exit-to-Main-Menu `bResetGame`) repeatedly.
3. **Expected failure:** `0xC0000005` AV when `SetBufferPointer(0)` at `PlayerCharacter.cpp:3532` or `LoadQueuedData(0)` at `:3539` collides with `BackgroundCloneThread` dereferencing `TESSaveLoadGame::m_pBuffer`.

---

## EVIDENCE_PACKET: PKT-w71c3a-06

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-06`
- **Source Lead(s):** `L-w7-1c3a-06` (horizontal sibling of `G-180` `TESObjectCELL` & `G-181` `TESSaveLoadGame::SaveHeader`)
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::GetSaveSize` (`:2131-2132`), `PlayerCharacter::SaveGame` (`:2631-2637`), `PlayerCharacter::LoadGame` (`:3305-3313`), `TESFullName::SetFullName` (`src/TESShared/TESFullName.h:43`)
- **Line Shifts vs Stage-1:** `2131-2132, 2631-2637, 3305-3313` (Stage-1 `2123-2124, 2623-2627, 3297-3304`).
- **Open PR / Dedup Status:** `NONE` (distinct from `G-180` and `G-181`).

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::SaveGame` (`:2631-2637`) truncates `strlen(pfullname) + 1` into `UInt8 clength`, and `PlayerCharacter::LoadGame` (`:3305-3313`) reads `clength` bytes into an **uninitialized** stack buffer `char pfullname[260]` without appending a NUL terminator before passing it to `base->SetFullName(pfullname)` (`BSStringT<char>::Set(apName, 0)`, which reads until `\0`).
- **Case 1 (`strlen == 255`):** `UInt8 clength = (UInt8)(255 + 1) = 0`. `SaveGame` writes `0` bytes; `LoadGame` writes `0` bytes into uninitialized `pfullname[260]` and calls `SetFullName(pfullname)` -> **reads arbitrary uninitialized stack bytes** and corrupts the player's name (or reads past stack frame if no NUL in `pfullname[260]`).
- **Case 2 (`strlen >= 256`, e.g., 260 via OBSE `SetName`):** `UInt8 clength` wraps to `5`, writing 5 non-NUL bytes (`"AAAAA"`) with no NUL terminator. `LoadGame` copies 5 non-NUL bytes into uninitialized `pfullname[260]` and `SetFullName(pfullname)` over-reads uninitialized stack bytes past index 5.
- **Case 3 (crafted `.ess` with `clength = 255` non-NUL bytes):** `LoadGame` reads 255 non-NUL bytes into uninitialized `pfullname[260]`; `SetFullName` over-reads uninitialized stack bytes past index 255.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2131-2132 (PlayerCharacter::GetSaveSize)
    const char* pfullname = GetFullName();
    isize += (UInt8)(strlen(pfullname) + 1) + 1;

// src/Oblivion/AI/PlayerCharacter.cpp:2631-2637 (PlayerCharacter::SaveGame)
    {
        const char* pfullname = GetFullName();
        UInt8 clength = strlen(pfullname) + 1;
        SaveGameData(&clength, 1);
        void* it = (void*)pfullname;
        SaveGameData(it, clength);
    }

// src/Oblivion/AI/PlayerCharacter.cpp:3305-3313 (PlayerCharacter::LoadGame)
    {
        UInt8 clength;
        LoadGameData(&clength, 1);
        char pfullname[260];
        LoadGameData(pfullname, clength);
        TESNPC* base = (TESNPC*)GetObjectReference();
        base->SetFullName(pfullname);
    }

// src/TESShared/TESFullName.h:43
    void SetFullName(const char* apName) { this->cFullName.Set(apName, 0); }
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- None of `FP-001..FP-013` apply. Player names >= 255 chars are trivially settable at runtime via integrated native OBSE `SetName` (`src/OBSE/Commands_Inventory.cpp:1827`) or a custom `.esp` overriding `NPC_` `0x00000007` `FULL`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any save.
2. Set player base name to 255 (or 260) `'A'` characters via OBSE console (`player.SetName "<255 A's>"` or 260 `'A'`s).
3. Run `save test_pcname`, then `load test_pcname`.
4. **Expected failure:** `test_pcname.ess` stores `clength = 0x00` (or `0x05` + `"AAAAA"` without NUL); on `load`, `LoadGame:3312` reads uninitialized stack bytes from `pfullname[260]` and sets the player's name to corrupted stack garbage.

---

## EVIDENCE_PACKET: PKT-w71c3a-07

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-07`
- **Source Lead(s):** `L-w7-1c3a-08`
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::CleanOrphanedMagicModifiers` (`src/Oblivion/AI/PlayerCharacter.cpp:1910-1938`), callers `Actor::FinishInitLoadGame` (`src/Oblivion/AI/Actor.cpp:5866`) and `PlayerCharacter.cpp:8074`; `EffectItem::Load` (`src/TESShared/Magic/EffectItem.cpp:527-546`); `ShieldEffect::LoadGame` (`src/Oblivion/Magic/ShieldEffect.cpp:136-141`); `ActorValue::VALUE_NONE = -1` (`src/TESShared/ActorValue.h:140`)
- **Line Shifts vs Stage-1:** `1910-1938` (Stage-1 `1901-1930`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::CleanOrphanedMagicModifiers` (`:1910-1938`) rebuilds `float RebuiltList[0x48]` on the stack from active recoverable `ValueModifierEffect`s, checking signed `SInt32 actorValue` ONLY against the upper bound (`if (actorValue < 0x48)`) with **no lower-bound check (`actorValue >= 0`)** at both `:1930` (`EffectItem::data.iActorValue`) and `:1936` (`ShieldEffect::GetAdditionalActorValue()`):
- `EffectItem::Load` (`EffectItem.cpp:534-545`) loads `EffectItemData` verbatim from an `.esp` `EFIT` chunk without validating `data.iActorValue >= 0` (and only overwrites `data.iActorValue` when `FIXED_ACTOR_VALUE` is set; non-fixed `ValueModifierEffect`s like Fortify/Drain Attribute/Skill preserve any negative 32-bit `iActorValue`, including `ActorValue::VALUE_NONE == -1` or arbitrary negative offsets like `-100`).
- Crucially, when `data.iActorValue == -1` (`ActorValue::VALUE_NONE`), `PlayerCharacter::MagicModActorValue` (`:1105`) and `AlterModifier` (`:721`) explicitly guard `if (aiWhich != ActorValue::VALUE_NONE)` so casting the spell succeeds cleanly—then on the next save-load (`Actor::FinishInitLoadGame:5866`) or fast-travel/teleport (`PlayerCharacter.cpp:8074`), `CleanOrphanedMagicModifiers` evaluates `-1 < 0x48` as **true** and executes `RebuiltList[-1] += peffect->GetMagnitude();` (out-of-bounds stack write below `RebuiltList`, or arbitrary negative stack corruption for larger negative `.esp` `iActorValue` or `.ess`-loaded `ShieldEffect::eAdditionalActorValue` at `ShieldEffect.cpp:140`).
- Sibling `PlayerCharacter::GetModifier` (`:3651`), `GetActorValue` (`:1319`), `GetActorFloatValue` (`:981`), `AlterModifier` (`:721`), `MagicModActorValue` (`:1105`), and `ScriptModActorValue` (`:1400`) also index `[0x48]` arrays without full `>= 0 && < 0x48` bounds checks.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:1910-1939 (PlayerCharacter::CleanOrphanedMagicModifiers)
void PlayerCharacter::CleanOrphanedMagicModifiers()
{
    float RebuiltList[0x48];
    memset(RebuiltList, 0, sizeof(RebuiltList));
    for (BSSimpleList<ActiveEffect*>* plist = GetActiveEffectList();
         plist && plist->GetItem(); plist = plist->m_pkNext)
    {
        ActiveEffect* peffect = plist->GetItem();
        if (!dynamic_cast<ValueModifierEffect*>(peffect))
            continue;
        ShieldEffect* pshieldEffect;
        if ((peffect->GetEffectItem())->data.iEffectID == 'HSIF' || (peffect->GetEffectItem())->data.iEffectID == 'HSIL' || (peffect->GetEffectItem())->data.iEffectID == 'HSRF')
            pshieldEffect = (ShieldEffect*)peffect;
        else
            pshieldEffect = 0;
        if (peffect->GetSpellType() == MagicSystem::ABILITY)
            continue;
        if (!(peffect->GetEffectItem())->GetEffectSetting()->IsFlagSet(EffectSetting::RECOVER))
            continue;
        SInt32 actorValue = (peffect->GetEffectItem())->data.iActorValue;
        if (actorValue < 0x48)
            RebuiltList[actorValue] += peffect->GetMagnitude();
        if (pshieldEffect)
        {
            actorValue = pshieldEffect->GetAdditionalActorValue();
            if (actorValue < 0x48)
                RebuiltList[actorValue] += peffect->GetMagnitude();
        }
    }
    memcpy(MagicActorValueModifiers, RebuiltList, sizeof(RebuiltList));
}

// src/TESShared/Magic/EffectItem.cpp:533-546 (EffectItem::Load — raw unchecked iActorValue)
        memset(&data, 0, sizeof(data));
        apFile->GetChunkData(&data, sizeof(data));
        pEffectSetting = EffectSettingCollection::GetEffectSetting(GetEffectID());
        ...
        else
        {
            if (pEffectSetting->IsActorValueUsed() && pEffectSetting->IsFlagSet(EffectSetting::FIXED_ACTOR_VALUE))
                data.iActorValue = (ActorValue::Index)pEffectSetting->GetAssociatedItemID();

// src/Oblivion/Magic/ShieldEffect.cpp:136-141 (ShieldEffect::LoadGame — raw unchecked SInt32)
void ShieldEffect::LoadGame(Actor* apActor)
{
    ActiveEffect::LoadGame(apActor);
    if (pSaveLoadGame->GetCurrentVersion() >= 0x6E)
    pSaveLoadGame->LoadGameData(&eAdditionalActorValue, 4);
}

// src/TESShared/ActorValue.h:140
        VALUE_NONE = -1,
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- None of `FP-001..FP-013` apply. `actorValue` is explicitly typed signed `SInt32` (`:1929`), so negative values pass `actorValue < 0x48`. `MagicModActorValue:1105` guards `!= VALUE_NONE` (`-1`), proving an active `ValueModifierEffect` with `iActorValue == -1` survives `Start()` and reaches `CleanOrphanedMagicModifiers()`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Create a minimal `.esp` defining a Self-target Fortify Attribute (`FOAT`) spell (`duration = 60`, `magnitude = 10`) whose `EFIT.iActorValue` is `-1` (or `-4096` to immediately hit an unmapped stack guard page).
2. Load the `.esp` in `Oblivion64.exe`, cast the spell (`player.cast <spellID> player`), and trigger `CleanOrphanedMagicModifiers` via fast-travel or `save test_av` -> `load test_av`.
3. **Expected failure:** Out-of-bounds stack write to `RebuiltList[actorValue]` at `PlayerCharacter.cpp:1931` (`0xC0000005` write AV for large negative `iActorValue`, or corrupted local stack frame for `-1`).

---

## EVIDENCE_PACKET: PKT-w71c3a-08

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-08`
- **Source Lead(s):** `L-w7-1c3a-09`
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::SetSelectedSpell` (`src/Oblivion/AI/PlayerCharacter.cpp:3378-3400`), `PlayerCharacter::Preload1stPersonAnimsFileList` (`src/Oblivion/AI/PlayerCharacter.cpp:595-603`), `EffectItemList::GetCostliestEffect` (`src/TESShared/Magic/EffectItemList.cpp:152-177`)
- **Line Shifts vs Stage-1:** `595-603, 3378-3400` (Stage-1 `586-594, 3369-3391`).
- **Open PR / Dedup Status:** `NONE` (distinct from `G-166` `MagicShaderHitEffect` and `S-93` `InventoryChanges`).

### (2) Defect Claim & Violated Invariant
Two fixed-buffer stack overflows plus a deterministic null dereference in `PlayerCharacter`:
1. **`PlayerCharacter::SetSelectedSpell` (`:3386-3393`) — Null Deref + `/GS` Stack Buffer Overflow:**
   - Calls `pSelectedSpell->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName()` without checking `GetCostliestEffect(...) != nullptr`. `EffectItemList::GetCostliestEffect` (`EffectItemList.cpp:152-177`) returns `0` whenever a spell/scroll has an empty `EffectItemList` or all-disabled effects. Callers `TESScriptFunctions.cpp:761,8927`, `QuickKeysMenu.cpp:1111,1283`, `SetSelectedScroll:3416`, and `InitLoadGame:2689` do NOT pre-check `GetCostliestEffect()` -> deterministic null read AV (`0xC0000005`).
   - Formats `"%s\\%s"` with `"Icons"` + `GetTextureName()` via unbounded `sprintf` into `char picon[MAX_PATH]` (260 bytes). Any modded `MGEF` `ICON` path > 253 bytes overflows `picon[260]` and triggers `/GS` stack smash (`0xC0000409`).
2. **`PlayerCharacter::Preload1stPersonAnimsFileList` (`:595-603`) — `/GS` Stack Buffer Overflow:**
   - Copies `sFirstPersonSkeleton.uValue.str` via unbounded `strcpy` into `char p1stPersonAnimsDirectory[0x104]` (260 bytes) and then `strcpy(pslash + 1, "IdleAnims")` (10 bytes). Any `Oblivion.ini` `sFirstPersonSkeleton` >= 260 bytes (or with final `\` at offset >= 250) overflows the stack buffer at startup (`Main.cpp:5045`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:3378-3400 (PlayerCharacter::SetSelectedSpell)
void PlayerCharacter::SetSelectedSpell(MagicItem* apSelectedSpell)
{
    MagicItem* pOld = pSelectedSpell;
    if (pOld == apSelectedSpell)
        return;
    if (pOld)
        pOld->Unload(1);
    pSelectedSpell = apSelectedSpell;
    char picon[MAX_PATH];
    if (pSelectedSpell)
        sprintf(picon, "%s\\%s", "Icons", pSelectedSpell->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName());
    else if (MagicSystem::GetDefaultPlayerSpell())
        sprintf(picon, "%s\\%s", "Icons",
            MagicSystem::GetDefaultPlayerSpell()->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName());
    else
        sprintf(picon, "%s\\icon_hud_default_magic.dds", "Icons");
    Interface::SetHUDMagicIcon(picon);
    if (pSelectedSpell)
        pSelectedSpell->Preload(0);
    ReviseTelekinesisSelected();
    ResetMagicCastSound();
}

// src/TESShared/Magic/EffectItemList.cpp:152-177 (EffectItemList::GetCostliestEffect)
EffectItem* EffectItemList::GetCostliestEffect(MagicSystem::Range aeRange, bool abAreaOnly)
{
    EffectItem* pcostliestItem = 0;
    EffectItemList* plist = this;
    if (plist->IsEmpty())
        return 0;
    ...
    return pcostliestItem;
}

// src/Oblivion/AI/PlayerCharacter.cpp:595-603 (PlayerCharacter::Preload1stPersonAnimsFileList)
void PlayerCharacter::Preload1stPersonAnimsFileList()
{
    char p1stPersonAnimsDirectory[0x104];
    strcpy(p1stPersonAnimsDirectory, sFirstPersonSkeleton.uValue.str);
    char* pslash = strrchr(p1stPersonAnimsDirectory, '\\');
    if (pslash)
        strcpy(pslash + 1, "IdleAnims");
    pIdleManager->AddRootIdleArray(p1stPersonAnimsDirectory);
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-004`:** Checked all 27 callers of `SetSelectedSpell`: while `MagicMenu.cpp:1031` and `OBSE/Commands_Player.cpp:204` guard `GetCostliestEffect`, `TESScriptFunctions.cpp:761,8927`, `QuickKeysMenu.cpp:1111,1283`, `SetSelectedScroll:3416`, and `InitLoadGame:2689` do NOT. Neither `SetSelectedSpell` nor `Preload1stPersonAnimsFileList` bounds-checks string length.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. **Repro A (Null Deref):** Load a minimal `.esp` containing a `SPEL` record with 0 `EFIT` subrecords; run `player.addspell <spellID>` then open QuickKeys/script `SelectSpell` (or `player.addspell` on a spell with empty effect list and invoke `SetSelectedSpell` via `TESScriptFunctions`). Expect immediate `0xC0000005` null read AV at `PlayerCharacter.cpp:3388`.
2. **Repro B (`/GS` Stack Overflow):** Set `sFirstPersonSkeleton` in `Oblivion.ini` to a 280-char path (or load a `.esp` overriding an `MGEF` `ICON` path to 260 chars and select a spell with that effect). Expect immediate `0xC0000409` `/GS` security cookie abort.

---

## EVIDENCE_PACKET: PKT-w71c3a-09

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-09`
- **Source Lead(s):** `L-w7-1c3a-12`
- **Rule / Axes / Severity:** `PB-002` | `TEARDOWN_ORDER`, `RAW_PTR_LIFETIME` | `MEDIUM`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::Resurrect` (`src/Oblivion/AI/PlayerCharacter.cpp:1572-1599`), `HighProcess::~HighProcess` (`src/Oblivion/AI/HighProcess.cpp:7787-7792`), `MiddleHighProcess::~MiddleHighProcess` (`src/Oblivion/AI/MiddleHighProcess.cpp:5387-5425`), `CameraCaster` (`src/TESShared/Havok/CameraCaster.h:40-76`), caller `Script::ResurrectActorFunction` (`src/TESShared/TESScriptFunctions.cpp:3733-3743`)
- **Line Shifts vs Stage-1:** `1572-1599` (Stage-1 `1563-1590`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
When `player.resurrect` is invoked (`TESScriptFunctions.cpp:3741` -> `PlayerCharacter::Resurrect` at `PlayerCharacter.cpp:1572-1599`):
1. **Live `HighProcess` teardown & state desync:** Line `1576` executes `delete pCurrentProcess;` while `pPlayer->pCurrentProcess == this`, explicitly tripping Bethesda's own fatal warning in `HighProcess::~HighProcess` (`HighProcess.cpp:7790-7791`: `"Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash."`). `MiddleHighProcess::~MiddleHighProcess` (`:5401-5421`) deletes `pWeapon`, `pTorch`, `pAmmo`, `pShield`, `pAnimation`, and nulls `pLightingProperty` / `spCharController`. `PlayerCharacter::Resurrect` then replaces `pCurrentProcess` with a blank `HighProcess` copied from a fresh `LowProcess`, calls `Actor::Resurrect(0, 0, 0)` (which immediately returns for `this == pPlayer` at `Actor.cpp:10566`), and only calls `InitHavok()` + `InitAnimation()`—leaving `pLightingProperty` null and equipped `pWeapon`/`pAmmo`/`pTorch`/`pShield` desynchronized from `ExtraWorn` inventory flags.
2. **Orphaned & leaked `CameraCaster` with live Havok phantoms:** Lines `1589, 1592` overwrite `pCameraCaster = new CameraCaster(8.0f, kFilter.GetGroup());` (or `0`) **without calling `pCameraCaster->Remove()` or `delete pCameraCaster`**. The prior `CameraCaster` is leaked on every call and its two `NiPointer<bhkSimpleShapePhantom>` objects (`spPlayerShapePhantom`, `spHorseShapePhantom`) remain permanently attached to the cell's `bhkWorld` broadphase without an owner.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:1572-1599 (PlayerCharacter::Resurrect)
void PlayerCharacter::Resurrect(bool abResetInventory, bool abAttach3D, bool abGetupResurect)
{
    fMagickaModifier = fHealthModifier = fFatigueModifier = 0.0f;
    Interface::UpdateActorValue(ActorValue::FATIGUE);
    Interface::UpdateActorValue(ActorValue::HEALTH);
    Interface::UpdateActorValue(ActorValue::MAGICKA);
    delete pCurrentProcess;
    this->pCurrentProcess = new LowProcess;
    HighProcess* phighProcess = new HighProcess;
    phighProcess->Copy(pCurrentProcess);
    g_processManager.RemoveReference(this, GetCurrentProccesType());
    delete pCurrentProcess;
    pCurrentProcess = phighProcess;
    g_processManager.RemoveReference(this, GetCurrentProccesType());
    InitHavok();
    bhkCharacterController* pcon = GetCharController();
    if (pcon)
    {
        CFilter kFilter;
        kFilter = pcon->GetCollisionFilter();
        pCameraCaster = new CameraCaster(8.0f, kFilter.GetGroup());
    }
    else
        this->pCameraCaster = 0;
    Actor::Resurrect(0, 0, 0);
    InitAnimation();
}

// src/Oblivion/AI/HighProcess.cpp:7787-7791 (HighProcess::~HighProcess)
HighProcess::~HighProcess()
{
    BaseProcess* playerProcess = pPlayer->GetCurrentAIProcess();
    if (playerProcess == this && !pDataHandler->GetClearingData())
        Warning("Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash.");

// src/TESShared/TESScriptFunctions.cpp:3733-3743 (Script::ResurrectActorFunction)
bool Script::ResurrectActorFunction(SCRIPT_FUNCTION_ARGS)
{
    Actor* pActor = dynamic_cast<Actor*>(apRefObject);
    ...
    if (pActor)
        pActor->Resurrect(true, pActor->m_spData3D != 0, iGetupResurect == 1);
    return true;
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Narrowed vs Stage-1:** `pPlayer` is intentionally never registered in `g_processManager`'s `ReferenceProcessList`s (the identical `new HighProcess; Copy; RemoveReference; delete; RemoveReference` sequence appears in `PlayerCharacter::PlayerCharacter` at `:4436-4443`), so the double `RemoveReference` is NOT a bug.
- **`FP-005`:** Unlike a one-time process-exit leak, `pCameraCaster` leaks mid-session on every `player.resurrect` AND leaves orphaned `bhkSimpleShapePhantom`s active in the cell's `bhkWorld` while `delete pCurrentProcess` destroys active player process state (`pWeapon`/`pAmmo`/`pTorch`/`pShield`/`pLightingProperty`).

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any save with a weapon/torch equipped in 3rd person (so `pCameraCaster` is attached to `bhkWorld`).
2. Run console `player.kill` (or while alive) followed by `player.resurrect`.
3. **Expected failure:** Fires `HighProcess::~HighProcess` warning, leaks the active `CameraCaster` + its `bhkWorld` phantoms, and drops `pCurrentProcess->pWeapon`/`pAmmo`/`pTorch`/`pLightingProperty` out of sync with worn equipment (attacking/unequipping/lighting updates break or fault).

---

## EVIDENCE_PACKET: PKT-w71c3a-10

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-10`
- **Source Lead(s):** `L-w7-1c3a-15` (narrowed to the provably reachable null deref in `IsActorFollowingEscortingPlayer`)
- **Rule / Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::IsActorFollowingEscortingPlayer` (`src/Oblivion/AI/PlayerCharacter.cpp:1143-1174`), caller `ProcessLists::MoveActorsToJailMarker` (`src/Oblivion/AI/ProcessLists.cpp:3363`), `TESPackage::GetPackType` (`src/TESShared/Package.h:279`)
- **Line Shifts vs Stage-1:** `1143-1174` (Stage-1 `1134-1165`; null deref is at line `1162`, Stage-1 `1158`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
In `PlayerCharacter::IsActorFollowingEscortingPlayer(Actor* apActor, bool bAll)` (`:1143-1174`), when `bAll == true` (called from `ProcessLists::MoveActorsToJailMarker` at `ProcessLists.cpp:3363` over every actor across all 4 process lists whenever the player goes to jail or leaves jail):
- Line `1158`: `if (!pPack || pPack->GetLocationReference(apActor) != pPlayer)` explicitly enters the `if` body when `pPack == nullptr`.
- Line `1160`: `if (pref != pPlayer && (PlayerCharacter*)apActor->GetCurrentAIProcess()->GetTarget() != pPlayer) return false;` — if the packageless actor has `GetCurrentAIProcess()->GetTarget() == pPlayer` (e.g., an actor/guard targeting or greeting/attacking the player while `GetPackageSetAsPcurrent() == nullptr`), this `return false` is **not** taken.
- Line `1162`: Execution falls straight into `if (pPack->GetPackType() == 9)` (`TESShared/Package.h:279`: `return (PTYPE)PackData.cPackType;`), unconditionally dereferencing `pPack == nullptr` -> **deterministic `0xC0000005` null read AV**!

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:1143-1174 (PlayerCharacter::IsActorFollowingEscortingPlayer)
bool PlayerCharacter::IsActorFollowingEscortingPlayer(Actor* apActor, bool bAll)
{
    if (apActor->IsDead(false) || apActor->GetDisabled() || apActor->IsParalyzed()
        || apActor->IsRestrained())
        return false;
    apActor->GetCurrentAIProcess()->CheckforNewPackage(apActor, true);
    TESPackage* pPack = apActor->GetPackageSetAsPcurrent();
    if (bAll)
    {
        TESObjectREFR* pref = 0;
        if (pPack && pPack->GetPackageTarget())
        {
            pref = pPack->GetPackageTarget()->GetTargReference();
            if (!pref)
            {
                TESForm* pobject = pPack->GetPackageTarget()->GetTargObject();
                if (pobject && pobject == pPlayer->GetObjectReference())
                    pref = pPlayer;
            }
        }
        if (!pPack || pPack->GetLocationReference(apActor) != pPlayer)
        {
            if (pref != pPlayer && (PlayerCharacter*)apActor->GetCurrentAIProcess()->GetTarget() != pPlayer)
                return false;
            if (pPack->GetPackType() == 9)
                return false;
        }
        if (pref != pPlayer)
            return true;
    }
    ...

// src/Oblivion/AI/ProcessLists.cpp:3350-3368 (ProcessLists::MoveActorsToJailMarker — sole bAll=1 caller)
        while (plist && plist->GetItem())
        {
            Actor* pactor = 0;
            if (plist->GetItem()->IsActor())
                pactor = (Actor*)plist->GetItem();
            plist = plist->m_pkNext;
            if (!pactor)
                continue;
            if (pPlayer->IsActorFollowingEscortingPlayer(pactor, 1) && pInsideprison)
            {
                pactor->WaitforPlayerAtJailMarker(pInsideprison, abSetWaiting);
                ...

// src/TESShared/Package.h:279
    PTYPE GetPackType() { return (PTYPE)PackData.cPackType; }
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`IsActorFollowingEscortingPlayer` line 1148 (`apActor->GetCurrentAIProcess()`):** Caller-guarded (`ProcessLists.cpp:893, 3363` iterate process lists where actors own a process).
- **Other 3 helpers in `L-w7-1c3a-15` excluded per `FP-004`:**
  - `AddConflictingObject` (`:699-717`): Sole caller `TES.cpp:3830` runs inside `if (pObj)` immediately after `Set3DSimple`/`Load3D`, guaranteeing non-null `apRef->Get3D()`.
  - `SetControlsDisabled` (`:1414-1444`) & `UpdateRefLight` (`:1237-1247`): `ClearProcessItems` (`Actor.cpp:10290`) preserves `pCharController`, and `UpdateRefLight` only enters the branches when `m_Extra.GetLight()` matches an active 1st/3rd-person torch light on a loaded player.
- **Line `1162` (`pPack->GetPackType()`):** Directly contradicts the explicit `!pPack` condition 4 lines above (`:1158`) and has NO caller or callee guard preventing `pPack == nullptr` while `GetTarget() == pPlayer`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any exterior save near a guard / city (e.g., Imperial City Market District).
2. Spawn a packageless NPC/creature (`player.placeatme <actor_without_packages> 1`, e.g., a generic bandit/creature with empty package list) and make it target the player (`startcombat player` so `pCurrentProcess->GetTarget() == pPlayer`, while `GetPackageSetAsPcurrent() == nullptr`).
3. Commit a minor crime (or `player.setcrimegold 40`) and surrender to a guard -> "Go to Jail" (invoking `ProcessLists::MoveActorsToJailMarker` -> `IsActorFollowingEscortingPlayer(pactor, 1)`).
4. **Expected failure:** Deterministic `0xC0000005` null read AV at `PlayerCharacter::IsActorFollowingEscortingPlayer:1162` (`pPack->GetPackType()`).
