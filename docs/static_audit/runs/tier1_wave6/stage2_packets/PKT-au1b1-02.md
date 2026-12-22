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
