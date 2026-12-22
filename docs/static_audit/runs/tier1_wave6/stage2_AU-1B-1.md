# Stage-2 Audit Results for `AU-1B-1` (`InventoryChanges.{h,cpp}` @ `81c0ecd`) — Part 1 of 3

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "au1b1",
  "audit_unit_id": "AU-1B-1",
  "killed_leads": [
    {
      "lead_id": "AU-1B-1-L03",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Loop invariant guarantees non-empty BSSimpleList after bounded RemoveHead",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/InventoryChanges.cpp:842-869,1087-1118 + src/TESShared/TESRace.cpp:1544-1553 (BSSimpleList::CountItems) + src/TESShared/BSSimpleList.inl:90-93,113-124 (IsEmpty/RemoveHead). Both passes enforce iTotal >= 1 (lines 843, 1087) and pNode->CountItems() >= 1 (lines 846, 1090) before while ((UInt32)iTotal < pNode->CountItems()). Since each RemoveHead() removes at most 1 non-null item, CountItems() >= iTotal >= 1 holds on loop exit, making pNode->IsEmpty() at lines 865 and 1114 mathematically unreachable; pNode is never deleted prior to lines 872 and 1121."
    },
    {
      "lead_id": "AU-1B-1-L12",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Whole-tree search confirms exactly 3 callers of InventoryChanges::RemoveAllObjectsWorn: (1) TESNPC::InitDefaultWorn (src/TESShared/TESNPC.cpp:2758-2765) and (2) TESCreature::InitDefaultWorn (src/TESShared/TESCreature.cpp:1125-1132) immediately zero SetCurrentAmmo/Shield/Torch/Weapon(0); (3) Script::SetLevelFunction (src/TESShared/TESScriptFunctions.cpp:8952-8960) runs RemoveDefaultLeveledItems (InventoryChanges.cpp:4199-4239, touches only pListofChanges) -> InitLeveledItems -> InitDefaultWorn, where IsCurrentWeaponBow() reads only a bool flag, RemoveWeapon() (TESObjectREFR.cpp:6799-6842) queries biped/InventoryChanges rather than BaseProcess::pWeapon->pExtraObjectList, and SetCurrentWeapon(0,0) (MiddleHighProcess.cpp:1020-1026) calls ItemChange::~ItemChange() (InventoryChanges.cpp:332-338) which only calls pExtraObjectList->RemoveAll() without dereferencing or deleting ExtraDataList* pointers."
    },
    {
      "lead_id": "AU-1B-1-L13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Flag-guarded post-loop path guarantees non-null member pointer",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/InventoryChanges.cpp:6267,6578,6628,6757,6766-6774. Reaching line 6772 (pitem->pExtraObjectList->RemoveAll()) requires iBase != 0 at line 6766 and iBase + pitem->iNumber == 0 at line 6770, which requires pitem != nullptr and bPartial == true. The sole assignment bPartial = true (line 6757) is strictly inside if (ainumber > 0 && pitem->pExtraObjectList && !pitem->pExtraObjectList->IsEmpty()) (line 6578), and no statement between lines 6578 and 6772 nulls or deletes pitem->pExtraObjectList (Remove() at line 6628 leaves the head BSSimpleList allocated)."
    },
    {
      "lead_id": "AU-1B-1-L15",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "Whole-tree search of var/audit_tree/src confirms InventoryChanges::RemoveItemByType (src/TESShared/InventoryChanges.cpp:3823) has exactly one caller: TESObjectREFR::RemoveItemType (src/TESShared/TESObjectREFR.cpp:1076, TESObjectREFR.h:659 virtual slot 41), which has zero callers anywhere in Oblivion64.exe. The infinite loop on iCount == 0 and unchecked HasContainer() in GetObjectbyType:3337 are real local defects but completely unreachable (dormant_shunt)."
    }
  ],
  "survived_packets": [
    "PKT-au1b1-01",
    "PKT-au1b1-02",
    "PKT-au1b1-03",
    "PKT-au1b1-04",
    "PKT-au1b1-05",
    "PKT-au1b1-06",
    "PKT-au1b1-07",
    "PKT-au1b1-08",
    "PKT-au1b1-09",
    "PKT-au1b1-10"
  ]
}
```

---

## Part 2: 7-Block Evidence Packets (`PKT-au1b1-01` .. `PKT-au1b1-04`)

---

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

## EVIDENCE_PACKET: PKT-au1b1-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-02`
- **Merged Stage-1 Leads:** `["AU-1B-1-L02"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2788-2812, 3027-3037, 3736-3752` (`InventoryChanges::SaveGame`, `ItemChange::GetSaveSize`, `InventoryChanges::GetSaveSize`)
- **Impact Class:** `SAVE_CORRUPTION` / `HEAP_STACK_OVERFLOW` (paired with `S-1`)
- **`pr_relation`:** `NONE` *(Direct `RIP-001` companion/downstream root cause of open Static Audit Candidate `S-1`; `S-1` documents `ExtraDataList`/`TESObjectREFR`/`TESSaveLoadGame` `UInt16` sizing and only notes `InventoryChanges.cpp:3748` as a ripple line, omitting `ItemChange::GetSaveSize` `UInt16` wrap at `3027-3037` and `InventoryChanges::SaveGame` `*pcount = (UInt16)icount` truncation at `2808`. PR `#144` and `#155` do not touch save/load.)*

