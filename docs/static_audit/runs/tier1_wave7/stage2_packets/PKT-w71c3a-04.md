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
