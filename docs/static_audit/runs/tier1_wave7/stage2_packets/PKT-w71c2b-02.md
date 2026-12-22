## EVIDENCE_PACKET: PKT-w71c2b-02

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-02`
- **Source Leads:** `L-w7-1c2b-05`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:9375-9423` (`Actor::AddDeathItems`)
- **Rule / Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from `S-84` (`InventoryChanges::InitScripts` `tmpcount` underflow) and all other `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::AddDeathItems()` (`Actor.cpp:9375-9423`) has three compounded bugs in its leveled-death-item loop (`9392-9419`):
  1. **Stale loop-invariant `pcont` pointer (`9392`):** `ContainerObject* pcont = tempcont.objectList.m_item;` is initialized once before the `for (pList = &tempcont.objectList; pList; pList = pList->m_pkNext)` loop and is never reassigned to `pList->GetItem()` inside the loop. Every subsequent item (`pItem = pList->GetItem()->pObj`) uses item #0's `pcont->pObj` for the script check (`9400-9402`) and item #0's `pcont->i_count` (`9406, 9418`). When item #0 is scripted and item #1 is unscripted (or differently scripted), item #1 is added with item #0's `Script*` and `ScriptLocals*` attached to its `ExtraDataList` (corrupting script/item binding and `ScriptLocals` variable layout).
  2. **Heap leak & dropped item copies (`9405-9415`):** When `pScript != nullptr`, the inner loop `for (UInt32 n = 0; n < (UInt32)pcont->i_count; n++)` allocates `pExtra = new ExtraDataList` and `CloneLocals()` on every iteration, overwriting `pExtra` without adding it to the container, and only passes the final `pExtra` to `AddObjecttoContainer(pItem, pExtra, 1)` after the loop—leaking `i_count - 1` `ExtraDataList` + `ScriptLocals` objects and dropping `i_count - 1` copies.
  3. **Signed-to-unsigned `SInt32` -> `UInt32` wrap (`9406`):** `TESContainer::MultiplyContainerCounts(SInt32 aiMult)` (`TESContainer.cpp:354-362`) performs unchecked signed 32-bit multiplication (`pcont->i_count *= aiMult`). Nested `TESLevItem` death lists (`TESLeveledList.cpp:222-269`, `LVLO.sCount` up to `65,535`) can overflow `pcont->i_count` negative (e.g., `50000 * 50000 = -1,794,967,296`); casting `(UInt32)pcont->i_count` wraps to `>= 2,147,483,648` iterations of `new ExtraDataList` + `CloneLocals()`, causing deterministic OOM/hang on actor death.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:9375-9423