### Block 2: Defect Claim & Violated Engine Invariant
Save-size estimation (`GetSaveSize`) must equal the exact byte count subsequently written by `SaveGame` so `TESSaveLoadGame::CreateBuffer(isize)` allocates a sufficient non-overflowing buffer and `.ess` record length headers match payload length, and serialized item-entry counts must match the number of written `ItemChange` records. Both `ItemChange::GetSaveSize()` (`3027-3037`) and `InventoryChanges::GetSaveSize()` (`3736-3752`) accumulate and return byte sizes in `UInt16`, wrapping modulo `65,536` whenever one item stack or one container's serialized inventory reaches `>= 65,536` bytes. Separately, `InventoryChanges::SaveGame()` (`2790-2808`) counts `ItemChange` entries in `UInt16 icount` and writes `*pcount = (UInt16)icount`, wrapping at `65,536` distinct item forms while writing all `icount` records into the stream, desynchronizing `InventoryChanges::LoadGame()` (`2818`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:3027-3037
UInt16 ItemChange::GetSaveSize()
{
    UInt16 isize = 0;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize = 6;
    isize += 0xC;
    for (BSSimpleList<ExtraDataList*>* plist = pExtraObjectList; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
        isize += plist->m_item->GetSaveSize(0x20, 0);
    LOG_SAVE_SIZE(isize, 0x58C, "..\\TES Shared\\InventoryChanges.cpp");
    return isize;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:3736-3752
UInt16 InventoryChanges::GetSaveSize()
{
    UInt16 isize = 0;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize = 6;
    isize += 2;
    for (BSSimpleList<ItemChange*>* plist = pListofChanges; plist; plist = plist->m_pkNext)
    {
        if (plist->IsEmpty())
            break;
        ItemChange* pchange = plist->m_item;
        if (pchange)
            isize += pchange->GetSaveSize();
    }
    LOG_SAVE_SIZE(isize, OBLIVION_SRC_LINE(0x2131, 0x2129, 0x2115), "..\\TES Shared\\InventoryChanges.cpp");
    return isize;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:2788-2834
void InventoryChanges::SaveGame()
{
    SAVE_BLOCK_BEGIN_LOG();
    UInt16 icount = 0;
    UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
    pSaveLoadGame->SaveGameData(&icount, 2);
    for (BSSimpleList<ItemChange*>* plist = pListofChanges; plist; plist = plist->m_pkNext)
    {
        if (plist->IsEmpty())
            break;
        ItemChange* pchange = plist->m_item;
        if (pchange)
        {
            pchange->SaveGame();
            ++icount;
        }
    }
#ifdef XENON  // saves are little-endian
    *pcount = SwapSaveUInt16((UInt16)icount);
#else
    *pcount = (UInt16)icount;
#endif
    SAVE_BLOCK_END(OBLIVION_SRC_LINE(0x214D, 0x2145, 0x2131), "..\\TES Shared\\InventoryChanges.cpp");
}

void InventoryChanges::LoadGame()
{
    LOAD_BLOCK_BEGIN_OUTER(OBLIVION_SRC_LINE(0x2154, 0x214C, 0x2138), "..\\TES Shared\\InventoryChanges.cpp");
    UInt16 icount;
    pSaveLoadGame->LoadGameData(&icount, 2);
    for (SInt32 i = 0; i < icount; i++)
    {
        ItemChange* pchange = new ItemChange;
        pchange->LoadGame();
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4578-4609
UInt16 TESObjectREFR::GetSaveSize(UInt32 aiFlags)
{
    UInt16 isize = TESForm::GetSaveSize(aiFlags);
    UInt16 base = isize;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize += 6;
    if (aiFlags & CHANGE_REFR_INVENTORY)
        {
            InventoryChanges* pinventory = m_Extra.GetContainerChanges();
            isize += pinventory->GetSaveSize();
        }
    if ((aiFlags & CHANGE_REFR_EXTRA_MASK) || IsActor())
        isize += this->m_Extra.GetSaveSize(aiFlags, this);
    ...
    return isize;
}

void TESObjectREFR::SaveGame(UInt32 aiFlags)
{
    TESForm::SaveGame(aiFlags);
    SAVE_BLOCK_BEGIN_LOG();
    if (aiFlags & CHANGE_REFR_INVENTORY)
        {
            InventoryChanges* pinventory = m_Extra.GetContainerChanges();
            pinventory->SaveGame();
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 | `ItemChange::GetSaveSize` (`InventoryChanges.cpp:3027-3037`) | `NO` | Accumulates `ExtraDataList::GetSaveSize(0x20, 0)` in `UInt16 isize`, wrapping at 64 KB even for a single item stack with many modified/scripted `ExtraDataList` entries. |
| Sink 2 | `InventoryChanges::GetSaveSize` (`InventoryChanges.cpp:3736-3752`) | `NO` | Accumulates `pchange->GetSaveSize()` in `UInt16 isize`, wrapping at 64 KB across all items in a container/actor. |
| Sink 3 | `InventoryChanges::SaveGame` (`InventoryChanges.cpp:2790-2808`) | `NO` | Increments `UInt16 icount` and stores `*pcount = (UInt16)icount`, wrapping mod 65,536 while writing every `ItemChange` into the buffer (`FP-008`: `pcount` does not dangle). |
| Caller | `TESObjectREFR::GetSaveSize` / `SaveGame` (`TESObjectREFR.cpp:4585,4607`) | `NO` | Propagates wrapped `UInt16` to `TESSaveLoadGame::CreateBuffer(isize)` (`S-1` heap buffer overflow). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player or a modded hoard container accumulates `N >= 65,536` bytes of serialized inventory data (e.g., ~5,000 damaged/enchanted weapons/armor or ~500 unstacked scripted items with `ScriptLocals`, even of a single `TESBoundObject` type).
- **T1:** On `save`, `TESObjectREFR::GetSaveSize` (`TESObjectREFR.cpp:4585`) calls `InventoryChanges::GetSaveSize()` (`3736`), which calls `ItemChange::GetSaveSize()` (`3027`).
- **T2:** `UInt16 isize` wraps modulo `65,536` inside `ItemChange::GetSaveSize()` and/or `InventoryChanges::GetSaveSize()` (e.g., `65,600` -> `64`).
- **T3:** `TESSaveLoadGame::CreateBuffer(64)` allocates an undersized 64-byte heap block, and `InventoryChanges::SaveGame()` writes all `65,600` bytes past the end of the allocation -> immediate heap buffer overflow (`0xC0000005` under `--guard-heap 1`) or corrupt `.ess` length header.
- **T4 (Entry-count wrap):** Independently, if a heavily modded container ever holds `>= 65,536` distinct `TESBoundObject*` entries in `pListofChanges`, `UInt16 icount` wraps at `InventoryChanges.cpp:2808`, causing `LoadGame()` (`2818`) to read `icount % 65536` entries and misalign subsequent `TESObjectREFR` extra-data reads.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Directly completes `S-1` (`ExtraDataList::GetSaveSize` at `ExtraDataList.cpp:485`, `TESObjectREFR::GetSaveSize` at `TESObjectREFR.cpp:4578`, `TESSaveLoadGame.cpp:1018,5873`). Widening `S-1` without also widening `ItemChange::GetSaveSize` and `InventoryChanges::GetSaveSize` leaves the 64 KB inventory wrap intact!
- **Sink Call-Site Siblings:** `ItemChange::SaveGame` (`3046-3056`) uses `SInt32 icount` (32-bit, safe) for `ExtraDataList` count, unlike `InventoryChanges::SaveGame` (`UInt16 icount`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Overlap with `S-1`:** Stage-3 Carbon should decide whether to merge the `ItemChange::GetSaveSize` + `InventoryChanges::GetSaveSize` `UInt16` wrap findings directly into `S-1`'s fix scope (expanding `S-1`'s file list) or mint a dedicated companion row for `InventoryChanges.cpp` (especially for the separate `UInt16 icount` on-disk entry count ceiling at `2808`).
- **Entry-count reachability (`2808`):** Reaching `65,536` distinct `TESBoundObject` forms in a single container requires large mod lists (vanilla `Oblivion.esm` has far fewer than 65,536 distinct `TESBoundObject` forms), whereas the `65,536`-byte `ItemChange::GetSaveSize` / `InventoryChanges::GetSaveSize` wrap is trivially reachable in pure vanilla Oblivion with a single base item form.

---

## EVIDENCE_PACKET: PKT-au1b1-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-03`
- **Merged Stage-1 Leads:** `["AU-1B-1-L04"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:5600-5622` (`InventoryChanges::RemoveWorn`)
- **Impact Class:** `UAF_CRASH` (dangling freed `ExtraDataList*` retained in `pchangeItem->pExtraObjectList`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RemoveWorn`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every `ExtraDataList*` deleted by `InventoryChanges::RemoveWorn()` must first be unlinked from `pchangeItem->pExtraObjectList`. At `InventoryChanges.cpp:5606-5618`, when an unequipped `pExtra` merges into a compatible stack `pCurrent` via `pCurrent->SetCount(pCurrent->GetCount() + (SInt16)aiNumber)` and `pCurrent->IsExtraListEmpty()` becomes `true` (because `ExtraDataList::SetCount(0)` or `SetCount(1)` removes `EXTRA_COUNT` from a count-only `ExtraDataList`), the `if` branch removes and deletes `pCurrent` and skips `else pchangeItem->pExtraObjectList->Remove(pExtra);`—yet line `5616` unconditionally executes `delete pExtra;`, leaving the freed `ExtraDataList*` linked inside `pchangeItem->pExtraObjectList`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:5595-5625
            pExtra->SetWorn(false, ableft);
            if (pExtra->ItemsInList() <= 1)
                pExtra->SetCount(0);
            if (!pExtra->IsExtraListEmpty())
            {
                BSSimpleList<ExtraDataList*>* pkItemExtraObjectFirst = pchangeItem->pExtraObjectList;
                while (pkItemExtraObjectFirst && pkItemExtraObjectFirst->m_item && bResult)
                {
                    ExtraDataList* pCurrent = pkItemExtraObjectFirst->m_item;
                    if (pExtra && !pExtra->CompareListForContainer(pCurrent) && pExtra != pCurrent)
                    {
                        pCurrent->SetCount(pCurrent->GetCount() + (SInt16)aiNumber);
                        if (pCurrent->IsExtraListEmpty())
                        {
                            pchangeItem->pExtraObjectList->Remove(pCurrent);
                            delete pCurrent;
                        }
                        else
                            pchangeItem->pExtraObjectList->Remove(pExtra);
                        delete pExtra;
                        pExtra = 0;
                        bResult = false;
                    }
                    else
                        pkItemExtraObjectFirst = pkItemExtraObjectFirst->m_pkNext;
                }
            }
            else
            {
                pchangeItem->pExtraObjectList->Remove(pExtra);
                delete pExtra;
                bResult = false;
            }
```

```cpp
// src/TESShared/ExtraDataList.cpp:395-417
bool ExtraDataList::CompareListForContainer(ExtraDataList* apCompare)
{
    BaseExtraList::ExtraCritSection.Enter("ExtraDataList::CompareListForContainer");
    for (BSExtraData* work = apCompare->pHead; work; work = work->GetNext())
    {
        if (work->GetExtraType() == EXTRA_SCRIPT || work->GetExtraType() == EXTRA_OWNERSHIP)
        {
            BaseExtraList::ExtraCritSection.Leave();
            return true;
        }
        if (work->GetExtraType() == EXTRA_COUNT)
            continue;
        UInt8 type = work->GetExtraType();
        BSExtraData* mine = GetExtraData(type);
        if (!mine || mine->Compare(work))
        {
            BaseExtraList::ExtraCritSection.Leave();
            return true;
        }
    }
    BaseExtraList::ExtraCritSection.Leave();
    return false;
    BaseExtraList::ExtraCritSection.Leave();
    return true;
}
```

```cpp
// src/TESShared/ExtraDataList.cpp:2709-2719
void ExtraDataList::SetCount(SInt16 aiCount)
{
    ExtraCount* pcount = (ExtraCount*)GetExtraData(EXTRA_COUNT);
    if (aiCount == 0 || aiCount == 1)
    {
        if (pcount)
            RemoveExtra(pcount, true);
    }
    else if (pcount)
        pcount->iCount = aiCount;
    else
        AddExtra(new ExtraCount(aiCount));
}
```

```cpp
// src/TESShared/ExtraDataList.h:203
    bool IsExtraListEmpty() { return !this->pHead; }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink | `InventoryChanges::RemoveWorn` (`InventoryChanges.cpp:5606-5618`) | `NO` | `if (pCurrent->IsExtraListEmpty())` skips `pchangeItem->pExtraObjectList->Remove(pExtra)` then unconditionally calls `delete pExtra`. |
| Helper | `ExtraDataList::CompareListForContainer` (`ExtraDataList.cpp:395-417`) | `NO` | Only walks `apCompare` (`pCurrent`) and skips `EXTRA_COUNT`, returning `false` ("equal") for any count-only `pCurrent` regardless of `pExtra`'s remaining extras (e.g., `EXTRA_COUNT`, `EXTRA_HEALTH`, `EXTRA_POISON`). |
| Helper | `ExtraDataList::SetCount` (`ExtraDataList.cpp:2709-2719`) | `NO` | Passing `aiCount == 0` or `aiCount == 1` deletes `EXTRA_COUNT`, making a count-only `pCurrent` satisfy `pCurrent->IsExtraListEmpty() == true`. |
| Callers | `Actor::UnEquipObject` (`Actor.cpp:11949`), `TESObjectREFR::RemoveWornItem` (`TESObjectREFR.cpp:1766`), `InventoryChanges::RemoveAllItems` (`2101,2232`) | `NO` | Pass `SInt32 aiNumber` (which `5608` narrows to `SInt16`), including arrow stack counts `>= 32768` (`(SInt16)65535 == -1`) or script-supplied `aiNumber`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player holds an arrow/stackable equippable `ItemChange` with two `ExtraDataList` nodes: (a) `pCurrent` containing only `EXTRA_COUNT(2)` (e.g., from a 2-arrow stack added via `AddItem`), and (b) `pExtra` containing `EXTRA_WORN` + `EXTRA_COUNT(65535)` (or `EXTRA_WORN` + `EXTRA_QUICK_KEY` + `EXTRA_COUNT`, with `aiNumber = 65535`, i.e., `player.additem 00017829 65535`).
- **T1:** Player unequips the stack (`Actor::UnEquipObject` -> `InventoryChanges::RemoveWorn` with `aiNumber = 65535`).
- **T2:** Line `5595` clears `EXTRA_WORN`. Because `pExtra` still holds `EXTRA_COUNT` (or `EXTRA_QUICK_KEY` / `EXTRA_HEALTH`, `ItemsInList() >= 2` or `pExtra->IsExtraListEmpty() == false`), execution enters line `5600`.
- **T3:** At line `5606`, `pExtra->CompareListForContainer(pCurrent)` skips `EXTRA_COUNT` on `pCurrent` and returns `false` ("compatible").
- **T4:** Line `5608` computes `pCurrent->GetCount() + (SInt16)aiNumber = 2 + (-1) = 1` and calls `pCurrent->SetCount(1)`. `ExtraDataList::SetCount(1)` deletes `EXTRA_COUNT`, leaving `pCurrent->pHead == nullptr`.
- **T5:** `pCurrent->IsExtraListEmpty()` (`5609`) is `true` -> lines `5611-5612` remove and delete `pCurrent`, skipping `else pchangeItem->pExtraObjectList->Remove(pExtra)`, and line `5616` executes `delete pExtra;`.
- **T6:** The freed `ExtraDataList* pExtra` remains linked in `pchangeItem->pExtraObjectList`. Opening inventory, saving (`ItemChange::GetSaveSize`/`SaveGame`), or calling `GetWorn` dereferences freed `pExtra` -> deterministic `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `InventoryChanges::AddItem` (`InventoryChanges.cpp:5426-5457`) uses the same `CompareListForContainer` + `SetCount` + `if (pCurrent->IsExtraListEmpty())` pattern, but there `pList` is NOT yet inserted into `pFoundItem->pExtraObjectList`, so deleting `pList` at line `5453` does not leave a dangling node. `RemoveWorn` uniquely already has `pExtra` linked inside `pchangeItem->pExtraObjectList`.
- **Sink Call-Site Siblings:** All 4 call sites (`Actor.cpp:11949`, `TESObjectREFR.cpp:1766`, `InventoryChanges.cpp:2101,2232`) flow through `RemoveWorn:5606-5618`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Reaching `pCurrent->IsExtraListEmpty()`:** Requires `pCurrent` to hold ONLY `EXTRA_COUNT` (which `AddItem` lines `5472-5480` legitimately creates when `ainumber > 1` on a new `ItemChange`, e.g., picking up a world stack of 2 arrows) AND `(SInt16)(pCurrent->GetCount() + (SInt16)aiNumber)` to equal `0` or `1` (requiring either `SInt16` wraparound via large arrow stack `65535`/`65536 - count`, or negative `aiNumber`, or `pCurrent` having `iCount = -1` from a leveled item). Also check whether `pExtra` can have `ItemsInList() > 1` after `SetWorn(false)` — yes, e.g. `EXTRA_COUNT` + `EXTRA_QUICK_KEY`, or `EXTRA_HEALTH` + `EXTRA_POISON`, or `EXTRA_COUNT` alone when `ItemsInList() == 1`? Wait: at lines `5596-5597`, `if (pExtra->ItemsInList() <= 1) pExtra->SetCount(0);` clears `EXTRA_COUNT` if it was the *only* remaining extra, so `pExtra` needs at least 2 remaining extras (e.g., `EXTRA_COUNT` + `EXTRA_QUICK_KEY` or `EXTRA_HEALTH` + `EXTRA_COUNT`) to stay non-empty at line `5600` — and because `CompareListForContainer(pCurrent)` only checks extras present on `pCurrent` (asymmetric!), `pExtra` having `EXTRA_QUICK_KEY` or `EXTRA_HEALTH` STILL matches count-only `pCurrent`!

---

## EVIDENCE_PACKET: PKT-au1b1-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-04`
- **Merged Stage-1 Leads:** `["AU-1B-1-L05"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2171-2189` (`InventoryChanges::RemoveAllItems`)
- **Impact Class:** `NULL_DEREF_CRASH` (plus secondary `UAF_CRASH` at line `2187`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RemoveAllItems`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `InventoryChanges::RemoveAllItems`, clearing `pextra = 0` when stripping ownership from an ownership-only (or ownership+count) `ExtraDataList` must guard subsequent `pextra->GetCount()` dereferences (just as the second loop does at line `2266`). In the first (base-container) loop (`2171-2184`), line `2177` assigns `pextra = 0;` and lines `2182-2183` immediately dereference `pextra->GetCount()` twice with no null check, causing a deterministic `0xC0000005` null dereference whenever `abRemoveOwnership == true` (`TESObjectCELL::SaveGameTest` via console `TestAllCells 5` / `tac 5`). Additionally, line `2187` reads `pitem->pExtraObjectList` after `RemoveItem` without re-fetching `pitem` via `GetObjectInList`, risking UAF if `RemoveItem` deleted `pitem`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:2158-2191 (Loop 1 — MISSING if (pextra) guard)
                    bool bRestart = false;
                    if (pitem->pExtraObjectList->CountItems() <= 1)
                        bDone = true;
                    else
                        bRestart = true;
                    TESForm* powner = GetTakeOwner(apRef);
                    if ((abStealing || abowner) && !TESContainer::IsGold(pObj) && !apRef->IsOwnerEvil(powner)
                        && pObj->GetFormType() != AMMO_ID)
                    {
                        if (!pextra->GetOwner())
                            pextra->SetOwnership(powner);
                    }
                    else if (abRemoveOwnership)
                    {
                        SInt32 iExtraItems = pextra->ItemsInList();
                        if (pextra->GetOwner() && ((pextra->GetCount() > 1 && iExtraItems <= 2) || iExtraItems <= 1))
                        {
                            pextra->RemoveOwnership();
                            pextra = 0;
                        }
                        else
                            pextra->RemoveOwnership();
                    }
                    inumberremove -= pextra->GetCount();
                    RemoveItem(apRef, pObj, abStealing, pextra->GetCount(), pextra, 0, apStolenContainer, 0, 0, 1, 0);
                    if (bDone)
                        break;
                    if (bRestart)
                        pList = pitem->pExtraObjectList;
                    else
                        pList = pList->m_pkNext;
```

```cpp
// src/TESShared/InventoryChanges.cpp:2255-2275 (Loop 2 — HAS if (pextra) AND re-fetches pitem)
                    else if (abRemoveOwnership)
                    {
                        SInt32 iExtraItems = pextra->ItemsInList();
                        if (pextra->GetOwner() && ((pextra->GetCount() > 1 && iExtraItems <= 2) || iExtraItems <= 1))
                        {
                            pextra->RemoveOwnership();
                            pextra = 0;
                        }
                        else
                            pextra->RemoveOwnership();
                    }
                    if (pextra)
                    {
                        inumberremove -= pextra->GetCount();
                        RemoveItem(apRef, pObj, abStealing, pextra->GetCount(), pextra, 0, apStolenContainer, 0, 0, 1, 0);
                    }
                    pListInv = pListofChanges;
                    pitem = GetObjectInList(pObj, true, 0);
                    if (!pitem)
                        break;
```

```cpp
// src/TESShared/TESObjectCELL.cpp:4317-4330 (Reachable caller passing abRemoveOwnership = 1)
void TESObjectCELL::SaveGameTest()
{
    CellRefLockEnter();
    for (BSSimpleList<TESObjectREFR*>* plist = &listReferences; plist; plist = plist->m_pkNext)
    {
        TESObjectREFR* pref = plist->m_item;
        if (!pref || pref == (TESObjectREFR*)pPlayer)
            continue;
        Actor* pactor = dynamic_cast<Actor*>(pref);
        InventoryChanges* pinventory = pref->GetExtra()->GetContainerChanges();
        if (pinventory)
            pinventory->RemoveAllItems(pref, (TESObjectREFR*)pPlayer, 0, 0, 1);
```

```cpp
// src/TESShared/TESSaveLoadGame.cpp:7291-7306
void TESSaveLoadGame::TestAllCells(UInt32 aiControl)
{
    char pfileName[260];
    if (aiControl != 4)
    {
        if (aiControl != 5)
            return;
        UInt32 uiCount = tes->GetExteriorBufferSize();
        if (tes->GetInterior())
            uiCount = 1;
        for (UInt32 i = 0; i < uiCount; i++)
        {
            TESObjectCELL* pcell = tes->GetInterior();
            if (pcell || (pcell = tes->GetExteriorBufferCellByIndex(i)) != 0)
                pcell->SaveGameTest();
        }
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:1806-1818
bool Script::TestAllCellsFunction(SCRIPT_FUNCTION_ARGS)
{
    SInt32 itestValue = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &itestValue))
        return false;
    if (!itestValue)
        itestValue = -1;
    tes->TestAllCells(itestValue, 0);
    bool bRunning = tes->bRunningCellTests || tes->CellTestRunning2();
    Interface::PrintLine("TestAllCells %s", bRunning ? "running" : "stopped");
    return true;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink | `InventoryChanges::RemoveAllItems` (`InventoryChanges.cpp:2171-2189`) | `NO` | Sets `pextra = 0` (`2177`) then dereferences `pextra->GetCount()` (`2182`, `2183`); also reads `pitem->pExtraObjectList` (`2187`) without `GetObjectInList`. |
| Caller (abRemoveOwnership=1) | `TESObjectCELL::SaveGameTest` (`TESObjectCELL.cpp:4328`) | `NO` | Passes `abRemoveOwnership = 1` for every non-player reference with `InventoryChanges` in the cell. |
| Entry Point | `Script::TestAllCellsFunction` (`TESScriptFunctions.cpp:1806,12097`) -> `TES::TestAllCells` (`TES.cpp:4312,4500`) -> `TESSaveLoadGame::TestAllCells(5)` (`TESSaveLoadGame.cpp:7305`) | `NO` | Directly invocable from in-game console via `TestAllCells 5` / `tac 5` (and `iHarnessCellTest=5` in `FpsUnlock.cpp:1478`). |
| Other Callers | `PlayerCharacter.cpp:8121`, `ContainerMenu.cpp:521,1052`, `TESScriptFunctions.cpp:4032` | `YES` (for null deref) | Pass `abRemoveOwnership = 0` (so cannot hit `2177`, though still hit `2187` if `RemoveItem` deletes `pitem`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Any container or NPC in a loaded cell has a base-container item (`pObj` in `GetOriginalContainer()->objectList`) whose `ItemChange` has an `ExtraDataList` containing only `EXTRA_OWNERSHIP` (or `EXTRA_OWNERSHIP` + `EXTRA_COUNT`, e.g., an item stolen from someone else and placed back into a container, or an owned stack transferred into an NPC/chest holding the same base item).
- **T1:** User runs console command `tac 5` (`TestAllCells 5`).
- **T2:** `TES::TestAllCells` -> `TESSaveLoadGame::TestAllCells(5)` -> `TESObjectCELL::SaveGameTest()` (`TESObjectCELL.cpp:4328`) calls `pinventory->RemoveAllItems(pref, pPlayer, 0, 0, 1)`.
- **T3:** In Loop 1 (`InventoryChanges.cpp:2171-2177`), `abRemoveOwnership` is `true`, `pextra->GetOwner()` is non-null, and `iExtraItems <= 1` (or `GetCount() > 1 && iExtraItems <= 2`). Line `2177` sets `pextra = 0`.
- **T4:** Line `2182` executes `inumberremove -= pextra->GetCount();` -> immediate deterministic `0xC0000005` null pointer dereference.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Loop 2 of `InventoryChanges::RemoveAllItems` (`2255-2275`) already fixes BOTH bugs (`if (pextra)` before `GetCount()`/`RemoveItem`, and `pitem = GetObjectInList(pObj, true, 0); if (!pitem) break;` before reading `pitem->pExtraObjectList`).
- **Sink Call-Site Siblings:** Only `TESObjectCELL::SaveGameTest` (`TESObjectCELL.cpp:4328`) passes `abRemoveOwnership = 1`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Debug-command surface:** The sole caller passing `abRemoveOwnership = 1` is `TestAllCells 5` (`tac 5`), a console/debug command (same reachability class as `S-49`/`G-175` `srp` and `S-51`/`G-174` `sdt`, which are accepted and promoted game bugs in `Oblivion64.exe`).
- **Secondary UAF at `2187`:** In Loop 1, `pObj` is in `GetOriginalContainer()`, so `iBase` is normally `> 0` and `RemoveItem` (`6813`) only deletes `pitem` if `pitem->pExtraObjectList->IsEmpty() && !pitem->iNumber` (which is false when `bRestart` is true because `CountItems() > 1`) OR if `RemoveItem` zeroed `iBase` at line `6235` (scripted non-worn base item with surplus count) and `pitem->iNumber` reached `0`. Thus the primary deterministic crash is the null deref at line `2182`.

---

# Stage-2 Audit Results for `AU-1B-1` — Part 2 of 3 (`PKT-au1b1-05` .. `PKT-au1b1-07`)

---

## EVIDENCE_PACKET: PKT-au1b1-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-05`
- **Merged Stage-1 Leads:** `["AU-1B-1-L06"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2344-2399` (`InventoryChanges::RunScripts`)
- **Impact Class:** `UAF_CRASH` (freed `ItemChange*` / `BSSimpleList` node UAF on equal-count mutation + re-entrant static `pTempRef` `ScriptLocals*` UAF)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RunScripts`; distinct from `S-2`, though re-entrancy triggers `S-2`'s `CopyList` aliasing on `pTempRef`. No duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`InventoryChanges::RunScripts()` walks `pListofChanges` (`pInvList`) and each item's `pExtraObjectList` (`pkFirst`) while invoking arbitrary synchronous item scripts via `script->Run(pTempRef, pextra->GetScriptLocals(), pOwner, 0)`. To detect container mutations during `script->Run`, it compares only the list lengths (`itempnumber == inumber` and `oldExtraCount == newExtraCount`). Any script that removes `pitem` (e.g., `RemoveMe` / `RemoveItem`) and adds another item (`AddItem`) within the same `script->Run` preserves `pListofChanges->ItemsInList()` (`itempnumber == inumber`), causing line `2381` (`pitem->pExtraObjectList->ItemsInList()`) to immediately dereference the freed `ItemChange* pitem` (and lines `2365`/`2358` to read `m_pkNext` from freed `BSSimpleList` nodes). Additionally, `pTempRef` is a single static `TESObjectREFR*` (`InventoryChanges.h:544`) whose `SetExtra(pextra)` aliases `pextra`'s live `ScriptLocals*` (`ExtraDataList::CopyList` -> `AddExtraCopy`); any synchronous re-entry into `RunScripts` calls `pTempRef->SetExtra(pextra2)` -> `RemoveAllCopyableExtra(true)` *before* the outer frame reaches `SetScriptLocals(0)` (`2382`), freeing the outer item's live `ScriptLocals*`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.h:541-545
    BSSimpleList<ItemChange*>* pListofChanges; // 00. Name src: OR PDB
private:
    TESObjectREFR* pRef;           // 04. Name src: OR PDB
    // Dummy reference the inventory item scripts run on.
    // GLOBAL PC1.2.1 0x00B34428 XB1.2.1 0x82AF12B4 PC1.2 0x00B34428 PC1.1 0x00AEF2B8 PC1.0 0x00AD8588 XB1.0 ?. Name src: OR PDB
    static TESObjectREFR* pTempRef;
```

```cpp
// src/TESShared/InventoryChanges.cpp:2344-2399
bool InventoryChanges::RunScripts(TESObjectREFR* pOwner)
{
    if (!pOwner)
        return false;
    TESObjectCELL* pCell = pOwner->GetParentCell();
    BSSimpleList<ItemChange*>* pInvList = pListofChanges;
    int itempnumber = this->pListofChanges->ItemsInList();
    int inumber = pListofChanges->ItemsInList();
    if (!pCell)
        return false;
    bool bInvalidateCellList = false;
    pTempRef->SetParentCell(pCell);
    pTempRef->SetLocationOnReference(pOwner->GetData()->Location);
    for (; pInvList; pInvList = pInvList->m_pkNext)
    {
        ItemChange* pitem = pInvList->m_item;
        if (!pitem)
            break;
        BSSimpleList<ExtraDataList*>* pkFirst = pitem->pExtraObjectList;
        UInt32 oldExtraCount = pitem->pExtraObjectList->ItemsInList();
        UInt32 newExtraCount = 0;
        for (; pkFirst; pkFirst = pkFirst->m_pkNext)
        {
            ExtraDataList* pextra = pkFirst->m_item;
            if (!pextra)
                break;
            Script* script = pextra->GetScript();
            if (!script || !script->GetInitialized())
                continue;
            if (script->GetFormType() == SCPT_ID)
            {
                pTempRef->SetExtra(pextra);
                pTempRef->SetObjectReference(pitem->GetContainerObject());
                if (script->Run(pTempRef, pextra->GetScriptLocals(), pOwner, 0))
                    bInvalidateCellList = true;
                inumber = pListofChanges->ItemsInList();
                if (itempnumber == inumber)
                    newExtraCount = pitem->pExtraObjectList->ItemsInList();
                pTempRef->GetExtra()->SetScriptLocals(0);
                pTempRef->GetExtra()->RemoveAllCopyableExtra(1);
            }
            if (newExtraCount != oldExtraCount)
                break;
            if (itempnumber != inumber)
                break;
        }
        if (itempnumber != inumber)
        {
            pInvList = pListofChanges;
            itempnumber = pInvList->ItemsInList();
            inumber = itempnumber;
        }
    }
    pTempRef->SetParentCell(0);
    pTempRef->SetObjectReference(0);
    return bInvalidateCellList;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:6810-6823 (RemoveItem frees ItemChange* pitem)
    pitem = GetObjectInList(apObject, true, 0);
    if (pitem)
    {
        if (!bdonotdelete && !plevelextra
            && ((!pitem->iNumber && !iBase)
                || (pitem->pExtraObjectList && pitem->pExtraObjectList->IsEmpty() && !pitem->iNumber)))
        {
            Tile* pstat = (Tile*)Tile::GetMenuByClass(Interface::eContainerMenu);
            ContainerMenu* pmenu = pstat ? (ContainerMenu*)pstat->GetMenu() : 0;
            if (!pmenu || !pmenu->bIsBarter)
                pitem->DeleteAllExtra();
            pListofChanges->Remove(pitem);
            delete pitem;
        }
```

```cpp
// src/TESShared/TESObjectREFR.cpp:938-941 & src/TESShared/ExtraDataList.cpp:1442-1452
void TESObjectREFR::SetExtra(ExtraDataList* pextra)
{
    m_Extra.CopyList(pextra);
}

void ExtraDataList::CopyList(ExtraDataList* apCopy)
{
    RemoveAllCopyableExtra(true);
    BaseExtraList::ExtraCritSection.Enter("ExtraDataList::CopyList");
    if (apCopy)
    {
        for (BSExtraData* pwork = apCopy->pHead; pwork; pwork = pwork->GetNext())
            AddExtraCopy(pwork);
    }
    BaseExtraList::ExtraCritSection.Leave();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 (Iterator/Item UAF) | `InventoryChanges::RunScripts` (`InventoryChanges.cpp:2358,2365,2376-2381`) | `NO` | Length check `itempnumber == inumber` fails whenever `script->Run` both removes `pitem` and adds another item (`delete pitem` at `6822`), causing immediate UAF read `pitem->pExtraObjectList` at `2381`. |
| Sink 2 (Re-entrant `pTempRef`) | `InventoryChanges::RunScripts` (`InventoryChanges.cpp:2374-2383`) + `ExtraDataList::CopyList` (`ExtraDataList.cpp:1444`) | `NO` | Single static `pTempRef` has no re-entrancy guard; inner `SetExtra` runs `RemoveAllCopyableExtra(true)` before outer `SetScriptLocals(0)`, freeing outer `ExtraScript`'s aliased `ScriptLocals*`. |
| Callers (Main Thread) | `TESObjectREFR::RunScripts` (`TESObjectREFR.cpp:1282`) <- `TESObjectCELL::RunScripts` (`TESObjectCELL.cpp:788`) <- `TES::RunScripts` (`TES.cpp:3571`) <- `Main` (`Main.cpp:2927`); `TESDataHandler::CreateBarterContainer` (`TESDataHandler.cpp:2942`) | `NO` | Runs every frame tick on every loaded container/actor (including player) and synchronously on barter container creation. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player (or any loaded actor/container) holds a scripted item `ItemA` (`iBase == 0`, `iNumber == 1`) whose `GameMode` script swaps itself for another item (standard Oblivion token/quest/consumable script pattern: `player.AddItem ItemB 1` + `RemoveMe` or `player.RemoveItem ItemA 1`, where `ItemB` is not yet in `pListofChanges`).
- **T1:** On the main frame tick, `Main.cpp:2927` -> `TES::RunScripts` -> `TESObjectCELL::RunScripts` -> `TESObjectREFR::RunScripts` (`TESObjectREFR.cpp:1282`) -> `InventoryChanges::RunScripts(pPlayer)`.
- **T2:** `itempnumber` is recorded as `N` (`2350`). Loop enters `pitem = ItemA` (`2360`) and invokes `script->Run(pTempRef, ...)` (`2376`).
- **T3:** Inside `script->Run`, `AddItem ItemB 1` increases `pListofChanges` length to `N + 1`, and `RemoveItem ItemA 1` hits `InventoryChanges.cpp:6821-6822`, unlinking `ItemA` and executing `delete pitem;` (bringing `pListofChanges` length back to `N`).
- **T4:** `script->Run` returns to `InventoryChanges.cpp:2379`. `inumber = pListofChanges->ItemsInList()` evaluates to `N == itempnumber`.
- **T5:** Line `2380-2381` evaluates `if (itempnumber == inumber)` (TRUE!) and executes `pitem->pExtraObjectList->ItemsInList()`, dereferencing freed `ItemChange* pitem` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **T6 (Re-entrancy variant):** If an item script synchronously invokes a command that runs another `RunScripts` (e.g., `ShowBarterMenu` -> `CreateBarterContainer` -> `pChanges->RunScripts(pmerchant)` at `TESDataHandler.cpp:2942`), the inner `pTempRef->SetExtra(pextra2)` executes `RemoveAllCopyableExtra(true)` (`ExtraDataList.cpp:1444`), deleting the outer item's `ExtraScript` and its aliased `ScriptLocals*` before the outer frame reaches `SetScriptLocals(0)` (`2382`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESObjectCELL::RunScripts` (`TESObjectCELL.cpp:788`) handles cell reference list invalidation via the `bInvalidateCellList` boolean return, but `InventoryChanges::RunScripts` lacks any generation counter or pointer-survival re-validation for `pInvList`, `pitem`, or `pkFirst`.
- **Sink Call-Site Siblings:** Both `TESObjectREFR.cpp:1282` and `TESDataHandler.cpp:2942` call `InventoryChanges::RunScripts` and share the same static `InventoryChanges::pTempRef`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Explicitly Excluded Stage-1 Sub-Claim (`FP-011`):** Stage-1 also flagged line `2363` (`pitem->pExtraObjectList->ItemsInList()`) for lacking a null check on `pitem->pExtraObjectList`. Stage-2 verified `BSSimpleList<T>::ItemsInList()` (`BSSimpleList.inl:129-139`) is a non-virtual inline method whose body is `for (const BSSimpleList<T>* node = this; node; node = node->m_pkNext)`. On MSVC x64 (`Oblivion64.exe`), calling it on `nullptr` tests `node` without dereferencing `this` and returns `0` cleanly (same MSVC behavior as `FP-011` / `S-11`, though latent C++ UB on Clang/GCC). Do **not** cite line `2363` null deref as a Windows x64 crash.
- **Re-entrancy check:** Stage-3 should verify whether `ShowBarterMenu` or other script commands invoke `CreateBarterContainer` synchronously inside `script->Run` vs deferred to menu tick; however, **Sink 1 (`AddItem` + `RemoveMe`/`RemoveItem` keeping `itempnumber == inumber` -> freed `pitem->pExtraObjectList` UAF at line `2381`)** is 100% synchronous, requires zero re-entrancy, and faults deterministically on the first frame tick under `--guard-heap 1`.

---

## EVIDENCE_PACKET: PKT-au1b1-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-06`
- **Merged Stage-1 Leads:** `["AU-1B-1-L07"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:764-812` (`InventoryChanges::CleanUpBadData`)
- **Impact Class:** `UAF_CRASH` (`LoadGame` deterministic UAF on freed `BSSimpleList<ExtraDataList*>` node)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `CleanUpBadData`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Iterating a `BSSimpleList<ExtraDataList*>` must not continue advancing a node iterator after calling `RemoveAll()`, which frees all chained `m_pkNext` nodes. Inside `InventoryChanges::CleanUpBadData()` (called unconditionally on every `InventoryChanges::LoadGame()` at line `2832`), the enchanted-ammo merge loop (`789-810`) pre-fetches `pNode = pNode->m_pkNext` (`794`) and then executes `pInventoryItem->pExtraObjectList->RemoveAll()` (`808`), deleting `pNode` and all remaining tail nodes while continuing the `for` loop to read `pNode->m_item` (`791`) from freed memory. Compounding this, lines `766-775` (for `pThis->pRef == pPlayer`) assign the local `pWorn` variable inside the ownership-stripping loop and **never reset `pWorn = 0`** before line `789`, so on `pPlayer` even **2** `ExtraDataList*` nodes trigger `RemoveAll()` on iteration 1 and fault on iteration 2 (on NPCs, `>= 3` nodes fault on iteration 3).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:762-814
            if (pObj->GetFormType() == AMMO_ID)
            {
                ExtraDataList* pWorn = 0;
                if (pThis->pRef == pPlayer)
                {
                    for (BSSimpleList<ExtraDataList*>* pNode = pInventoryItem->pExtraObjectList; pNode;)
                    {
                        if (!pNode->m_item)
                            break;
                        pWorn = pNode->m_item;
                        pNode = pNode->m_pkNext;
                        pWorn->RemoveOwnership();
                    }
                }
                if (pInventoryItem->GetWorn(false) && !pInventoryItem->IsEnChanted())
                {
                    if (pInventoryItem->iNumber > 0 && pInventoryItem->iNumber >= pList->m_item->i_count)
                        pInventoryItem->iNumber = 0;
                }
                else if (pInventoryItem->GetWorn(false) && pInventoryItem->IsEnChanted())
                {
                    if (pInventoryItem->iNumber < 0)
                        pInventoryItem->SetWorn(false, false, true);
                    if (pInventoryItem->GetAmountNonDefaultExtra() > 1)
                    {
                        for (BSSimpleList<ExtraDataList*>* pNode = pInventoryItem->pExtraObjectList; pNode;)
                        {
                            ExtraDataList* pExtraList = pNode->m_item;
                            if (!pExtraList)
                                break;
                            pNode = pNode->m_pkNext;
                            if (pExtraList->GetWorn(false))
                            {
                                if (!pWorn)
                                {
                                    pWorn = pExtraList;
                                    continue;
                                }
                            }
                            else if (!pWorn)
                                continue;
                            pWorn->RemoveAll(true);
                            pWorn->DuplicateExtraListForContainer(pExtraList);
                            pWorn->SetWorn(true, false);
                            pInventoryItem->pExtraObjectList->RemoveAll();
                            pInventoryItem->pExtraObjectList->AddHead(pWorn);
                        }
                    }
                    if (pInventoryItem->iNumber < pInventoryItem->GetExtraTotalCount())
                        pInventoryItem->iNumber = pInventoryItem->GetExtraTotalCount();
                }
```

```cpp
// src/TESShared/BSSimpleList.inl:73-83
template <class T> BSSIMPLELIST_REMOVEALL_INLINE
void BSSimpleList<T>::RemoveAll()
{
    while (m_pkNext)
    {
        BSSimpleList<T>* pkSave = m_pkNext->m_pkNext;
        delete m_pkNext;
        m_pkNext = pkSave;
    }
    m_item = 0;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:2815-2834 (Unconditional LoadGame caller)
void InventoryChanges::LoadGame()
{
    LOAD_BLOCK_BEGIN_OUTER(OBLIVION_SRC_LINE(0x2154, 0x214C, 0x2138), "..\\TES Shared\\InventoryChanges.cpp");
    UInt16 icount;
    pSaveLoadGame->LoadGameData(&icount, 2);
    for (SInt32 i = 0; i < icount; i++)
    {
        ItemChange* pchange = new ItemChange;
        pchange->LoadGame();
        if (pchange->pContainerObj)
            pListofChanges->AddHead(pchange);
        else
        {
            pchange->DeleteAllExtra();
            delete pchange;
        }
    }
    CleanUpBadData();
    LOAD_BLOCK_END(OBLIVION_SRC_LINE(0x2167, 0x215F, 0x214B), "..\\TES Shared\\InventoryChanges.cpp");
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink (UAF) | `InventoryChanges::CleanUpBadData` (`InventoryChanges.cpp:789-810`) | `NO` | Calls `pInventoryItem->pExtraObjectList->RemoveAll()` (`808`) after advancing `pNode = pNode->m_pkNext` (`794`), freeing `pNode`, then reads `pNode->m_item` (`791`) on next iteration. |
| Compounding Bug | `InventoryChanges::CleanUpBadData` (`InventoryChanges.cpp:766-775`) | `NO` | Reuses `pWorn` without resetting it to `0` after the `pPlayer` ownership-strip loop, so `pWorn` enters `789` already non-null (triggering `RemoveAll()` on iteration 1 with only 2 extra lists!). |
| Alloc/Free | `BSSimpleList<T>::RemoveAll` (`BSSimpleList.inl:73-83`) | `NO` | Deletes every node in `m_pkNext` chain (`delete m_pkNext`). |
| Caller | `InventoryChanges::LoadGame` (`InventoryChanges.cpp:2832`) | `NO` | Invoked unconditionally for every loaded actor/container with `CHANGE_REFR_INVENTORY` during `LoadGame`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC (e.g., archer/guard/bandit whose base `TESNPC` container includes an enchanted arrow `AMMO_ID`, or a modded player base container with enchanted ammo) has that ammo equipped (`GetWorn(false) == true`, `IsEnChanted() == true`) with `>= 3` non-default `ExtraDataList*` nodes (`[N0(worn), N1, N2]`, e.g., worn + quick-keyed/owned/leveled stacks; or on `pPlayer`, just `2` nodes `[N0, N1]`!).
- **T1:** Game saves and loads that `.ess` (`InventoryChanges::LoadGame` -> `CleanUpBadData()` at `InventoryChanges.cpp:2832`).
- **T2 (NPC path, 3 nodes `[N0, N1, N2]`):**
  - Iter 1 (`pNode = N0`): advances `pNode = N1`; `pExtraList->GetWorn(false)` is true -> sets `pWorn = E0`, `continue`.
  - Iter 2 (`pNode = N1`): advances `pNode = N2` (heap-allocated node); `pWorn` is non-null -> executes `pInventoryItem->pExtraObjectList->RemoveAll()` (`808`), calling `delete N1` and **`delete N2`**!
  - Iter 3 (`pNode = N2`, FREED!): `pNode != nullptr` -> line `791` reads `pNode->m_item` -> **immediate `0xC0000005` UAF under `--guard-heap 1`**!
- **T2' (Player path, only 2 nodes `[N0, N1]`):** Lines `766-775` leave `pWorn = E1` (non-null!). Iter 1 (`pNode = N0`) advances `pNode = N1`, falls through directly to `808` `RemoveAll()` (calling `delete N1`), and Iter 2 reads freed `N1->m_item` at line `791` -> **immediate `0xC0000005` UAF**! (Bonus: `pExtraList` objects other than `pWorn` are also leaked when `RemoveAll()` drops them.)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Note that `ItemChange::IsEnChanted()` (`InventoryChanges.h:103`) actually tests `HasLeveledItem()` (as noted in header comment!), meaning ANY worn base-container `AMMO_ID` carrying `EXTRA_LEVELITEM` (standard on vanilla leveled archer NPCs!) enters `else if (pInventoryItem->GetWorn(false) && pInventoryItem->IsEnChanted())` at line `781`!
- **Sink Call-Site Siblings:** `CleanUpBadData()` Pass 2 (`910-1140`) does not duplicate this `RemoveAll()`-mid-loop pattern.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Precondition check (`IsEnChanted()` and `GetAmountNonDefaultExtra() > 1`):** Requires an `AMMO_ID` item present in the actor's base `TESContainer` (`GetOriginalContainer()->GetObjectList()`) that is currently worn (`GetWorn(false)`), satisfies `IsEnChanted()` (which in `InventoryChanges.h:103` checks `HasLeveledItem()` — common on leveled archers/guards), and has `GetAmountNonDefaultExtra() > 1` (at least 2 non-default `ExtraDataList` stacks on `pPlayer`, or 3 on an NPC, e.g., worn leveled ammo + a stolen or separately-owned/leveled stack of the same arrow type in `.ess`). Once those 2–3 stacks exist in the save, the UAF on `LoadGame` is 100% deterministic.

---

## EVIDENCE_PACKET: PKT-au1b1-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-07`
- **Merged Stage-1 Leads:** `["AU-1B-1-L08"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:2472-2599, 4701-4773`; `src/TESShared/TESDataHandler.cpp:422-426, 728-731, 2927-2950, 4295-4345` (`InventoryChanges::CreateCopyofList`, `InventoryChanges::ClearAllChangeItems`, `TESDataHandler::pBarterContainer`)
- **Impact Class:** `UAF_CRASH` (double-free / UAF of aliased `ExtraDataList*` and dangling raw `TESObjectREFR*` in `ExtraOriginalReference`, plus `SetCount(0)` quantity corruption)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches barter container copying/clearing; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::pBarterContainer` must not alias raw owning `ExtraDataList*` pointers from live merchant/chest inventories or retain unscrubbed raw `TESObjectREFR*` pointers (`ExtraOriginalReference`) across reference deletion, container transfers, or process/data teardown. In `InventoryChanges::CreateCopyofList` (`2472-2483`, `2512-2520`, `2571-2572`), raw `ExtraDataList*` nodes from the merchant actor/chest are appended directly into `pBarterContainer` (without cloning) and mutated in-place with raw `ExtraOriginalReference(apRef)`. Four distinct invariant violations follow: (1) `TESDataHandler::~TESDataHandler()` (`TESDataHandler.cpp:730`) calls raw `delete pBarterContainer` -> `InventoryChanges::~InventoryChanges()` (`556`) -> `pitem->DeleteAllExtra()`, unconditionally deleting aliased `ExtraDataList*` pointers still owned by merchant inventories (or already freed during teardown); (2) `ClearAllChangeItems()` (`4724-4757`) only checks whether an aliased `pextra` still lives in `pref` or `pPlayer`, freeing it if moved to a third container (UAF/double-free); (3) neither `~TESObjectREFR`, cell eviction (`pcb`), nor `LoadGame`/`Revert` clears `pBarterContainer` or scrubs `ExtraOriginalReference`, so deleting/evicting a merchant/chest/loose shop item while `pBarterContainer` is populated leaves a dangling `TESObjectREFR* pref` dereferenced by `ClearAllChangeItems` (`4716`: `pref->HasContainer()`) and `RemoveItemBarterContainer` (`TESDataHandler.cpp:4302`); (4) `CreateCopyofList:2585` calls `pNewExtra->SetCount(preturnitem->iNumber)` while `preturnitem->iNumber` is still `0` (assigned at `2589`), corrupting barter stack counts to `1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:2470-2483 & 2510-2595 (Raw ExtraDataList* aliasing + raw apRef + SetCount(0))
        if (pitem && pitem->GetScript())
        {
            BSSimpleList<ExtraDataList*>* plist = pitem->pExtraObjectList;
            while (plist && plist->m_item)
            {
                plist->m_item->SetOriginalReferenceExtra(apRef);
                preturnitem->pExtraObjectList->Append(plist->m_item);
                plist = plist->m_pkNext;
            }
            apCopy->AddChangeItem(preturnitem, true);
            continue;
        }
        ...
        if (pitem->GetExtraTotalCount())
        {
            SInt32 inumb = 0;
            BSSimpleList<ExtraDataList*>* plist = pitem->pExtraObjectList;
            while (plist && plist->m_item)
            {
                ExtraDataList* pNewExtra = plist->m_item;
                pNewExtra->SetOriginalReferenceExtra(apRef);
                preturnitem->pExtraObjectList->AddHead(pNewExtra);
                inumb += pNewExtra->GetCount();
                plist = plist->m_pkNext;
            }
            ...
        }
        else
        {
            ...
            if (pcurextra)
            {
                if (!preturnitem->pExtraObjectList)
                    preturnitem->pExtraObjectList = new BSSimpleList<ExtraDataList*>;
                pcurextra->SetOriginalReferenceExtra(apRef);
                preturnitem->pExtraObjectList->AddHead(pcurextra);
                if (!preturnitem->GetWorn(false) && inumb < pitem->iNumber)
                {
                    ExtraDataList* pNewExtra = new ExtraDataList;
                    pNewExtra->SetOriginalReferenceExtra(apRef);
                    pNewExtra->SetCount((UInt16)pitem->iNumber - (UInt16)inumb);
                    preturnitem->pExtraObjectList->AddHead(pNewExtra);
                }
            }
            else
            {
                ExtraDataList* pNewExtra = new ExtraDataList;
                pNewExtra->SetOriginalReferenceExtra(apRef);
                pNewExtra->SetCount(preturnitem->iNumber);
                preturnitem->pExtraObjectList->AddHead(pNewExtra);
            }
            preturnitem->pContainerObj = pitem->pContainerObj;
            preturnitem->iNumber = pitem->iNumber;
```

```cpp
// src/TESShared/InventoryChanges.cpp:4701-4771 (ClearAllChangeItems)
void InventoryChanges::ClearAllChangeItems()
{
    BSSimpleList<ItemChange*>* pkFirst = pListofChanges;
    ItemChange* pitem;
    while (pkFirst && (pitem = pkFirst->m_item) != 0)
    {
        while (pitem->pExtraObjectList && pitem->pExtraObjectList->GetItem())
        {
            ExtraDataList* pextra = pitem->pExtraObjectList->GetItem();
            pitem->pExtraObjectList->RemoveHead();
            if (!pextra)
                continue;
            TESObjectREFR* pref = pextra->GetOriginalReference();
            if (!pref)
                continue;
            if (pref->HasContainer())
            {
                pextra->RemoveOriginalReferenceExtra();
                if (pextra->ItemsInList() < 2 && pextra->GetCount())
                    pextra->RemoveCount();
                pitem->pExtraObjectList->Remove(pextra);
                InventoryChanges* pchangeref = pref->GetExtra()->GetContainerChanges();
                bool bdelete = true;
                if (pchangeref)
                {
                    ItemChange* pChange = pchangeref->GetObjectInList(pitem->pContainerObj, true, 0);
                    if (pChange && pChange->pExtraObjectList)
                    {
                        BSSimpleList<ExtraDataList*>* ptempObj = pChange->pExtraObjectList;
                        do
                        {
                            if (!ptempObj->m_item || !bdelete)
                                break;
                            if (ptempObj->m_item == pextra)
                                bdelete = false;
                            else
                                ptempObj = ptempObj->m_pkNext;
                        } while (ptempObj);
                    }
                }
                pchangeref = pPlayer->GetExtra()->GetContainerChanges();
                if (pchangeref)
                {
                    ItemChange* pChange = pchangeref->GetObjectInList(pitem->pContainerObj, true, 0);
                    if (pChange && pChange->pExtraObjectList)
                    {
                        BSSimpleList<ExtraDataList*>* ptempObj = pChange->pExtraObjectList;
                        do
                        {
                            if (!ptempObj->m_item || !bdelete)
                                break;
                            if (ptempObj->m_item == pextra)
                                bdelete = false;
                            else
                                ptempObj = ptempObj->m_pkNext;
                        } while (ptempObj);
                    }
                }
                if (!bdelete)
                    continue;
            }
            else
            {
                pextra->RemoveOriginalReferenceExtra();
                if (pextra->GetScript())
                    continue;
            }
            delete pextra;
        }
        pkFirst->Remove(pitem);
        delete pitem;
    }
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:547-567 & src/TESShared/TESDataHandler.cpp:728-733
InventoryChanges::~InventoryChanges()
{
    BSSimpleList<ItemChange*>* pkFirst = pListofChanges;
    while (pkFirst)
    {
        if (!pkFirst->GetItem())
            break;
        ItemChange* pitem = pkFirst->m_item;
        pkFirst = pkFirst->m_pkNext;
        pitem->DeleteAllExtra();
        if (pitem->pExtraObjectList)
            pitem->pExtraObjectList->RemoveAll();
        operator delete(pitem->pExtraObjectList);
        pitem->pExtraObjectList = 0;
        operator delete(pitem);
    }
    this->pListofChanges->RemoveAll();
    if (pRef)
        this->pRef->RemoveChange(CHANGE_REFR_INVENTORY);
    operator delete(pListofChanges);
}

TESDataHandler::~TESDataHandler()
{
    delete pBarterContainer;
    ClearFileList();
    delete pObjectList;
```

```cpp
// src/TESShared/TESDataHandler.cpp:2927-2950
void TESDataHandler::CreateBarterContainer(TESObjectREFR* apActor)
{
    if (!pBarterContainer)
        pBarterContainer = new InventoryChanges(0);
    else
        pBarterContainer->ClearAllChangeItems();
    ExtraDataList* pList = apActor->GetExtra();
    InventoryChanges* pActorlist = pList->GetContainerChanges();
    pActorlist->CreateCopyofList(pBarterContainer, apActor, false);
    TESObjectREFR* pmerchant = pList->GetMerchantContainer();
    if (pmerchant)
    {
        InventoryChanges* pChanges = pmerchant->GetExtra()->GetContainerChanges();
        if (pChanges)
        {
            pChanges->RunScripts(pmerchant);
            pChanges->CreateCopyofList(pBarterContainer, pmerchant, false);
        }
    }
    TESObjectCELL* pcell = apActor->GetParentCell();
    if (pcell)
        pcell->FillBarterContainer(apActor, pBarterContainer);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Creator / Aliaser | `InventoryChanges::CreateCopyofList` (`InventoryChanges.cpp:2472-2483,2512-2520,2571-2572,2585-2589`) | `NO` | Appends raw merchant `ExtraDataList*` pointers into `pBarterContainer`, attaches raw `TESObjectREFR* apRef` (`ExtraOriginalReference`), and calls `SetCount(preturnitem->iNumber)` while `iNumber == 0`. |
| Creator (Loose Refs) | `TESObjectCELL::FillBarterContainer` (`TESObjectCELL.cpp:5233-5249`) | `NO` | Stores raw cell item `TESObjectREFR* pref` in `ExtraOriginalReference` and calls `CreateCopyofList` on owned shop containers. |
| Scrubber Check | Whole-tree grep for `ClearBarterContainer` / `pBarterContainer` / `EXTRA_ORIGINAL_REFERENCE` | `NO` | `ClearBarterContainer()` is ONLY called in `ContainerMenu.cpp:365,883,996,1082` and `CreateBarterContainer:2932` — NEVER on `~TESObjectREFR`, `pcb`, `LoadGame`, `Revert`, or `~TESDataHandler`. |
| Teardown Sink | `TESDataHandler::~TESDataHandler` (`TESDataHandler.cpp:730`) -> `~InventoryChanges` (`556`) | `NO` | Calls raw `delete pBarterContainer` -> `DeleteAllExtra()` instead of `ClearAllChangeItems()`, unconditionally double-freeing aliased `ExtraDataList*` if `pBarterContainer` is non-empty at exit (`qqq` while barter open). |
| Cleanup Sink | `InventoryChanges::ClearAllChangeItems` (`4713-4767`) & `TESDataHandler::RemoveItemBarterContainer` (`4295-4345`) | `NO` | Dereferences raw `pref->HasContainer()` on potentially freed `TESObjectREFR*`, and deletes aliased `pextra` if transferred to any 3rd container (neither `pref` nor `pPlayer`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Player opens barter with any merchant who owns items with `ExtraDataList` entries (e.g., damaged/scripted/owned items in merchant chest or loose items in the shop cell). `TESDataHandler::CreateBarterContainer` (`TESDataHandler.cpp:2927`) populates `pBarterContainer` with raw aliased `ExtraDataList*` pointers and raw `ExtraOriginalReference(pref)` pointers.
- **T1 (Variant A — `qqq` / exit while barter is open):** User runs `qqq` from console while `ContainerMenu` is open (or any exit path that runs `~TESDataHandler` before `ContainerMenu::~ContainerMenu` clears `pBarterContainer`). `TESDataHandler::~TESDataHandler()` (`730`) runs `delete pBarterContainer;` -> `InventoryChanges::~InventoryChanges()` (`556`) -> `pitem->DeleteAllExtra()`, deleting aliased `ExtraDataList*` pointers still owned by the merchant's `InventoryChanges`. When `delete pObjectList;` (`732`) subsequently destroys the merchant/container `TESObjectREFR`s, their `InventoryChanges::~InventoryChanges()` double-frees the same `ExtraDataList*` -> `0xC0000005` under `--guard-heap 1`.
- **T1' (Variant B — `LoadGame` / `coc`+`pcb` while barter is open, or 3rd-container transfer):** While barter menu is open, console `load <save>` (or `coc` + `pcb` evicting a temporary `0xFFxxxxxx` merchant/shop item, or script/console moving a merchant item to a 3rd chest via `RemoveAllItems`/`RemoveItem`), then closing barter or opening barter with another merchant: `ClearAllChangeItems()` (`4716`) either dereferences freed `TESObjectREFR* pref` or deletes the `ExtraDataList*` still live in the 3rd container -> `0xC0000005` UAF under `--guard-heap 1`.
- **T1'' (Variant C — `SetCount(0)` quantity bug):** Merchant holds an item in `pListofChanges` with `iNumber > 1` whose `pExtraObjectList` has no `IsExtraDefaultforContainer(false)` stack (e.g., only a non-default extra list with `GetExtraTotalCount() == 0`). `CreateCopyofList:2585` calls `pNewExtra->SetCount(0)` before setting `preturnitem->iNumber = pitem->iNumber` at `2589`, leaving `pNewExtra->GetCount() == 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESDataHandler::RemoveItemBarterContainer` (`TESDataHandler.cpp:4275-4360`) duplicates the exact same `pref` + `pPlayer`-only ownership probe (`4311-4340`) as `ClearAllChangeItems` (`4724-4757`), sharing both the dangling `ExtraOriginalReference` `pref` UAF and the 3rd-container double-free.
- **Sink Call-Site Siblings:** `TESObjectCELL::FillBarterContainer` (`TESObjectCELL.cpp:5238,5248`) feeds both loose cell refs and owned containers into the same `pBarterContainer`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Menu close guard in normal gameplay:** In normal un-interrupted UI flow, `ContainerMenu::~ContainerMenu()` (`ContainerMenu.cpp:365`) and button `0x21` (`1082`) call `ClearBarterContainer()`, which avoids deleting `pextra` if it stayed in `pref` or `pPlayer`. Stage-3 should verify the exact `WinMain` shutdown order between `InterfaceManager` (which destroys open `ContainerMenu` instances) and `delete pDataHandler` (`~TESDataHandler`) for Variant A (`qqq` while barter open), AND verify whether `LoadGame` closes `ContainerMenu` *before* or *after* reverting/freeing `0xFFxxxxxx` refs for Variant B. Variant B via console `RemoveItem` to a 3rd container while barter is open (followed by closing barter) and Variant C (`SetCount(0)` at `2585`) require no shutdown-order assumptions at all.

---

# Stage-2 Audit Results for `AU-1B-1` — Part 3 of 3 (`PKT-au1b1-08` .. `PKT-au1b1-10`)

---

## EVIDENCE_PACKET: PKT-au1b1-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-08`
- **Merged Stage-1 Leads:** `["AU-1B-1-L09", "AU-1B-1-L10"]`
- **Playbook Rule & Axes:** `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:7381-7512` (`InventoryChanges::RemoveNonStolenItems`, `InventoryChanges::RemoveStolenItems`)
- **Impact Class:** `UAF_CRASH` (freed `BSSimpleList<ExtraDataList*>` node `plistextra` UAF + freed `ItemChange* pInventoryItem` UAF after `RemoveItem`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches `RemoveNonStolenItems` or `RemoveStolenItems`; no duplicate in `G-154..G-175` or `S-1..S-56`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Loops walking `pInventoryItem->pExtraObjectList` must not dereference `plistextra->m_pkNext` or `pInventoryItem->pExtraObjectList` after invoking `RemoveItem()` without re-validating that both `pInventoryItem` and `plistextra` survived. In `InventoryChanges::RemoveNonStolenItems` (`7381-7435`, invoked on every jail release from `PlayerCharacter.cpp:7793`), the owned-stack branch (`7407-7412`) computes `inumber = GetAmountNonDefaultExtra() + GetAmountDefaultExtra()` (which counts *nodes*, not summed stack counts, and mutates `pExtraObjectList` by deleting count-only nodes) and calls `RemoveItem(..., pInventoryItem->iNumber - inumber, apExtra = 0, ...)`, then falls through to `plistextra = plistextra->m_pkNext` (`7429`) without resetting `plistextra`. When `RemoveItem` removes the head node (`BSSimpleList::Remove` -> `RemoveHead()` copies `m_pkNext->m_item` into the head and executes `delete m_pkNext`), `plistextra` pointing at the second node (`m_pkNext`) is **freed**, causing an immediate UAF read at line `7429`. Separately, in both `RemoveNonStolenItems` (`7416-7426`, `bReset` branch) and its sibling `RemoveStolenItems` (`7472-7500`, `bMore` branch), when `uiStacks / uiCount > 1` they assume `RemoveItem` cannot free `pInventoryItem` and immediately read `pInventoryItem->pExtraObjectList` (`7426`, `7496`) without re-fetching `pInventoryItem` via `GetObjectInList` — violating `RemoveItem:6813`, which deletes `pitem` whenever `!pitem->iNumber && !iBase` regardless of whether `pExtraObjectList` still has nodes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:7381-7435 (RemoveNonStolenItems)
void InventoryChanges::RemoveNonStolenItems(TESObjectREFR* apRef, TESObjectREFR* apNewContainer)
{
    BSSimpleList<ItemChange*>* pListInv = this->pListofChanges;
    while (pListInv && !pListInv->IsEmpty())
    {
        bool bflag = false;
        ItemChange* pInventoryItem = pListInv->m_item;
        if (!pInventoryItem || pInventoryItem->iNumber <= 0)
        {
            pListInv = pListInv->m_pkNext;
            continue;
        }
        BSSimpleList<ExtraDataList*>* plistextra = pInventoryItem->pExtraObjectList;
        TESBoundObject* pObj = pInventoryItem->pContainerObj;
        if (!plistextra || !plistextra->m_item)
        {
            this->RemoveItem(apRef, pObj, 0, pInventoryItem->iNumber, 0, 0, apNewContainer, 0, 0, 1, 0);
            pListInv = this->pListofChanges;
            continue;
        }
        while (plistextra)
        {
            ExtraDataList* pextra = plistextra->m_item;
            if (!pextra)
                break;
            bool bReset = false;
            if (pextra->GetOwner() && pextra->GetOwner() != apNewContainer->GetObjectReference())
            {
                SInt32 inumber = pInventoryItem->GetAmountNonDefaultExtra() + pInventoryItem->GetAmountDefaultExtra();
                if (inumber > 0)
                    this->RemoveItem(apRef, pObj, 0, pInventoryItem->iNumber - inumber, 0, 0, apNewContainer, 0, 0, 1, 0);
            }
            else
            {
            UInt32 uiStacks = pInventoryItem->pExtraObjectList->ItemsInList();
            if (uiStacks <= 1) bflag = true;
            else bReset = true;
            this->RemoveItem(apRef, pObj, 0, pextra->GetCount(), pextra, 0, apNewContainer, 0, 0, 1, 0);
            }
            if (bflag)
            {
                pListInv = this->pListofChanges;
                plistextra = 0;
            }
            else if (bReset)
                plistextra = pInventoryItem->pExtraObjectList;
            else
            {
                plistextra = plistextra->m_pkNext;
                if (!plistextra)
                    pListInv = pListInv->m_pkNext;
            }
        }
    }
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:7441-7512 (RemoveStolenItems)
void InventoryChanges::RemoveStolenItems(TESObjectREFR* apRef, TESObjectREFR* apStolenContainer, TESForm* apOwner)
{
    TESForm* pFilter = apOwner;
    BSSimpleList<ItemChange*>* pListInv = pListofChanges;
    while (pListInv)
    {
        BSSimpleList<ItemChange*>* pnext = pListInv->m_pkNext;
        if (pListInv->IsEmpty())
            return;
        ItemChange* pInventoryItem = pListInv->GetItem();
        bool bOnly = false;
        bool bflag = false;
        if (pInventoryItem && pInventoryItem->iNumber > 0 && !pInventoryItem->pContainerObj->GetQuestObject())
        {
            TESBoundObject* pObj = pInventoryItem->pContainerObj;
            BSSimpleList<ExtraDataList*>* plistextra = pInventoryItem->pExtraObjectList;
            if (plistextra && plistextra->GetItem())
            {
                do
                {
                    ExtraDataList* pextra = plistextra->GetItem();
                    if (!pextra)
                        break;
                    BSSimpleList<ExtraDataList*>* plistextranext = plistextra->m_pkNext;
                    bool bMore = false;
                    if ((!pFilter || pFilter == pextra->GetOwner()) && pextra->GetOwner()
                        && pextra->GetOwner() != (TESForm*)apRef)
                    {
                        UInt32 uiCount = pInventoryItem->pExtraObjectList->ItemsInList();
                        if (uiCount <= 1)
                            bOnly = true;
                        else
                            bMore = true;
                        if (pFilter)
                        {
                            BSStringT<char> pstring;
                            SInt32 iCount = pextra->GetCount();
                            const char* pszRemove = sRemoveItemfromInventory.String();
                            if (iCount > 1)
                                pstring.SPrintF("%i %s%s %s", iCount, TESFullName::GetFullName(pObj), sPlural.String(), pszRemove);
                            else
                                pstring.SPrintF("%s %s", TESFullName::GetFullName(pObj), pszRemove);
                            char icon[260];
                            sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer));
                            Interface::ShowNotify(pstring.m_data, 2.0f, (const char*)icon, (const char*)pPlayer->GetPickUpSoundName(pObj, 0, 0));
                        }
                        RemoveItem(apRef, pObj, 0, pextra->GetCount(), pextra, 0, apStolenContainer, 0, 0, 1, 0);
                        pListInv = this->pListofChanges;
                        if (bOnly)
                        {
                            bflag = true;  // the list changed: start over from its head
                            break;
                        }
                        if (bMore)
                        {
                            plistextra = pInventoryItem->pExtraObjectList;
                            if (!plistextra)
                            {
                                bflag = true;
                                break;
                            }
                            continue;
                        }
                    }
                    plistextra = plistextranext == plistextra->m_pkNext ? plistextranext : pInventoryItem->pExtraObjectList;
                } while (plistextra);
            }
            if (!bflag)
                pListInv = pnext == pListInv->m_pkNext ? pnext : pListofChanges;
        }
        else
            pListInv = pnext == pListInv->m_pkNext ? pnext : pListofChanges;
    }
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:436-456 (GetAmountNonDefaultExtra mutates pExtraObjectList)
SInt32 ItemChange::GetAmountNonDefaultExtra()
{
    SInt32 icount = 0;
    BSSimpleList<ExtraDataList*>* pkFirst = pExtraObjectList;
    while (pkFirst && pkFirst->GetItem())
    {
        ExtraDataList* pExtra = pkFirst->m_item;
        if (!pExtra->IsExtraDefaultforContainer(false))
            icount++;
        pkFirst = pkFirst->m_pkNext;
        if (pExtra->ItemsInList() == 1 && pExtra->GetCount() > 1)
        {
            pExtra->RemoveCount();
            this->pExtraObjectList->Remove(pExtra);
            delete pExtra;
            pkFirst = pExtraObjectList;
            icount = 0;
        }
    }
    return icount;
}
```

```cpp
// src/TESShared/InventoryChanges.cpp:6578-6630 & 6810-6823 (RemoveItem unlinks head & deletes pitem)
            // Then the extra data lists, one stack at a time.
            if (ainumber > 0 && pitem->pExtraObjectList && !pitem->pExtraObjectList->IsEmpty())
            {
                BSSimpleList<ExtraDataList*>* pListIter = pitem->pExtraObjectList;
                while (pListIter->m_item && ainumber > 0)
                {
                    ...
                        SInt32 iorgCount = pExtraList->GetCount();
                        bool bWhole = false;
                        if (iorgCount <= ainumber && !pExtraList->GetLeveledItem())
                        {
                            pitem->iNumber -= iorgCount;
                            ainumber -= iorgCount;
                            pnewitem->iNumber += iorgCount;
                            pitem->pExtraObjectList->Remove(pExtraList);
                            pTaken = pExtraList;
                            bWhole = true;
                            ...
    pitem = GetObjectInList(apObject, true, 0);
    if (pitem)
    {
        if (!bdonotdelete && !plevelextra
            && ((!pitem->iNumber && !iBase)
                || (pitem->pExtraObjectList && pitem->pExtraObjectList->IsEmpty() && !pitem->iNumber)))
        {
            Tile* pstat = (Tile*)Tile::GetMenuByClass(Interface::eContainerMenu);
            ContainerMenu* pmenu = pstat ? (ContainerMenu*)pstat->GetMenu() : 0;
            if (!pmenu || !pmenu->bIsBarter)
                pitem->DeleteAllExtra();
            pListofChanges->Remove(pitem);
            delete pitem;
        }
```

```cpp
// src/Oblivion/AI/ModifierList.cpp:854-876 & src/TESShared/BSSimpleList.inl:113-124 (Remove -> RemoveHead deletes m_pkNext)
template <class T>
void BSSimpleList<T>::Remove(T item)
{
    if (!item)
        return;
    if (!m_pkNext && !m_item)
        return;
    BSSimpleList<T>* node = this;
    BSSimpleList<T>* prev = this;
    for (; node; node = node->m_pkNext)
    {
        if (node->m_item == item)
        {
            if (node == this)
                RemoveHead();
            else
            {
                prev->m_pkNext = node->m_pkNext;
                delete node;
            }
            return;
        }
        prev = node;
    }
}

template <class T> inline
void BSSimpleList<T>::RemoveHead()
{
    if (m_pkNext)
    {
        BSSimpleList<T>* pkNext = m_pkNext;
        m_pkNext = pkNext->m_pkNext;
        m_item = pkNext->m_item;
        delete pkNext;
    }
    else
        m_item = 0;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 (Freed `plistextra` UAF) | `InventoryChanges::RemoveNonStolenItems` (`InventoryChanges.cpp:7407-7412,7429`) | `NO` | Calls `RemoveItem(..., iNumber - inumber, apExtra=0)` which calls `pExtraObjectList->Remove(head)` -> `RemoveHead()` deleting `m_pkNext` (which `plistextra` points to on Iter 2), then reads `plistextra->m_pkNext` (`7429`). |
| Sink 2 (Freed `pInventoryItem` UAF) | `InventoryChanges::RemoveNonStolenItems` (`7416-7426`) & `InventoryChanges::RemoveStolenItems` (`7472-7500`) | `NO` | After `RemoveItem`, reads `pInventoryItem->pExtraObjectList` without re-fetching `pInventoryItem = GetObjectInList(pObj, true, 0)`, even though `RemoveItem:6813` deletes `pitem` whenever `!pitem->iNumber && !iBase`. |
| Callers (Main Thread) | `PlayerCharacter.cpp:7793` (`RemoveNonStolenItems` on jail release); `PlayerCharacter.cpp:6726` & `HighProcess.cpp:2931` (`RemoveStolenItems` on arrest / guard seizure) | `NO` | Standard core gameplay paths (jail arrest, guard fine payment, jail release). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Sink 1 — `RemoveNonStolenItems` freed `plistextra` UAF):** Player steals 3 stacks of 2 of the same stackable item `X` (e.g., 2 lockpicks/arrows/apples from NPC A, 2 from NPC B, 2 from NPC C -> 3 `ExtraDataList` nodes `[N0(ownerA, count=2), N1(ownerB, count=2), N2(ownerC, count=2)]`, `iNumber = 6`, each held as default-for-container extra so `iHeld == 6` and `iAvailable == 0`), gets arrested and sent to jail (items move to `PlayerCharacter::pPrisonContainer`, `iBase == 0`), and serves jail time.
- **T1:** On jail release, `PlayerCharacter.cpp:7793` calls `pPrisonContainer->GetContainerChanges()->RemoveNonStolenItems(pPrisonContainer, pPlayer)`.
- **T2 (Iter 1, `plistextra = N0`):** `pextra->GetOwner()` is `ownerA != pPlayer`. `inumber = GetAmountNonDefaultExtra() + GetAmountDefaultExtra() = 3`. Line `7411` calls `RemoveItem(..., ainumber = 6 - 3 = 3, apExtra = 0, ...)`. Inside `RemoveItem` (`6578-6630`): `N0` (count 2 <= 3) is removed via `Remove(N0->m_item)` -> `RemoveHead()` copies `N1->m_item` into `N0`, sets `N0->m_pkNext = N2`, and **`delete N1`** (`iNumber` becomes `4`, `ainumber` becomes `1`); next iteration reduces `N0` (`ownerB`) from count 2 to count 1 (`iNumber` becomes `3`, `ainumber = 0`). Back in `RemoveNonStolenItems`, line `7429` executes `plistextra = N0->m_pkNext`, advancing `plistextra` to **`N2`**.
- **T3 (Iter 2, `plistextra = N2`):** `pextra->GetOwner()` is `ownerC != pPlayer`. `inumber = 2` (nodes `N0` and `N2`). `pInventoryItem->iNumber - inumber = 3 - 2 = 1`. Line `7411` calls `RemoveItem(..., ainumber = 1, apExtra = 0, ...)`. Inside `RemoveItem`, the head node `N0` (`ownerB`, count `1 <= 1`) is removed via `Remove(N0->m_item)` -> `RemoveHead()` copies `N2->m_item` into `N0`, sets `N0->m_pkNext = 0`, and **`delete N2`**!
- **T4:** Back in `RemoveNonStolenItems`, `bflag` and `bReset` are `false`. Line `7429` executes `plistextra = plistextra->m_pkNext;` — reading `m_pkNext` from **freed `N2`** -> immediate deterministic `0xC0000005` UAF under `--guard-heap 1`!
- **T5 (Sink 2 — `bReset` / `bMore` freed `pInventoryItem` UAF):** Whenever an `ItemChange` in `pPrisonContainer` or `pPlayer` (`iBase == 0`) has `uiStacks >= 2` (e.g., one target stack with `GetCount() == pInventoryItem->iNumber` alongside a second extra list, or a worn stolen stack whose unequip + recursive `RemoveItem` drops `iNumber` to `0`), `RemoveItem` hits line `6813` (`!pitem->iNumber && !iBase`) and executes `delete pitem;`. Line `7426` (`RemoveNonStolenItems`) or `7496` (`RemoveStolenItems`) then reads `pInventoryItem->pExtraObjectList` from freed memory -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `InventoryChanges::RemoveAllItems` Loop 2 (`2272`) correctly re-fetches `pitem = GetObjectInList(pObj, true, 0); if (!pitem) break;` after every `RemoveItem`, whereas `RemoveNonStolenItems` (`7426,7429`), `RemoveStolenItems` (`7496`), and `RemoveAllItems` Loop 1 (`2187`) omit it.
- **Sink Call-Site Siblings:** Notice also that in `RemoveNonStolenItems` (`7409-7411`), subtracting node count `inumber` from item count `iNumber` and calling `RemoveItem(..., apExtra = 0)` erroneously hands stolen items back to the player in addition to causing the UAF!

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Exact `IsExtraDefaultforContainer(false)` predicate for Sink 1:** In `RemoveItem` (`6518-6528`), `iAvailable = pitem->iNumber - pitem->GetExtraTotalDefaultCount()`. For `RemoveItem(..., apExtra=0)` to enter the `pExtraObjectList` loop (`6578`) and call `RemoveHead()`, `iAvailable` must be `< ainumber` (i.e., `GetExtraTotalDefaultCount() > inumber`). `GetExtraTotalDefaultCount()` sums counts of stacks where `IsExtraDefaultforContainer(false)` is `true` (stacks carrying container-default extras). Stage-3 should note that if `EXTRA_OWNERSHIP` alone evaluates `IsExtraDefaultforContainer(false) == false`, then `iAvailable == iNumber` and `RemoveItem` subtracts from loose `iNumber` without unlinking `pExtraObjectList` — UNLESS the stolen stacks also carry a default-for-container extra (or `EXTRA_OWNERSHIP` itself is counted by `IsExtraDefaultforContainer(false)`). Wait: even if `iAvailable` handled `RemoveItem` on Iter 1 (`iNumber` dropped from 6 to 3), `GetAmountNonDefaultExtra` deletes count-only stacks, AND Sink 2 (`!pitem->iNumber && !iBase` deleting `pInventoryItem` while `uiStacks >= 2`) does not depend on `IsExtraDefaultforContainer` at all!

---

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

## EVIDENCE_PACKET: PKT-au1b1-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b1-10`
- **Merged Stage-1 Leads:** `["AU-1B-1-L14"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/InventoryChanges.cpp:5299-5300, 7483-7484` (`InventoryChanges::SetQuickKeyItem`, `InventoryChanges::RemoveStolenItems`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (stack buffer overflow in `char icon[260]` and `char message[0x104]`)
- **`pr_relation`:** `NONE` *(Neither PR `#144` nor PR `#155` touches these functions; distinct from `S-14`/`G-166` (`MagicShaderHitEffect`), `S-43` (`ModelLoader`), `S-51`/`G-174` (`Main::DisplayDebugText`), and `S-52` (`Main.cpp`).)*

### Block 2: Defect Claim & Violated Engine Invariant
Formatting mod-supplied plugin strings (`TESTexture::TextureName` from `.esp` `ICON` subrecords and `GMST` string settings like `sQuickKeyCantEquipBound`) into fixed-size stack buffers must bound output length via `snprintf`/`_snprintf_s` or `BSStringT::SPrintF`. `TESTexture::LoadTextureChunk()` (`TESTexture.cpp:145-157`) loads arbitrary-length `ICON` strings (up to 65,535 bytes) into `BSStringT<char>` without length clamping (and using unchecked `_alloca(apFile->GetChunkSize())`). Both `InventoryChanges::RemoveStolenItems` (`7483-7484`: `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer))` into `char icon[260]`) and `InventoryChanges::SetQuickKeyItem` (`5299-5300`: `sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str)` into `char message[0x104]`) perform unbounded `sprintf` copies, overflowing the stack (`0xC0000409` `/GS` stack-cookie fast-fail or return-address corruption) whenever a mod item's `ICON` path is `>= 254` bytes or a localization/mod `GMST` string `sQuickKeyCantEquipBound` is `>= 260` bytes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/InventoryChanges.cpp:5293-5303 (SetQuickKeyItem)
void InventoryChanges::SetQuickKeyItem(TESBoundObject* apObject, ExtraDataList* apextra, SInt32 aikey)
{
    ItemChange* pitem = GetObjectInList(apObject, true, 0);
    GetOriginalContainer();
    if (apextra && apextra->GetLeveledCreature())
    {
        char message[0x104] = { 0 };
        sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str);
        Interface::ShowNotify(message, 2.0f, 0, 0);
        return;
    }
```

```cpp
// src/TESShared/InventoryChanges.cpp:7475-7486 (RemoveStolenItems)
                        if (pFilter)
                        {
                            BSStringT<char> pstring;
                            SInt32 iCount = pextra->GetCount();
                            const char* pszRemove = sRemoveItemfromInventory.String();
                            if (iCount > 1)
                                pstring.SPrintF("%i %s%s %s", iCount, TESFullName::GetFullName(pObj), sPlural.String(), pszRemove);
                            else
                                pstring.SPrintF("%s %s", TESFullName::GetFullName(pObj), pszRemove);
                            char icon[260];
                            sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer));
                            Interface::ShowNotify(pstring.m_data, 2.0f, (const char*)icon, (const char*)pPlayer->GetPickUpSoundName(pObj, 0, 0));
                        }
```

```cpp
// src/TESShared/TESTexture.cpp:71-80 & 145-157 (Unclamped ICON load; never returns nullptr)
const char* TESTexture::GetTextureName(TESForm* apObj, TESObjectREFR* apRef)
{
    TESTexture* ptexture = dynamic_cast<TESTexture*>(apObj);
    const char* piconFilename;
    if (!ptexture)
        piconFilename = TESBipedModelForm::GetIcon(apObj, apRef);
    else
        return ptexture->TextureName.c_str();
    return piconFilename ? piconFilename : "";
}

void TESTexture::LoadTextureChunk(TESTexture* apTexture, TESFile* apFile)
{
    if (apFile && apTexture)
    {
        if (apFile->GetChunkSize())
        {
            char* pmessage = (char*)_alloca(apFile->GetChunkSize());
            apFile->GetChunkData(pmessage, 0);
            apTexture->SetTextureName(pmessage);
        }
        else
            apTexture->TextureName.Free();
    }
}
```

```cpp
// src/TESShared/BSString.h:98
    const char* c_str() const { return m_data != 0 ? m_data : ""; }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 | `InventoryChanges::RemoveStolenItems` (`InventoryChanges.cpp:7483-7484`) | `NO` | `sprintf(icon, "%s\\%s", "Icons", ...)` overflows `char icon[260]` when `strlen(GetTextureName(...)) >= 254`. |
| Sink 2 | `InventoryChanges::SetQuickKeyItem` (`InventoryChanges.cpp:5299-5300`) | `NO` | `sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str)` overflows `char message[0x104]` when `strlen >= 260`. |
| Input Source | `TESTexture::LoadTextureChunk` (`TESTexture.cpp:145-157`) | `NO` | Loads arbitrary-length `ICON` subrecords from `.esp` into `BSStringT<char>` with no `MAX_PATH` clamp (and uses `_alloca(GetChunkSize())` without NUL-termination check). |
| Caller (Sink 1) | `HighProcess.cpp:2931` (`RemoveStolenItems(pPlayer, pcont, pOwner)` with non-null `pOwner`!) | `NO` | Triggered when an owner/guard confiscates stolen items from the player (passing non-null `pFilter = pOwner`). |
| Caller (Sink 2) | `QuickKeysMenu` -> `SetQuickKeyItem` | `NO` | Triggered when player attempts to assign a bound item to a quick key. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Sink 1):** A minimal `.esp` defines a stealable item (`TESObjectMISC`/`TESObjectWEAP`/`TESObjectCLOT`) whose `ICON` subrecord is `>= 254` characters long (e.g., 300 `'a'` bytes + `".dds\0"`), loaded cleanly into `TESTexture::TextureName` by `LoadTextureChunk` (`TESTexture.cpp:150-153`).
- **T1:** Player steals the item from an NPC and is caught / has stolen items confiscated by that owner (`HighProcess.cpp:2931` calls `RemoveStolenItems(pPlayer, pcont, pOwner)` with `pFilter = pOwner != nullptr`).
- **T2:** `InventoryChanges.cpp:7484` executes `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer))` writing `311` bytes into `char icon[260]` -> stack buffer overflow (`0xC0000409` `/GS` security cookie crash).
- **T3 (Sink 2):** A minimal `.esp` (or localization plugin) overrides GMST `sQuickKeyCantEquipBound` to a `>= 260`-byte string. Player casts Bound Dagger/Sword and attempts to bind it to a quick key -> `SetQuickKeyItem` (`5300`) overflows `char message[0x104]` on the stack (`0xC0000409`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (Identical `sprintf(icon, ...)` pattern in other units!):**
  - `src/TESShared/TESContainer.cpp:685`: `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(plast->pObj, (Actor*)pPlayer));`
  - `src/TESShared/TESScriptFunctions.cpp:9367`: `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pItem, pPlayer));`
  - *(Safe exemplar: `src/TESShared/BipedAnim.cpp:1431` uses `fullIconPath.SPrintF(...)` on `BSStringT<char>` — though note `BipedAnim.cpp:1431` has an extra unused `pPlayer` argument and passes `false` for `apRef`!)*
- **Sink Call-Site Siblings:** `TESTexture::LoadTextureChunk` (`TESTexture.cpp:151`) also uses unchecked `_alloca(apFile->GetChunkSize())` without checking NUL termination (same bug class as `S-14`/`G-166`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Explicitly Excluded Stage-1 Sub-Claim:** Stage-1 also suspected `TESTexture::GetTextureName` might return `nullptr` into `sprintf`. Stage-2 disproved this: `TESTexture::GetTextureName` (`TESTexture.cpp:71-80`) returns either `ptexture->TextureName.c_str()` (which `BSString.h:98` guards as `m_data != 0 ? m_data : ""`) or `piconFilename ? piconFilename : ""`, so it is never `nullptr`.
- **Mod-supplied input requirement:** Vanilla `Oblivion.esm` icon paths and `sQuickKeyCantEquipBound` (`"Cannot quick key bound item."`) are short; triggering the overflow requires a mod `.esp` with a long `ICON` path (`>= 254` B) or long `GMST` string (`>= 260` B) — matching the same mod-`.esp` threat model as `S-14`/`G-166` (`MagicShaderHitEffect` `char path[260]` overflow) and `S-51`/`G-174`.

---
**End of Stage-2 Investigation for `AU-1B-1` (`4 KILLED_STAGE2`, `10 SURVIVED_PACKETS` covering `11` leads).**