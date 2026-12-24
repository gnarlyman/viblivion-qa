## EVIDENCE_PACKET: PKT-w81c5mh-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-08`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L13"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-003` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:1828-1866, 1945-1966` (`MiddleHighProcess::GetSaveSize`, `MiddleHighProcess::SaveGame`)
- **Impact Class:** `SAVE_CORRUPTION` (and ~64 KB heap buffer overflow in `TESSaveLoadGame::m_pBuffer`)
- **`pr_relation`:** `NONE` *(Companion to `S-1` `ExtraDataList`, `S-59` `TESSaveLoadGame::SaveGame`, `S-85` `InventoryChanges`, and `S-138` `PlayerCharacter::GetSaveSize`; covers the `MiddleHighProcess` / `HighProcess` NPC save-size accumulator and `DeadDetectList` `UInt16 icount` truncation.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::GetSaveSize` returns `UInt16` and accumulates `MiddleLowProcess::GetSaveSize`, `pRunOncePackage->GetSaveSize()`, `Animation::GetAnimationSaveSize`, `ActiveEffect::GetActiveEffectListSaveSize`, and `DeadDetectList.ItemsInList() * 4` into `UInt16 isize` without overflow protection (and `HighProcess::GetSaveSize` adds `pDetectedActorList->ItemsInList() * 0xD` into the same `UInt16`). Simultaneously, `MiddleHighProcess::SaveGame` writes all `DeadDetectList` entries unconditionally while storing the count in `UInt16 icount` (`:1948-1960`). When an NPC's active effects + animation + `DeadDetectList` exceed `65,535` bytes, `isize` wraps modulo `65,536`, causing `TESSaveLoadGame::CreateBuffer(isize)` to allocate a severely undersized heap buffer that `SaveGame` overflows by ~64 KB and corrupts `.ess` record framing.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.cpp:1828-1866`
```cpp
UInt16 MiddleHighProcess::GetSaveSize(UInt32 aiFlags, MobileObject* pmob)
{
    Actor* pactor = dynamic_cast<Actor*>((MobileObject*)pmob);
    UInt16 isize = MiddleLowProcess::GetSaveSize(aiFlags, pmob);
    UInt16 base = isize;
    if (pSaveLoadGame->UseSaveGameBlocks())
        isize += 6;
    isize += 2;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x34)
        isize += 5;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x4D)
        isize += 4;
    if (aiFlags & CHANGE_ACTOR_RUNONCE_PACKAGE)
    {
        isize += 4;
        if (pRunOncePackage)
            isize += this->pRunOncePackage->GetSaveSize() + 5;
    }
    isize += 0x33;
    if (aiFlags & CHANGE_REFR_ANIMATION)
        isize += Animation::GetAnimationSaveSize(pmob, pAnimation);
    isize += ActiveEffect::GetActiveEffectListSaveSize((BSSimpleList<ActiveEffect*>*)pActiveEffectList, pactor) + 8;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x45)
        isize += 1;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x49)
        isize += 2;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x65)
    {
        isize += 0xA;
        UInt32 count = DeadDetectList.ItemsInList();
        isize += count * 4;
    }
    if (pSaveLoadGame->GetCurrentVersion() >= 0x6D)
        isize += 1;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x71)
        isize += 4;
    LOG_SAVE_SIZE(isize - base, OBLIVION_SRC_LINE(0x19AB, 0x19A5, 0x199C), ".\\AI\\MiddleHighProcess.cpp");
    return isize;
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1944-1966`
```cpp
        if (pSaveLoadGame->GetCurrentVersion() >= 0x65)
        {
            pSaveLoadGame->SaveGameData(&fPursueTimer, 4);
            pSaveLoadGame->SaveGameData(&fTorchEvalTimer, 4);
            UInt16 icount = 0;
            UInt16* pcount = (UInt16*)pSaveLoadGame->GetBufferPointer();
            pSaveLoadGame->SaveGameData(&icount, 2);
            for (BSSimpleList<TESObjectREFR*>* plist = &DeadDetectList; plist; plist = plist->m_pkNext)
            {
                if (plist->IsEmpty())
                    break;
                UInt32 irefID = 0;
                TESObjectREFR* pref = plist->m_item;
                if (pref)
                    irefID = pref->GetFormID();
                pSaveLoadGame->SaveNumericID(&irefID, 4);
                icount++;
            }
            *pcount = icount;
#ifdef XENON  // saves are little-endian
            NiEndian::Swap16((char*)pcount, 1);
#endif
        }
```

`src/Oblivion/AI/HighProcess.cpp:1577-1595` & `src/Oblivion/AI/Actor.cpp:3360-3366`
```cpp
UInt16 HighProcess::GetSaveSize(UInt32 aiFlags, MobileObject* pmob)
{
    UInt16 isize = MiddleHighProcess::GetSaveSize(aiFlags, pmob);
    ...
    isize += pDetectedActorList->ItemsInList() * 0xD;
```
```cpp
UInt16 Actor::GetSaveSize(UInt32 aiFlags)
{
    UInt16 isize = MobileObject::GetSaveSize(aiFlags);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Size Calc | `MiddleHighProcess::GetSaveSize` (`MiddleHighProcess.cpp:1828-1866`) | `NO` | Accumulates `ActiveEffectList` + `Animation` + `DeadDetectList * 4` into `UInt16 isize`. |
| Subclass Calc | `HighProcess::GetSaveSize` (`HighProcess.cpp:1577-1615`) | `NO` | Adds `pDetectedActorList * 0xD` into `UInt16 isize`. |
| Write Sink | `MiddleHighProcess::SaveGame` (`MiddleHighProcess.cpp:1947-1961`) | `NO` | Writes all `ActiveEffectList` & `DeadDetectList` bytes without bounds check; wraps `UInt16 icount` modulo `65,536`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** On any `MiddleHighProcess` or `HighProcess` NPC (or `pPlayer`), accumulate `ActiveEffectList` entries (e.g., scripted/modded stackable spell effects, ~45–60 bytes per effect -> ~1,200 active effects) or `DeadDetectList` entries (`>= 16,384` detected corpses) so total `MiddleHighProcess` serialized size exceeds `65,535` bytes.
- **T1:** User executes `save`. `Actor::GetSaveSize` -> `MobileObject::GetSaveSize` -> `MiddleHighProcess::GetSaveSize` wraps `UInt16 isize` to a small remainder `R = total % 65536`.
- **T2:** `TESSaveLoadGame::CreateBuffer(R)` allocates an `R`-byte slab; `MiddleHighProcess::SaveGame` writes all `total` bytes into `m_pBuffer`, overflowing the heap allocation by `~64 KB` (`0xC0000005` under `--guard-heap 1`) and writing a truncated `.ess` record size header.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::GetSaveSize` (`HighProcess.cpp:1577-1615`), `Actor::GetSaveSize` (`Actor.cpp:3360-3410`), `S-1` (`ExtraDataList::GetSaveSize`), `S-59` (`TESSaveLoadGame::SaveGame`), `S-85` (`InventoryChanges::GetSaveSize`), `S-138` (`PlayerCharacter::GetSaveSize`).
- **Sink Call-Site Siblings:** `TESSaveLoadGame::SaveGame` (`CreateBuffer` + `SaveForm` record length header is `UInt16` in vanilla `.ess` format; `pcount` in `SaveGame:1949` is safe from buffer reallocation per `FP-008`, so the bug is strictly `UInt16` wraparound).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- This shares the same architectural `UInt16` `GetSaveSize` ceiling as `S-1`/`S-59`/`S-85`/`S-138`; Stage-3 should decide whether to mint a standalone `S-*` row for `MiddleHighProcess`/`HighProcess` (which is reachable via `ActiveEffectList` stacking on any NPC even with empty inventory/extra data) or link it as a companion to `S-138` / `S-59`.

---
