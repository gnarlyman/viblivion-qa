## EVIDENCE_PACKET: PKT-au1b1-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-01`
- **Merged Stage-1 Leads:** `["AU-1B-1-L01"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:1357-1465` (`InventoryChanges::InitScripts`)
- **Impact Class:** `INFINITE_LOOP_HANG` (OOM / ~4.29B allocation spin)
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#155)` *(Verified against `pr_diff_AU-1B-1.txt`: PR `#155` directly fixes BOTH Pass 1 `1357`/`1389` and Pass 2 `1428`/`1453` via `BoundedScriptInitCount` clamping to `0x7FFF` and changing both `for (UInt32 i = tmpcount; i; i--)` loops to `for (SInt32 i = tmpcount; i > 0; i--)`. PR `#144` only edits `GetObjectCount:3475-3507`. Passed forward per policy so `#155` stays tracked if closed unmerged; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`InventoryChanges::InitScripts()` must create at most `max(0, targetCount - existingUnscriptedExtras)` new scripted `ExtraDataList` entries per scripted item. Instead, in both the base-container pass (`1357-1389`) and the `pListofChanges` pass (`1428-1453`), signed `SInt32 tmpcount` is decremented unconditionally for every unscripted `ExtraDataList*` in `pchange->pExtraObjectList` without clamping at zero, and is then converted to `UInt32 i` in `for (UInt32 i = tmpcount; i; i--)`. Whenever `pchange->pExtraObjectList` contains more unscripted `ExtraDataList*` entries than `abs(pcont->i_count)` or `abs(pchange->iNumber)`, `tmpcount` underflows negative, wraps to `0xFFFFFFFF` (`~4.29e9`), and spins allocating `ExtraDataList`, `ScriptLocals`, and temporary `TESObjectREFR` objects while executing `pScript->Run` until hang or OOM.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:1348-1468
void InventoryChanges::InitScripts()
{
    for (BSSimpleList<ContainerObject*>* pList = GetOriginalContainer()->GetObjectList();
         pList && !pList->IsEmpty(); pList = pList->m_pkNext)
    {
        ContainerObject* pcont = pList->m_item;
        TESBoundObject* pObj = pcont->pObj;
        TESScriptableForm* scriptable = dynamic_cast<TESScriptableForm*>((TESForm*)pObj);
        Script* pScript = scriptable ? scriptable->GetFormScript() : 0;
        SInt32 tmpcount = abs(pcont->i_count);
        if (!pScript || tmpcount <= 0)
            continue;
        ItemChange* pchange = GetObjectInList(pList->m_item->pObj, true, 0);
        if (!pchange || !pchange->GetScript())
        {
            bool badd = false;
            if (!pchange)
            {
                badd = true;
                pchange = new ItemChange(pcont->pObj, 0);
            }
            if (!pchange->pExtraObjectList)
                pchange->pExtraObjectList = new BSSimpleList<ExtraDataList*>;
            else
            {
                for (BSSimpleList<ExtraDataList*>* plist = pchange->pExtraObjectList; plist; plist = plist->m_pkNext)
                {
                    ExtraDataList* pextra = plist->m_item;
                    if (!pextra)
                        break;
                    if (pextra->GetScript())
                        continue;
                    pextra->SetScript(pScript);
                    pextra->SetScriptLocals(pextra->GetScript()->CloneLocals());
                    TESObjectREFR* pref = new TESObjectREFR;
                    pref->SetTemporary();
                    pScript->Run(pref, pextra->GetScriptLocals(), 0, false);
                    delete pref;
                    tmpcount--;
                }
            }
            for (UInt32 i = tmpcount; i; i--)
            {
                ExtraDataList* pextra = new ExtraDataList;
                pchange->pExtraObjectList->AddHead(pextra);
                pextra->SetCount(1);
                if (pextra && !pextra->GetScript())
                {
                    pextra->SetScript(pScript);
                    pextra->SetScriptLocals(pextra->GetScript()->CloneLocals());
                    TESObjectREFR* pref = new TESObjectREFR;
                    pref->SetTemporary();
                    pScript->Run(pref, pextra->GetScriptLocals(), 0, false);
                    delete pref;
                }
            }
            if (badd)
                AddChangeItem(pchange, true);
        }
        else
        {
            for (BSSimpleList<ExtraDataList*>* plist = pchange->pExtraObjectList; plist; plist = plist->m_pkNext)
            {
                ExtraDataList* pextra = plist->m_item;
                if (!pextra)
                    break;
                TESObjectREFR* pref = new TESObjectREFR;
                pref->SetTemporary();
                pScript->Run(pref, pextra->GetScriptLocals(), 0, false);
                delete pref;
            }
        }
    }
    for (BSSimpleList<ItemChange*>* pList = pListofChanges; pList; pList = pList->m_pkNext)
    {
        ItemChange* pchange = pList->m_item;
        if (!pchange)
            break;
        TESScriptableForm* scriptable = dynamic_cast<TESScriptableForm*>((TESForm*)pchange->GetContainerObject());
        Script* pScript = scriptable ? scriptable->GetFormScript() : 0;
        SInt32 tmpcount = abs(pchange->iNumber);
        if (!pScript || tmpcount <= 0)
            continue;
        if (!pchange->GetScript())
        {
            if (!pchange->pExtraObjectList)
                pchange->pExtraObjectList = new BSSimpleList<ExtraDataList*>;
            else
            {
                for (BSSimpleList<ExtraDataList*>* plist = pchange->pExtraObjectList; plist; plist = plist->m_pkNext)
                {
                    ExtraDataList* pextra = plist->m_item;
                    if (!pextra)
                        break;
                    if (pextra->GetScript())
                        continue;
                    pextra->SetScript(pScript);
                    pextra->SetScriptLocals(pextra->GetScript()->CloneLocals());
                    TESObjectREFR* pref = new TESObjectREFR;
                    pref->SetTemporary();
                    pScript->Run(pref, pextra->GetScriptLocals(), 0, false);
                    delete pref;
                    tmpcount--;
                }
            }
            for (UInt32 i = tmpcount; i; i--)
            {
                ExtraDataList* pextra = new ExtraDataList;
                pchange->pExtraObjectList->AddHead(pextra);
                pextra->SetCount(1);
                if (pextra && !pextra->GetScript())
                {
                    pextra->SetScript(pScript);
                    pextra->SetScriptLocals(pextra->GetScript()->CloneLocals());
                    TESObjectREFR* pref = new TESObjectREFR;
                    pref->SetTemporary();
                    pScript->Run(pref, pextra->GetScriptLocals(), 0, false);
                    delete pref;
                }
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink (Pass 1) | `InventoryChanges::InitScripts` (`InventoryChanges.cpp:1357,1386,1389`) | `NO` | `tmpcount = abs(pcont->i_count)`, `tmpcount--` unchecked, `for (UInt32 i = tmpcount; i; i--)` wraps negative `tmpcount` to `0xFFFFFFFF`. |
| Sink (Pass 2) | `InventoryChanges::InitScripts` (`InventoryChanges.cpp:1428,1450,1453`) | `NO` | `tmpcount = abs(pchange->iNumber)`, `tmpcount--` unchecked, `for (UInt32 i = tmpcount; i; i--)` wraps negative `tmpcount` to `0xFFFFFFFF`. |
| Caller | `InventoryChanges::CleanUpBadData` (`InventoryChanges.cpp:717,726,975`) | `NO` | Invoked unconditionally during `InventoryChanges::LoadGame()` (`2832`) whenever a scripted item has missing script extras. |
| Caller | `Actor` / `TESObjectREFR` / `TESDataHandler` (`Actor.cpp:9427`, `TESObjectREFR.cpp:2984,4187,4757,5303`, `TESDataHandler.cpp:1730,1745`) | `NO` | Runs on cell load, ref init, and `LoadGame` (`InitLoadGame`) on the main thread. |
| Open PR Fix | `new-coke/viblivion#155` (`pr_diff_AU-1B-1.txt`) | `YES` | Replaces `abs(...)` with `BoundedScriptInitCount` (clamped `0x7FFF`) and replaces both `UInt32 i` loops with `for (SInt32 i = tmpcount; i > 0; i--)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A container/NPC has a scripted `TESBoundObject` with `pcont->i_count == 1` (or `pchange->iNumber == 1`) and `pchange->pExtraObjectList` holding `>= 2` unscripted `ExtraDataList*` stacks (e.g., two distinct worn/damaged/stolen/health-modified stacks created by `AddItem`/`LoadGame`, or a mod newly attaching a script to an existing item present in a loaded save with multiple modified stacks).
- **T1:** `InventoryChanges::InitScripts()` executes on cell load or `LoadGame` (`TESObjectREFR.cpp:4757` or `CleanUpBadData`). `pchange->GetScript()` returns `0`.
- **T2:** `tmpcount` starts at `1`. The `for (plist = pchange->pExtraObjectList; ...)` loop attaches `pScript` to both unscripted nodes and executes `tmpcount--` twice (`InventoryChanges.cpp:1386` or `1450`), leaving `tmpcount == -1`.
- **T3:** Line `1389` (or `1453`) evaluates `for (UInt32 i = tmpcount; i; i--)`: `i` initializes to `0xFFFFFFFF` (`4,294,967,295`), entering a ~4.29B-iteration loop allocating `ExtraDataList`/`ScriptLocals`/`TESObjectREFR` and invoking `pScript->Run` until hang/OOM.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `CleanUpBadData` (`InventoryChanges.cpp:729,751`) uses signed `SInt32 iMissing = iDelta - pNode->CountItems(); for (; iMissing > 0; iMissing--)` (already safe against negative `iMissing`).
- **Sink Call-Site Siblings:** All 10 callers of `InitScripts()` across `Actor.cpp`, `TESDataHandler.cpp`, `TESObjectREFR.cpp`, and `InventoryChanges.cpp` reach both vulnerable loops.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1:** For Pass 1, normally `pchange` for a newly scripted item does not exist yet unless modified stacks exist without `EXTRA_SCRIPT`. However, if an actor/container has base count `1`, picks up additional copies with distinct `ExtraDataList` attributes (health/ownership/worn), or a plugin attaches a script to a previously unscripted item in an existing `.ess`, `pchange->pExtraObjectList` legitimately holds `>= 2` unscripted `ExtraDataList*` nodes (`> abs(pcont->i_count)` or `> abs(pchange->iNumber)` when `pchange->iNumber == 1` with `iBase > 0`).
- **PR status:** Upstream PR `#155` completely fixes both loops; this packet is passed forward strictly as `COVERED_BY_OPEN_PR(#155)` for backlog tracking until `#155` merges.

---
