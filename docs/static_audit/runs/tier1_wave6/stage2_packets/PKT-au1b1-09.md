## EVIDENCE_PACKET: PKT-au1b1-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-09`
- **Merged Stage-1 Leads:** `["AU-1B-1-L11"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:1244-1285` (`InventoryChanges::SetBestSoulGem`)
- **Impact Class:** `NULL_DEREF_CRASH` & `INFINITE_LOOP_HANG`
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `SetBestSoulGem`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`InventoryChanges::SetBestSoulGem(Actor* apActor)` iterates the caster's base `TESContainer` (`1244-1284`) to find empty soul gems even when no `ItemChange` delta (`pitem`) exists in `pListofChanges`. Two concrete defects exist in this loop: (1) At line `1277`, `if (pNpc && pitem->GetContainerObject() != pBlackSoulGem)` unconditionally dereferences `pitem` (instead of `papp`), even though for any positive-count base-container soul gem with no `ItemChange`, `pitem` is guaranteed `nullptr` (in fact, when `pitem != nullptr` and `i_count >= 0`, line `1260` executes `continue;`, so the ONLY way a positive-count base soul gem reaches line `1277` is with `pitem == nullptr`!), causing a deterministic `0xC0000005` null dereference whenever an actor whose base container has an empty soul gem soul-traps an NPC (`TESNPC`); (2) At lines `1264-1273`, `while (pextralist)` only advances `pextralist = pextralist->m_pkNext` inside `if (ExtraDataList* pextra = pextralist->m_item)`, hanging forever whenever `pitem->pExtraObjectList` is an allocated empty `BSSimpleList` head node (`m_item == nullptr`, e.g., as created by `ItemChange(apObject, aiNumber)` at line `1629` or left by `RemoveHead`/`RemoveAll`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:1226-1285
bool InventoryChanges::SetBestSoulGem(Actor* apActor)
{
    float fHighDesire;
    SOUL_LEVEL psoullevel;
    TESCreature* pCreature = dynamic_cast<TESCreature*>(apActor->GetObjectReference());
    TESNPC* pNpc = dynamic_cast<TESNPC*>(apActor->GetObjectReference());
    if (pCreature)
    {
        psoullevel = pCreature->GetSoul();
        fHighDesire = (float)TESSoulGem::GetSoulLevelValue(psoullevel);
    }
    else
    {
        psoullevel = SOUL_GRAND;
        fHighDesire = (float)TESSoulGem::GetSoulLevelValue(SOUL_GRAND);
    }

    TESSoulGem* pBest = 0;
    for (BSSimpleList<ContainerObject*>* pList = GetOriginalContainer()->GetObjectList(); pList; pList = pList->m_pkNext)
    {
        ContainerObject* pcontainer = pList->m_item;
        if (!pcontainer)
            continue;
        TESSoulGem* papp = dynamic_cast<TESSoulGem*>((TESBoundObject*)pcontainer->pObj);
        if (!papp)
            continue;
        ItemChange* pitem = GetObjectInList(papp, true, 0);
        SInt32 inumber = pcontainer->i_count;
        if (pitem)
            inumber += pitem->iNumber;
        if (papp->GetSoul())
            continue;
        if (pitem)
        {
            if (pList->m_item->i_count >= 0)
                continue;
            inumber = pitem->iNumber;
            BSSimpleList<ExtraDataList*>* pextralist = pitem->pExtraObjectList;
            while (pextralist)
            {
                if (ExtraDataList* pextra = pextralist->m_item)
                {
                    if (!pextra->GetSoul())
                        break;
                    pextralist = pextralist->m_pkNext;
                    inumber--;
                }
            }
        }
        if (inumber <= 0)
            continue;
        if (pNpc && pitem->GetContainerObject() != pBlackSoulGem)
            continue;
        float fDesire = (float)TESSoulGem::GetSoulLevelValue((SOUL_LEVEL)papp->GetSoulCapacity());
        if (fDesire >= fHighDesire)
        {
            if (!pBest || (float)TESSoulGem::GetSoulLevelValue((SOUL_LEVEL)pBest->GetSoulCapacity()) > fDesire)
                pBest = papp;
        }
    }
```

```cpp
// src/TESShared/InventoryChanges.cpp:1626-1631 (allocates empty BSSimpleList with m_item == 0)
ItemChange::ItemChange(TESBoundObject* apObject, SInt32 aiNumber)
{
    this->pContainerObj = (TESBoundObject*)apObject;
    pExtraObjectList = new BSSimpleList<ExtraDataList*>;
    iNumber = aiNumber;
}
```

```cpp
// src/Oblivion/Magic/SoulTrapEffect.cpp:102-125 (Reachable caller for ANY caster actor — NPC or Player!)
    Actor* pcaster = GetCaster() ? GetCaster()->GetCasterAsActor() : 0;
    Actor* ptargetActor;
    Creature* pcreature;
    if (GetTarget())
    {
        ptargetActor = GetTarget()->GetTargetAsActor();
        if (ptargetActor && ptargetActor->IsCreature() && this->pTarget)
            pcreature = static_cast<Creature*>(this->pTarget);
        else
            pcreature = 0;
    }
    else
    {
        ptargetActor = 0;
        pcreature = 0;
    }
    bool bcasterPlayer = pcaster ? pcaster->IsPc() : false;
    SInt32 isoul = pcreature ? pcreature->GetCreatureSoul() : 0;
    if (!ptargetActor || !pcaster || (pcreature && isoul <= 0))
        return;
    InventoryChanges* pinventory = pcaster->GetExtra()->GetContainerChanges();
    bool bsuccess = pinventory->SetBestSoulGem(ptargetActor);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 (Null Deref) | `InventoryChanges::SetBestSoulGem` (`InventoryChanges.cpp:1252-1278`) | `NO` | When `pitem == nullptr` and `pcontainer->i_count > 0` (unmodified base soul gem), line `1277` executes `pitem->GetContainerObject()` instead of `papp`. |
| Sink 2 (Infinite Loop) | `InventoryChanges::SetBestSoulGem` (`InventoryChanges.cpp:1264-1273`) | `NO` | `while (pextralist)` omits `else break;` when `pextralist->m_item == nullptr`, looping forever on any empty `BSSimpleList` head node. |
| Caller | `SoulTrapEffect::Finish` (`SoulTrapEffect.cpp:122`) | `NO` | Invoked whenever ANY actor (player OR NPC — e.g. necromancer/mage NPC!) kills a soul-trapped target (`ptargetActor`). Notice also `pinventory` is not even null-checked at `SoulTrapEffect.cpp:122`! |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Null deref):** An NPC (e.g., a vanilla necromancer/mage/merchant NPC whose base `TESNPC` `TESContainer` includes an empty `TESSoulGem` with `i_count > 0`, or a modded player base container containing an empty soul gem) casts Soul Trap on another NPC (`TESNPC`) and that target NPC dies while Soul Trap is active.
- **T1:** `SoulTrapEffect::Finish` (`SoulTrapEffect.cpp:122`) calls `pinventory->SetBestSoulGem(ptargetActor)`.
- **T2:** `pNpc = dynamic_cast<TESNPC*>(apActor->GetObjectReference())` (`1231`) is non-null.
- **T3:** The base-container loop (`1244`) visits the unmodified empty soul gem (`pcontainer->i_count > 0`, `papp->GetSoul() == 0`, `pitem = GetObjectInList(papp, true, 0) == nullptr`). `inumber = pcontainer->i_count > 0`.
- **T4:** Line `1277` executes `if (pNpc && pitem->GetContainerObject() != pBlackSoulGem)` -> dereferences `pitem == nullptr` (`0x0000000000000010`) -> **immediate deterministic `0xC0000005` crash!**
- **T5 (Infinite loop):** If a base container has `pcontainer->i_count < 0` for an empty soul gem and an `ItemChange* pitem` exists whose `pExtraObjectList` is an empty `BSSimpleList` (`m_item == nullptr`, e.g., created by `ItemChange(apObject, aiNumber)` at `1629` with no extra lists attached), lines `1264-1273` never advance `pextralist`, hanging the main thread permanently.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Pass 2 of `SetBestSoulGem` (`1288-1315`) correctly handles empty `pExtraObjectList` nodes (`if (!pextra || !pextra->GetSoul()) break;` at `1300`) and guarantees `pitem != nullptr` (`1291`).
- **Sink Call-Site Siblings:** `SoulTrapEffect::Finish` (`SoulTrapEffect.cpp:121-122`) calls `pcaster->GetExtra()->GetContainerChanges()->SetBestSoulGem(ptargetActor)` without checking `pinventory != nullptr` (secondary null deref if an NPC caster has never instantiated `ExtraContainerChanges`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Vanilla reachability of Sink 1:** The vanilla player base `TESNPC` (`0x00000007`) starts with no soul gems in its base `TESContainer`, so on an unmodified player `papp` is not found in Pass 1. However, `SoulTrapEffect::Finish` (`SoulTrapEffect.cpp:122`) runs for **any** `Actor* pcaster` (including NPCs who cast Soul Trap on another NPC or the player — e.g., necromancers/mages with empty soul gems in their base `TESNPC` container, or via console `cast` / minimal `.esp` giving an empty soul gem to an NPC/player base container). Line `1277` is an unmistakable, 100% deterministic null dereference (`pitem` is provably `nullptr` on every positive-count base soul gem that reaches `1277`!).

---
