## EVIDENCE_PACKET: PKT-w71c3b-04

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-04`
- **Source Leads:** `L-w7-1c3b-11`, `L-w7-1c3b-02` (distinct `CreateMouseSpring:9239` sink)
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:7138-7165` (`DestroyMouseSpring`), `:9237-9243` (`CreateMouseSpring`), `:10543-10578` (`UpdateMouseSpring`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from `S-11` (refuted `bhkUnaryAction::operator*` in `TelekinesisEffect`), `S-12` (`TelekinesisEffect::pRef` UAF), and `AU-1C-3a:L-w7-1c3a-01` (`pGrabbedObject` UAF).

### (2) Defect Claim & Violated Invariant
- Three concrete, reachable null-pointer dereferences across the player mouse-spring lifecycle:
  1. **`DestroyMouseSpring:7153-7160` (`pw == nullptr` guaranteed crash on Exit-to-Main-Menu `Revert`):** Explicitly assigns `pw = 0;` when `!GetParentCell()` (or when an interior cell lacks a `bhkWorld`), then unconditionally calls `pw->MarkForWrite()` (`7155`) and `pw->UnMarkForWrite()` (`7160`). During Exit-to-Main-Menu (`Main.cpp:5276-5285`), `pPlayer->GetParentCell()->RemoveReference(pPlayer)` sets `pPlayer->pParentCell = nullptr` (`TESObjectCELL.cpp:2892`) **before** `pSaveLoadGame->RevertCurrentChanges(false)` invokes `PlayerCharacter::Revert:1848` -> `DestroyMouseSpring()`. Whenever `spGrabSpring` is non-null (e.g., active Telekinesis when dying and selecting Main Menu on `DeathMenu`, or PauseMenu -> Exit to Main Menu while Telekinesis holds an object), `DestroyMouseSpring:7155` deterministically faults with `0xC0000005`.
  2. **`CreateMouseSpring:9239` (`apObject->IsActor()` before `if (!apObject)` at `9241`):** `LoadGame:3064` restores `eGrabType == GRAB_INVENTORY_DROP`, and `InitLoadGame:2713-2716` sets `pGrabbedObject = nullptr` if the dropped item's plugin was removed (leaving `eGrabType == GRAB_INVENTORY_DROP` and `spGrabSpring == nullptr`). `FinishInitLoadGame:4326` skips `CreateMouseSpring` because `pGrabbedObject == nullptr`, but on the very next frame `PlayerCharacter::Update:5265-5266` calls `UpdateDropSpring` (`4095-4101`), which invokes `CreateMouseSpring(nullptr, GRAB_INVENTORY_DROP, ...)`. With default `bAllowHavokGrabTheLiving == false` (`361`), `apObject->IsActor()` at `9239` immediately dereferences `nullptr` two lines before `if (!apObject || !apObject->GetParentCell()) return;` (`9241`).
  3. **`UpdateMouseSpring:10544-10545,10571`:** Dereferences `pCell->GetInterior()` and `pWorld->PickObject(pd)` unchecked (despite guarding `if (pPlayer->GetParentCell())` 29 lines later at `10573`), and dereferences `ppickedRef->Get3D()->GetWorldBound()` (`10571`) with no null check on `Get3D()` (reachable if a Telekinesis-held object loses its 3D via `Disable`/`Set3D(0)` while `spGrabSpring` still references its `hkRigidBody`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:7138-7165 (DestroyMouseSpring)
void PlayerCharacter::DestroyMouseSpring()
{
    bhkMouseSpringAction* pAction = spGrabSpring;
    if (pAction)
    {
        TESObjectCELL* pcell = GetParentCell();
        bhkWorld* pw;
        if (pcell)
        {
            if (pcell->GetInterior())
                pw = (bhkWorld*)pcell->GetExtra()->GetBHKWorld();
            else
                pw = (bhkWorld*)TESObjectCELL::spExteriorWorld;
        }
        else
            pw = 0;
        spGrabSpring->Remove();
        pw->MarkForWrite();
        hkUnaryAction* pHkAction = spGrabSpring ? (hkUnaryAction*)spGrabSpring->phkObject : 0;
        hkEntity* pEntity = pHkAction ? pHkAction->getEntity() : 0;
        if (pEntity)
            pEntity->activate();
        pw->UnMarkForWrite();
    }
    spGrabSpring = 0;
    eGrabType = PlayerCharacter::GRAB_NONE;
    pGrabbedObject = 0;
}

// src/Oblivion/Misc/Main.cpp:5276-5286 (Exit-to-Main-Menu calls RemoveReference BEFORE Revert!)
        if (pPlayer->GetParentCell())
            pPlayer->GetParentCell()->RemoveReference(pPlayer);
        ...
        pSaveLoadGame->RevertCurrentChanges(false); // -> PlayerCharacter::Revert:1848 -> DestroyMouseSpring()

// src/TESShared/TESObjectCELL.cpp:2890-2895 (RemoveReference nulls pParentCell)
    else
    {
        apRef->SetParentCell(0);
        ...
    }

// src/Oblivion/AI/PlayerCharacter.cpp:1844-1848 (Revert)
    ActiveEffect::RevertActiveEffectList(pActiveEffectList, this); // ActiveEffect::Revert is a no-op
    ...
    DestroyMouseSpring();

// src/Oblivion/AI/PlayerCharacter.cpp:9237-9243 (CreateMouseSpring)
void PlayerCharacter::CreateMouseSpring(TESObjectREFR* apObject, PlayerCharacter::GrabbingType aeGrabType, float afDistance)
{
    if (!bAllowHavokGrabTheLiving.uValue.b && apObject->IsActor() && !apObject->IsDead(false))
        return;
    if (!apObject || !apObject->GetParentCell())
        return;

// src/Oblivion/AI/PlayerCharacter.cpp:4094-4104 & 5265-5266 (UpdateDropSpring called every frame in Update)
bool PlayerCharacter::UpdateDropSpring(float afTimeDelta)
{
    if (eGrabType == PlayerCharacter::GRAB_INVENTORY_DROP)
    {
        Controls* input = appMain->GetControls();
        if (!spGrabSpring)
        {
            CreateMouseSpring((TESObjectREFR*)pGrabbedObject, PlayerCharacter::GRAB_INVENTORY_DROP, GetScale() * fPlayerDropDistance.uValue.f);
        }

// src/Oblivion/AI/PlayerCharacter.cpp:2712-2716 (InitLoadGame leaves eGrabType == GRAB_INVENTORY_DROP with pGrabbedObject == 0)
    if (pSaveLoadGame->GetCurrentVersion() >= 0x40)
    {
        UInt32 igrabbedObjectID = (UInt32)(uintptr_t)this->pGrabbedObject;
        if (igrabbedObjectID)
            this->pGrabbedObject = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(igrabbedObjectID));
    }

// src/Oblivion/AI/PlayerCharacter.cpp:10543-10546, 10564-10574 (UpdateMouseSpring)
    TESObjectCELL* pCell = pPlayer->GetParentCell();
    bhkWorld* pWorld = pCell->GetInterior() ? (bhkWorld*)pCell->ExtraData.GetBHKWorld() : (bhkWorld*)TESObjectCELL::spExteriorWorld;
    if (pWorld->PickObject(pd))
    ...
    if (this->eGrabType == PlayerCharacter::GRAB_TELEKINESIS)
    {
        ...
        TESObjectREFR* ppickedRef = (TESObjectREFR*)this->pGrabbedObject;
        NiPoint3 boundCenter = ppickedRef->Get3D()->GetWorldBound().m_kCenter;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- Does `InterfaceManager::Idle` clear `spGrabSpring` when opening PauseMenu? Checked `InterfaceManager.cpp:3010-3015`: `DestroyMouseSpring()` is ONLY called when `InventoryMenu::bDragging` is true, NOT for Telekinesis or normal grab.
- Does `ActiveEffect::RevertActiveEffectList` (`ActiveEffect.cpp:1156-1170`) destroy `spGrabSpring` before `Revert:1848`? Checked: `ActiveEffect::Revert` is an empty no-op, and even if `TelekinesisEffect` called `DestroyMouseSpring()` there, `pPlayer->GetParentCell()` is ALREADY `nullptr` from `Main.cpp:5277`!
- `FP-011`: `bhkWorld::MarkForWrite()` is NOT null-`this`-safe (it dereferences `this->phkObject` / Havok critical section), and `TESObjectREFR::IsActor()` is a virtual call on `apObject == nullptr` (immediate vptr dereference at `0x0`).
- None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-mod repro #1 (`DestroyMouseSpring:7155`):** Launch `Oblivion64.exe`, load any save, cast Telekinesis on a nearby clutter item (so `spGrabSpring != nullptr`), open Pause Menu (`Esc`) -> Quit to Main Menu (or console `player.kill` while Telekinesis is active -> select Main Menu on `DeathMenu`).
- **Oracle #1:** Immediate `0xC0000005` null dereference in `PlayerCharacter::DestroyMouseSpring` (`PlayerCharacter.cpp:7155`, `pw->MarkForWrite()`).
- **Zero-mod repro #2 (`UpdateMouseSpring:10571`):** Cast Telekinesis on a clutter item, open console (`~`), click the held item and run `disable`, close console -> `0xC0000005` null dereference on `ppickedRef->Get3D()->GetWorldBound()`.

---
