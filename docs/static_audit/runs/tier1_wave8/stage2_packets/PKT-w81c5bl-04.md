## EVIDENCE_PACKET: PKT-w81c5bl-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-04`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L07"]` *(distinct `GetPackageLocation()` null-deref portion only; line `2566` nullable `ExtraDataList* plist` into `Actor::DropObject` is explicitly deduplicated to `S-121` / `RIP-270` / `RIP-398`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:2517-2567` (`LowProcess::ProcessEscort`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; distinct from `S-121` / `RIP-270` / `RIP-398`, which addresses `Actor::DropObject` receiving `plist == nullptr` at `:2566`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `LowProcess::ProcessEscort`, when an actor runs an item-escort package (`PTYPE_ESCORT` with an item target so `pitem != nullptr`) whose `TESPackage` has no `PLDT` location (`pPack->GetPackageLocation() == nullptr`), `TESPackage::IsActorAtLocation` (`Package.cpp:1521-1555`) falls back to `apActor`'s own package-start location and returns `true`. Execution enters `if (pitem)` (`LowProcess.cpp:2528`) and line `:2538` unconditionally dereferences `pPack->GetPackageLocation()->GetLocReference()` without a null check—even though line `:2553` in the very same block explicitly guards `if (pPack->GetPackageLocation())`—causing an immediate `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash site — `src/Oblivion/AI/LowProcess.cpp:2517-2568`:**
```cpp
    if (this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
    {
        Actor* pactor = (pTarget && pTarget->IsActor()) ? (Actor*)pTarget : 0;
        if (pactor)
        {
            if (this->pCurrentPackage->IsActorAtLocation(pactor, false, -1.0f))
                AddToProcedureIndexRunning(apActor, 1);
        }
        else
        {
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                UInt32 id = 0;
                if (plist && plist->GetReferencePointer())
                    id = plist->GetReferencePointer()->GetFormID();
                TESObjectREFR* pcont = pPack->GetPackageLocation()->GetLocReference();
                if (!pcont)
                    pcont = (TESObjectREFR*)pGenericLocation;
                if (pcont && pcont->HasContainer())
                {
                    apActor->PutItemInReference(pitem->GetContainerObject(), plist, pcont, pPack->GetPackageTarget()->GetTargValue(), id);
                    AddToProcedureIndexRunning(apActor, 1);
                    if (pitem)
                        delete pitem;
                    return;
                }
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                NiPoint3* ppoint = 0;
                PackageTarget* ptargactor = pPack->GetPackageTarget();
                if (pPack->GetPackageLocation())
                {
                    TESObjectREFR* pref = pPack->GetPackageLocation()->GetLocReference();
                    if (!pref)
                        pref = (TESObjectREFR*)pGenericLocation;
                    if (pref && (pref->GetObjectReference() == pXMarker || pref->GetObjectReference() == pXMarkerHeading))
                    {
                        NiPoint3 point = pref->GetLocationOnReference();
                        ppoint = new NiPoint3(point);
                    }
                }
                if (!ptargactor->GetTargReference())
                    pPack->GetPackageTarget()->GetTargValue();
                apActor->DropObject(pitem->GetContainerObject(), plist, pPack->GetPackageTarget()->GetTargValue(), ppoint, 0);
            }
            AddToProcedureIndexRunning(apActor, 1);
        }
    }
```

2. **`IsActorAtLocation` returns `true` when `pPackLoc == nullptr` — `src/TESShared/Package.cpp:909-914, 951-954, 958-963, 996-999, 1003-1014, 1521-1555`:**
```cpp
// TESPackage::GetLocationWorld (Package.cpp:909-914, 951-954)
TESWorldSpace* TESPackage::GetLocationWorld(Actor* apActor)
{
    TESWorldSpace* pretworld = 0;
    PackageLocation* ploc = pPackLoc;
    if (ploc && ploc->GetLocType() != PLT_CURRLOC)
    { ... }
    else if (apActor)
        pretworld = apActor->GetPackageStartLocationWorld();
    return pretworld;
}

// TESPackage::GetLocationCell (Package.cpp:958-963, 996-999)
TESObjectCELL* TESPackage::GetLocationCell(Actor* apActor)
{
    TESObjectCELL* pRetCell = 0;
    PackageLocation* pLoc = pPackLoc;
    if (pLoc && pLoc->GetLocType() != PLT_CURRLOC)
    { ... }
    else if (apActor)
        pRetCell = apActor->GetPackageStartLocationInteriorCell();
    return pRetCell;
}

// TESPackage::GetLocationCoord (Package.cpp:1003-1014)
const NiPoint3 TESPackage::GetLocationCoord(Actor* apActor)
{
    NiPoint3 locPt = NiPoint3::ZERO;
    PackageLocation* pLoc = pPackLoc;
    if (!pLoc || pLoc->GetLocType() == PLT_CURRLOC)
    {
        if (apActor)
            locPt = apActor->GetPackageStartLocationCoord();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        return locPt;
#endif
    }
```

