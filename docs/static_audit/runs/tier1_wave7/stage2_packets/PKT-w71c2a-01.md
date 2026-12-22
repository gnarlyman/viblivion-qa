## EVIDENCE_PACKET: PKT-w71c2a-01

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-01`
- **Source Lead(s):** `L-w7-1c2a-02`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4332-4340` (`Actor::DropObject`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::DropObject` (`Actor.cpp:4312-4341`) explicitly accepts a nullable `ExtraDataList* apExtra` (copied into `list`) and enters the ownership-fixup block at `:4332` via `if (!list || !list->GetOwner() || ...)`. Line `:4334` guards `if (list && IsDead(false))`, proving `list` can be `nullptr` inside the block, yet line `:4339` unconditionally executes `list->SetOwnership(pPlayer->GetObjectReference())` whenever the actor is in an owned cell (`GetParentCell()->GetOwner() != nullptr`) and either the item's value is `<= fValueofItemForNoOwnership` or `IsDead(false)`. `ExtraDataList::SetOwnership` (`ExtraDataList.cpp:2639`) immediately dereferences `this` via `GetExtraData(EXTRA_OWNERSHIP)`, triggering a deterministic `0xC0000005` null-pointer crash. Multiple live non-player AI `Drop` procedure callers (`HighProcess.cpp:6557, 6594, 7681, 7718`, `MiddleHighProcess.cpp:6127, 6168`, `LowProcess.cpp:2566`) pass `plist == nullptr` whenever the dropped item comes from the NPC's unmodified base container (`pitem->pExtraObjectList == nullptr`).

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4312-4342`):**
```cpp
TESObjectREFR* Actor::DropObject(TESObject* apobject, ExtraDataList* apExtra, SInt32 ainumber, NiPoint3* apPoint, NiPoint3* apRotate)
{
    ExtraDataList* pextra = (ExtraDataList*)apExtra;
    ExtraDataList* list = pextra;
    bool bworn = list ? list->GetWorn(false) : false;
    if (this == pPlayer && pCurrentProcess && pCurrentProcess->GetAnimAction() != ANIM_ACTION_NONE && bworn)
    {
        Interface::ShowText(sAnimationCanNotUnequip.uValue.str, 0, 1, -1.0f);
        return 0;
    }
    TESObjectCELL* pparentcell = GetParentCell();
    if (IsFormHeapMemoryLow() && pparentcell)
    {
        TESObjectREFR* plootbag = pparentcell->GetLootBag();
        if (plootbag || (plootbag = pparentcell->CreateLootBagAtRef(this)) != 0)
        {
            RemoveItem((TESBoundObject*)apobject, apExtra, ainumber, 0, 0, plootbag, 0, 0, 1, 0);
            return 0;
        }
    }
    if (!list || !list->GetOwner() || (list->GetOwner() && IsDead(false)))
    {
        if (list && IsDead(false))
            list->RemoveOwnership();
        if (GetParentCell() && GetParentCell()->GetOwner())
        {
            if (TESValueForm::GetFormValue(apobject) <= fValueofItemForNoOwnership.uValue.f || IsDead(false))
                list->SetOwnership(pPlayer->GetObjectReference());
        }
    }
    TESObjectREFR* pdroppedref = RemoveItem((TESBoundObject*)apobject, apExtra, ainumber, 0, 1, 0, apPoint, apRotate, 1, 0);
```

**Callee (`src/TESShared/ExtraDataList.cpp:2639-2650`):**
```cpp
void ExtraDataList::SetOwnership(TESForm* apOwner)
{
    ExtraOwnership* pOwnership = (ExtraOwnership*)GetExtraData(EXTRA_OWNERSHIP);
    if (pOwnership)
    {
        if (apOwner == 0)
            RemoveExtra(pOwnership, true);
        else
            pOwnership->pOwner = apOwner;
    }
    else if (apOwner != 0)
        AddExtra(new ExtraOwnership(apOwner));
}
```

**Caller (`src/Oblivion/AI/HighProcess.cpp:6495-6558`, same pattern in `LowProcess.cpp:2548-2566` & `MiddleHighProcess.cpp:6115-6127`):**
```cpp
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
...
                else
                {
                    if (pitem->pExtraObjectList)
                        plist = pitem->pExtraObjectList->m_item;
...
                    apActor->DropObject(pitem->pContainerObj, plist, inumber, ppoint, 0);
                }
```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven. `HighProcess.cpp:6497-6557`, `MiddleHighProcess.cpp:6115-6127`, and `LowProcess.cpp:2548-2566` explicitly initialize `plist = 0` and only assign `plist = pitem->pExtraObjectList->m_item` when `pitem->pExtraObjectList != nullptr`. Any unmodified base-container item (or plain item added via `AddItem` without extra data) has `pExtraObjectList == nullptr`, passing `apExtra == nullptr` into `Actor::DropObject`. (Note: `PlayerCharacter::DropObject` overrides `Actor::DropObject`, so the crash specifically affects non-player `Actor` instances.)
- **`FP-011` (Null-`this` check in callee):** Disproven. `ExtraDataList::SetOwnership` immediately calls `GetExtraData(EXTRA_OWNERSHIP)`, which reads `this->m_pData` / presence bitmask at offset `+0x08/+0x10`, faulting immediately on `this == nullptr`.

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a minimal `.esp` containing an owned interior cell (cell owner set, e.g., an NPC or faction) and an NPC carrying an unmodified low-value base item (`value <= fValueofItemForNoOwnership`, e.g., a 1-gold apple/caliper) with an AI `Drop` package targeting that cell/marker (not a container).
2. `coc` into the owned interior cell and let the NPC execute its `Drop` package.
3. Observe deterministic `0xC0000005` null-pointer read AV inside `ExtraDataList::SetOwnership` called from `Actor::DropObject` (`Actor.cpp:4339`).

---