void Actor::AddDeathItems()
{
    TESActorBase* pBase = GetActorBase(true);
    TESLevItem* plevitem = (TESLevItem*)pBase->GetDeathItem();
    if (!plevitem)
    {
        pBase = GetActorBase(false);
        plevitem = (TESLevItem*)pBase->GetDeathItem();
    }
    if (plevitem)
    {
        BSSimpleList<ContainerObject*>* pList;
        Script* pScript;
        TESContainer tempcont;
        pBase = GetActorBase(false);
        plevitem->CalculateCurrentFormList(pBase->GetLevel(), 1, &tempcont);
        ContainerObject* pcont = tempcont.objectList.m_item;
        for (pList = &tempcont.objectList; pList; pList = pList->m_pkNext)
        {
            if (!pList->GetItem())
                break;
            if (pList->GetItem()->pObj && pList->GetItem()->pObj->IsBoundObject())
            {
                TESBoundObject* pItem = pList->GetItem()->pObj;
                if (pItem)
                {
                    TESForm*pObj = pcont->pObj;
                    TESScriptableForm* pScriptable = dynamic_cast<TESScriptableForm*>(pObj);
                    pScript = pScriptable ? pScriptable->GetFormScript() : 0;
                    if (pScript)
                    {
                        ExtraDataList* pExtra = 0;
                        for (UInt32 n = 0; n < (UInt32)pcont->i_count; n++)
                        {
                            pExtra = new ExtraDataList;
                            pExtra->SetCount(1);
                            if (pExtra && !pExtra->GetScript())
                            {
                                pExtra->SetScript(pScript);
                                pExtra->SetScriptLocals(pExtra->GetScript()->CloneLocals());
                            }
                        }
                        AddObjecttoContainer(pItem, pExtra, 1);
                    }
                    else
                        AddObjecttoContainer(pItem, 0, pcont->i_count);
                }
            }
        }
    }
    InventoryChanges* pinventory = m_Extra.GetContainerChanges();
    if (pinventory)
        pinventory->InitScripts();
}
```
```cpp
// src/TESShared/TESLeveledList.cpp:242-271 (TESLeveledList::CalculateCurrentFormList)
    if (GetMultCalc())
    {
        for (int i = 0; i < asCount; i++)
        {
            TESForm* pcalcform = 0;
            UInt16 icalccount = 0;
            CalculateCurrentForm(icalclevel, pcalcform, icalccount, false);
            if (!pcalcform || !icalccount)
                continue;
            if (TESLeveledList* plev = dynamic_cast<TESLeveledList*>(pcalcform))
                plev->CalculateCurrentFormList(asLevel, icalccount, &tempcont);
            else if (TESBoundObject* pcalcobj = dynamic_cast<TESBoundObject*>(pcalcform))
                tempcont.AddObject(pcalcobj, icalccount, false);
        }
    }
    else
    {
        TESForm* pcalcform = 0;
        UInt16 icalccount = 0;
        CalculateCurrentForm(icalclevel, pcalcform, icalccount, false);
        if (pcalcform && icalccount)
        {
            if (TESLeveledList* plev = dynamic_cast<TESLeveledList*>(pcalcform))
                plev->CalculateCurrentFormList(asLevel, icalccount, &tempcont);
            else if (TESBoundObject* pcalcobj = dynamic_cast<TESBoundObject*>(pcalcform))
                tempcont.AddObject(pcalcobj, icalccount, false);
            tempcont.MultiplyContainerCounts(asCount);
        }
    }
    apOutCont->AddContainerContents(&tempcont);

// src/TESShared/TESContainer.cpp:354-362
void TESContainer::MultiplyContainerCounts(SInt32 aiMult)
{
    for (BSSimpleList<ContainerObject*>* plist = &objectList; plist; plist = plist->m_pkNext)
    {
        ContainerObject* pcont = plist->m_item;
        if (pcont)
            pcont->i_count *= aiMult;
    }
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code called on every non-essential actor kill (`Actor.cpp:14367`).
- **`FP-004`:** `CalculateCurrentFormList` (`TESLeveledList.cpp:222`) has no overflow guard on `MultiplyContainerCounts` and routinely populates multi-item `tempcont.objectList` when `GetMultCalc()` is set (producing multiple distinct items on death).
- **`FP-005`:** Not an exit-only leak—fires per actor death mid-session, corrupts wrong-item `ExtraScript` attachment, drops items, and spins/OOMs on signed-overflow counts.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` + minimal `.esp` defining an NPC/creature whose `INAM` death item is a nested `LVLI` (`sCount = 50000` -> inner `LVLI` with `sCount = 50000` of a scripted item, or a `GetMultCalc()` `LVLI` returning a scripted item + unscripted item).
- **Steps:** Spawn the test actor (`player.placeatme <test_actor> 1`) and execute `kill`.
- **Oracle:** (1) On negative-overflow scripted death item: immediate hang + unbounded memory spike inside `Actor::AddDeathItems` (`Actor.cpp:9406-9414`) until OOM crash; (2) on multi-item `GetMultCalc` death list: inspect corpse inventory / `.ess` save to confirm item #1 receives item #0's `ExtraScript` and count, and only 1 copy of item #0 is added despite `i_count > 1`.

---