3. **Caller dispatch — `src/Oblivion/AI/LowProcess.cpp:3640-3649` & `src/Oblivion/AI/MiddleLowProcess.cpp:442-444`:**
```cpp
// LowProcess.cpp:3640-3649
            case 7:
                switch ((SInt8)pCurrentPackage->GetPackType())
                {
                case PTYPE_FOLLOW:
                case PTYPE_ESCORT:
                case PTYPE_ACCOMPANY:
                case PTYPE_FLEE:
                    ProcessEscort(apActor);
                    break;
                }
                break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `LowProcess::Update` (`LowProcess.cpp:3640-3649`), `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:443`), `LowProcess::ProcessAquire` (`LowProcess.cpp:1506`) | `NO` | None check `GetPackageLocation() != nullptr` before invoking `ProcessEscort`. |
| Location check | `TESPackage::IsActorAtLocation` (`Package.cpp:1521-1555`) | `YES` (tolerates null `pPackLoc`) | Falls back to actor's own package start location (`GetLocationWorld/Cell/Coord`), returning `true` when `pPackLoc == nullptr`. |
| Crash site | `LowProcess::ProcessEscort` (`LowProcess.cpp:2538`) | `NO` | Dereferences `pPack->GetPackageLocation()->GetLocReference()` with no null guard despite line `:2553` checking `if (pPack->GetPackageLocation())`. |
| Deduplicated sibling sink | `LowProcess::ProcessEscort` (`LowProcess.cpp:2566`) | `NO` | Passing nullable `plist` into `Actor::DropObject` is already tracked in `S-121` (`RIP-270`, `RIP-398`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod `.esp` defines an Escort package (`PTYPE_ESCORT`, `Procedure_EscortObject`) targeting an item (`PTT_OBJECT` or non-actor `PTT_REFERENCE`) with no `PLDT` location subrecord (`pPack->GetPackageLocation() == nullptr`, permitted by `TESPackage::Load` and valid for `PLT_CURRLOC`-equivalent packages).
- **T1:** A Low- or MiddleLow-process NPC carrying that item evaluates the package (`apActor->GetItemBeingEscorted()` returns non-null `pitem`).
- **T2:** `LowProcess::Update` (`:3647`) or `LowProcess::ProcessAquire` (`:1506`) calls `LowProcess::ProcessEscort(apActor)`.
- **T3:** `pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f)` (`:2517`) uses the actor's start location (`Package.cpp:951, 996, 1007`) and returns `true`.
- **T4:** `pactor` is `nullptr` (item target), `pitem` is non-null, and line `:2538` executes `pPack->GetPackageLocation()->GetLocReference()` on `nullptr` -> immediate `0xC0000005` crash.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleHighProcess::ProcessEscort` and `HighProcess::ProcessEscort` (also queued in `RIP-268`/`RIP-269`/`RIP-398` for `S-121`) should be checked in their respective slices for the same `GetPackageLocation()->GetLocReference()` omission.
- **Sink Call-Site Siblings:** `LowProcess::ProcessEscort:2566` (`DropObject` null `plist`) is already tracked under `S-121` (`RIP-270`, `RIP-398`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires an item-escort package (`PTYPE_ESCORT` with non-actor target) that omits `PLDT` (`pPackLoc == nullptr`), which is uncommon in vanilla CS (CS typically emits `PLDT` for Escort packages unless edited/omitted by a mod or `PLT_CURRLOC` cleared). Also note `pPack->GetPackageTarget()` at `:2543, 2564, 2566` is effectively non-null whenever `pitem` is non-null (both `GetItemBeingEscorted()` and `SetTargetForPackage()` require `pPackTarg != nullptr`), so `:2538` `GetPackageLocation()` is the sole reachable null dereference here.

---
