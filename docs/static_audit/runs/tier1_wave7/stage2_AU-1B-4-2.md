### DECISIONS_JSON
```json
{
  "slice_id": "AU-1B-4-2",
  "audit_unit_id": "AU-1B-4-2",
  "killed_leads": [
    {
      "lead_id": "L-w7-1b42-03",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "TESDataHandler::ClearData() (TESDataHandler.cpp:1813) is only called at shutdown in TES::~TES() (TES.cpp:4984) and inside TESSaveLoadGame::RevertCurrentChanges (TESSaveLoadGame.cpp:6409-6423) behind `if (appMain->GameReload())`, where `Main::bReloadContent` (Main.h:197,246,333; Main.cpp:7001) is permanently false and never set true anywhere in Oblivion64.exe (bResetGame at Main.cpp:5283 calls RevertCurrentChanges(false) taking the else branch at :6465). Every form inserted into allFormsByEditorID (TESDataHandler.cpp:702,2486,2721-2766; TESSound.cpp:210; TESTopic.cpp:995; FpsUnlock.cpp:465) lives for the entire session: .esm exterior non-persistent cells are skipped by FormGroupLoadsInGame (TESDataHandler.cpp:3470), and .esp exterior cells are never deleted by TESWorldSpace::UnLoadCell (TESWorldSpace.cpp:2077-2081: `if (pFile && !pFile->GetMaster()) { apCell->UnLoadAllTempData(); return; }`). At process exit, allFormsByEditorID's atexit destructor only frees its copied key strings (bCopy=true at TESForm.cpp:1887) and never dereferences TESForm* values."
    },
    {
      "lead_id": "L-w7-1b42-04",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "All 24 call sites of TESForm::SetTemporary() (PathBuilder.cpp:374; InventoryChanges.cpp:700,743,756,956,989,999,1383,1399,1415,1447,1463,1477,3130; TESContainer.cpp:652; MenuConsole.cpp:940,960; OBSE/Commands_Console.cpp:103; TESQuestStage.cpp:181; TESTopicInfo.cpp:375; FpsUnlock.cpp:1271,1643; Repro.cpp:718,803) invoke SetTemporary() immediately upon constructing a fresh stack/member Script, scratch TESObjectREFR, or local PathBuilder Actor copy before it can ever be queued into TESSaveLoadGame::m_DeferredDeleteList (which has only 2 call sites codebase-wide: MiddleHighProcess.cpp:4696 and MagicProjectile.cpp:218)."
    },
    {
      "lead_id": "L-w7-1b42-05",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "Stage-1 claim that ScopedAllFormsLock does not exist on 81c0ecd is false. Under #ifdef VIBLIVION, TESForm::ScopedAllFormsLock (backed by file-scope `static std::mutex s_kAllFormsMutex`, TESForm.h:136-144, TESForm.cpp:1093-1105) guards 100% of active accesses to TESForm::allForms across all 5 files: TESForm.cpp:1113,1126,1440,1609; TESDataHandler.cpp:739,824,837,1260,1627,2007,2695,4178; OBSE/Commands_Game.cpp:1071; TESObjectANIO.cpp:49; TESObjectREFR.cpp:4963. The unlocked #else blocks (e.g. TESForm.cpp:1617-1627) are compiled out on VIBLIVION (FP-003)."
    },
    {
      "lead_id": "L-w7-1b42-06",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-82",
      "kill_proof": "The 0xFFxxxxxx exhaustion infinite spin in pDataHandler->GetNextIDUnlocked() called from TESForm::TESForm() (TESForm.cpp:1610, TESDataHandler.cpp:1606-1620) is already tracked by S-82 (COVERED_BY_OPEN_PR(#71)). In the active #ifdef VIBLIVION path (TESForm.cpp:1609-1615), ScopedAllFormsLock is held cleanly without calling SetFormID(0x800, true) (SetFormID(0x800, true) is in the dead #else branch per FP-003), and `if (uiNextID <= 0x7FF)` is mathematically unreachable because every write to TESDataHandler::iNextID is >= 0x800 or >= 0xFF000800 (TESDataHandler.cpp:394,397,461,866,1143,2090; TESSaveLoadGame.cpp:7438)."
    },
    {
      "lead_id": "L-w7-1b42-07",
      "status": "KILLED_STAGE2",
      "reason": "DEAD_CODE",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "TESForm::CompressSaveBuffer() (TESForm.cpp:1776-1818) has only 2 callers codebase-wide: TESObjectLAND::Save() (TESLand.cpp:1108) and TESPathGrid::Save() (TESPathGrid.cpp:507). Both are Construction-Set .esp record writers unreachable in Oblivion64.exe: TESSaveLoadGame::SaveCreatedBaseObjects (TESSaveLoadGame.cpp:2255-2257) strictly filters `if (!pbound && !pspell) continue;` (neither TESObjectLAND nor TESPathGrid inherits TESBoundObject or SpellItem), and TESDataHandler::SaveForm (TESDataHandler.cpp:790) requires non-null pActiveFile (always null in game builds; only referenced by TESTopic::Save(TESFile*)). Both callers also always write >= 30 bytes before calling CompressSaveBuffer(), never < 13."
    },
    {
      "lead_id": "L-w7-1b42-08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "TESForm* is a trivial pointer type with no destructor (MSVC x64 emits zero array cookie for `new TESForm*[m_uiMaxSize]` at TESForm.cpp:1373), and SDK/BSMemory/MemoryHeap.cpp:242-281 defines global `operator new[]` identically to `operator new` (`g_formHeap.Allocate(Size, 1)`) and `operator delete` identically to `operator delete[]` (`g_formHeap.Free(Ptr)`). Both `--guard-heap 1` (GuardHeap::Alloc/Free, :960,1007) and `--guard-heap 2` (CanaryHeap::Alloc/Free, :962,1009) dispatch through the same allocator with no array/scalar distinction; non-crashing on Windows x64 Oblivion64.exe (latent C++ UB only under ASan/external allocators)."
    },
    {
      "lead_id": "L-w7-1b42-10",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "In Oblivion64.exe, the sole reachable caller of StartForm/AddChunk/CloseForm/FreeFormBuffer is TESSaveLoadGame::SaveCreatedBaseObjects (TESSaveLoadGame.cpp:2220-2285), which runs strictly single-threaded on the Main Thread during SaveGame (FP-002 rules out concurrency) and only serializes small fixed subrecords for player-created TESBoundObject/SpellItem/EnchantmentItem forms (cannot approach 4 GiB UInt32 wrap). All callers of 1-arg AddChunk(CHUNK_ID) (ExtraDataList.cpp:1697; TESObjectREFR.cpp:2479; TESRace.cpp:940-953) are CS-only dead code in Oblivion64.exe, and MSVC memcpy(dst, NULL, 0) is a safe no-op."
    },
    {
      "lead_id": "L-w7-1b42-12",
      "status": "KILLED_STAGE2",
      "reason": "DEAD_CODE",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "TESForm::CreateDuplicateForm (TESForm.cpp:1515-1531) has zero external callers anywhere in Oblivion64.exe. All 27 codebase references are virtual definitions and mutual recursive calls among TESForm, TESObjectLAND, TESObjectCELL, TESObjectREFR, TESPathGrid, TESRoad, and TESWorldSpace (CS editor-only dead code). OBSE CloneForm (OBSE/Commands_Inventory.cpp:380-392) invokes TESDataHandler::CreateFormOfType + clone->Copy(formToClone) directly and never calls CreateDuplicateForm."
    },
    {
      "lead_id": "L-w7-1b42-13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "On 81c0ecd, TESFile::ReadFormHeader (TESFile.cpp:803) does not remap GRUP label `flags` from file-local master index to runtime compile index, so FormIDMatchesWithoutIndex (TESForm.cpp:1424-1429) intentionally masks the top byte for BelongsInGroup group pruning; TESFile::FindForm (TESFile.cpp:1518-1525) still verifies the exact full 32-bit `m_currentform.iFormID == ifileformid` (:1523) before matching a form, so cross-plugin low-24-bit collisions cannot return the wrong record. GetModIndex()/IsCloned() (TESForm.h:358-363, under #ifdef VIBLIVION_OBSE, not TES4_OBSE) are exact for 81c0ecd's 8-bit cCompileIndex (0x00..0xFE, 0xFF created; CompileFiles rejects >= 0xFF per S-74). PR #71 updates these strictly as part of its new 20-bit PluginFormID expansion."
    },
    {
      "lead_id": "L-w7-1b42-14",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "Every reachable caller of TESForm::SetFormID(aiID, true) where `this->iFormID != 0` executes while `pDataHandler != nullptr` (at TESDataHandler.cpp:486 inside TESDataHandler::TESDataHandler(), `skill[i].iFormID == 0`, so `if (abUpdateFile && this->iFormID)` at TESForm.cpp:1444 is false and skips pDataHandler->RemoveIDFromDataHandler; PathBuilder.cpp:374-375 calls SetTemporary() first so `!GetTemporary()` at :1437 is false). External-ID callers pre-check or clear collisions (TESDataHandler.cpp:1261-1275; SpectatorPackage.cpp:267; TESSaveLoadGame.cpp:6073)."
    }
  ],
  "survived_packets": [
    "PKT-w71b42-01",
    "PKT-w71b42-02",
    "PKT-w71b42-03",
    "PKT-w71b42-04"
  ],
  "ripple_checks": [
    {
      "ripple_id": "RIP-171",
      "status": "SAFE",
      "ref": "No new defect at TESForm.cpp:1610 beyond parent S-82 (COVERED_BY_OPEN_PR(#71)): TESForm::TESForm (TESForm.cpp:1609-1615) holds ScopedAllFormsLock cleanly around GetNextIDUnlocked() without nested SetFormID recursion (SetFormID(0x800, true) is in the dead #else branch), and uiNextID <= 0x7FF is unreachable (all iNextID writes are >= 0x800 or >= 0xFF000800). Sibling callers TESSaveLoadGame.cpp:4356 and EffectSetting.cpp:209 also call GetNextID() cleanly without nested locking."
    }
  ],
  "new_ripples": [
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/TESShared/TESObjectDOOR.cpp:318-335 (TESObjectDOOR::InitItem)",
      "reason": "AddCompileIndex(tempint, GetFile(-1)) mutates tempint in-place before the unresolved else-branch calls plastlist->Remove((TESForm*)(uintptr_t)tempint); any unresolved 2nd+ TNAM entry whose top byte changed (including 0 via PKT-w71b42-02 or any non-zero unresolved FormID in a non-zero compile-index plugin) never matches plist->m_item and spins in an infinite loop at startup.",
      "parent_pkt": "PKT-w71b42-02"
    },
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/TESShared/TESSaveLoadGame.cpp:758,846,1717,1723 (SaveStats::PrintStats, TESSaveLoadGame::LoadForm, TESSaveLoadGame::LoadGame)",
      "reason": "Passes unvalidated 1-byte .ess header.cFormType / bufferHeader.cFormType (0..255) directly into TESForm::GetFormTypeString() without < 0x45 validation, triggering OOB .data read and 0xC0000005 in Warning/sprintf on cFormType >= 69.",
      "parent_pkt": "PKT-w71b42-04"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/TESShared/TESCreature.cpp:131,139; TESClass.cpp:118; TESObjectWEAP.cpp:91; TESObjectMISC.cpp:72; TESNPC.cpp:778",
      "reason": "Unclamped `_alloca(apFile->GetChunkSize())` on plugin EDID/NAM0/NAM1 subrecords (horizontal sibling of PKT-w71b42-01 and S-104); XXXX-prefixed chunks >= 1 MB overflow thread stack immediately.",
      "parent_pkt": "PKT-w71b42-01"
    }
  ]
}
```

---

## EVIDENCE_PACKET: PKT-w71b42-01

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71b42-01`
- **Slice / Audit Unit:** `AU-1B-4-2` (`TESForm.h`, `TESForm.cpp`)
- **Source Leads:** `L-w7-1b42-01` (merged with `L-w7-1b42-02`)
- **Primary Location:** `src/TESShared/TESForm.cpp:1645-1711` (`TESForm::LoadData`)
- **Rule / Severity:** `PB-004` (`CRITICAL`)
- **Invariant Axes:** `BUFFER_ARITHMETIC`
- **PR Relation:** `NONE` (PR `#71` modifies `TESForm.cpp` only at `GetFile`, `FormIDMatchesWithoutIndex`, `AddCompileIndex`, `FormSourceFileIndex`, `ClearFiles`, `SetFile`; does not touch `TESForm::LoadData`)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from `G-176`/`S-76` (`TESFile::ReadChunkHeader` overflowing `UInt32 tempint` when `'XXXX'` itself has `length > 4` — here `'XXXX'` is valid `length == 4`), distinct from `S-77` (`LoadTESInfo`/`ConstructObject`), and distinct from `S-104` (`TESObjectCELL::Load` `EDID`).

### (2) Defect Claim & Violated Invariant
`TESForm::LoadData(TESFile* apFile, void* apData, UInt16 asSize)` (`TESForm.cpp:1645-1711`, called by 29 form loaders including `TESCreature::Load`, `TESObjectWEAP::Load`, `TESObjectMISC::Load`, `TESClass::Load`, `TESLight::Load`, `TESEffectShader::Load`) commits two compounding stack-buffer defects on plugin `DATA` subrecords:

1. **CRITICAL — `UInt16` Truncation of `XXXX`-Prefixed `DATA` Size -> `_alloca(0)` + Unbounded 64 KB+ Stack Buffer Overflow (`:1647-1650`):**
   - `TESFile::GetChunkSize()` returns `UInt32 m_actualChunkSize` (`TESFile.h:81`), which `TESFile::ReadChunkHeader()` (`TESFile.cpp:971-978`) sets to an arbitrary 32-bit value from a valid 4-byte `'XXXX'` subrecord preceding `'DATA'`.
   - `TESForm::LoadData` narrows it to `UInt16 sSize = apFile->GetChunkSize();` (`:1647`), allocates `UInt8* pData = (UInt8*)_alloca(sSize);` (`:1649`), and calls `apFile->GetChunkData(pData, sSize);` (`:1650`).
   - When `m_actualChunkSize` is any non-zero multiple of `65,536` (e.g., `0x00010000` = 65,536 bytes): `sSize` wraps to **`0`**, `_alloca(0)` returns a **0-byte** stack pointer, and `GetChunkData(pData, 0)` skips `if (maxSize && m_actualChunkSize > maxSize)` (`TESFile.cpp:866`) because `maxSize == 0`, falling straight into `TESFile_ReadRaw(m_pFile, pdata, 0x10000)` (`TESFile.cpp:919`) or `memcpy(pdata, pDecompressedFormBuffer + ichunkoffset, 0x10000)` (`TESFile.cpp:935`) — smashing 65,536+ bytes directly across `TESForm::LoadData`'s stack frame, `/GS` cookie, and return address (`0xC0000409` / `0xC0000005`).

2. **HIGH — Truncated `DATA` Subrecord Stack OOB Reads (`:1661-1710`):**
   - After copying `min(sSize, asSize)` into `apData`, the trailing component deserializers (`TESValueForm` +4, `TESHealthForm` +4, `TESWeightForm` +4, `TESQualityForm` +4, `TESAttackDamageForm` +2) only test `sOffset < sSize` rather than `sOffset + width <= sSize`, reading up to 3 bytes past `_alloca(sSize)` whenever a `DATA` chunk is truncated mid-field (e.g. `TESObjectMISC` with `sSize == 1` or `5`, or `TESObjectWEAP` with `sSize == 17`).
   - Worse, `if (pAttributes)` (`:1709-1710`) has **no bounds check at all** and unconditionally executes `pAttributes->UpdateComponentValues(pData + sOffset)` (`TESAttributes.cpp:88`: `memcpy(cAttribute, attributes, 8)`). `TESCreature` inherits `TESActorBase` -> `TESAttributes` (`TESCreature.h:47`, `TESActorBase.h:27`) and calls `LoadData(apFile, &this->Data.eType, 6)` (`TESCreature.cpp:127`) with no chunk-size check; on any `CREA` `DATA` subrecord of `< 16` bytes (even `sSize == 0` -> `_alloca(0)`), `UpdateComponentValues(pData + 6)` reads 8 bytes of uninitialized stack memory past `pData` into the creature's attributes.

### (3) Verbatim Primary & Multi-Hop Code Slices from `var\audit_tree\`

**Primary — `src/TESShared/TESForm.cpp:1645-1711`:**
```cpp
void TESForm::LoadData(TESFile* apFile, void* apData, UInt16 asSize)
{
    UInt16 sSize = apFile->GetChunkSize();
    UInt16 sOffset = asSize;
    UInt8* pData = (UInt8*)_alloca(sSize);
    apFile->GetChunkData(pData, sSize);
    memcpy(apData, pData, sSize < asSize ? sSize : asSize);
    TESUsesForm* pUses = dynamic_cast<TESUsesForm*>(this);
    TESValueForm* pValue = dynamic_cast<TESValueForm*>(this);
    TESHealthForm* pHealth = dynamic_cast<TESHealthForm*>(this);
    TESWeightForm* pWeight = dynamic_cast<TESWeightForm*>(this);
    TESQualityForm* pQuality = dynamic_cast<TESQualityForm*>(this);
    TESAttackDamageForm* pAttack = dynamic_cast<TESAttackDamageForm*>(this);
    TESAttributes* pAttributes = dynamic_cast<TESAttributes*>(this);
    UInt32 ivalue;
    float fvalue;
    UInt16 svalue;
    if (pUses && sOffset < sSize)
    {
        pUses->SetFormUses(pData[sOffset]);
        sOffset += 1;
    }
    if (pValue && sOffset < sSize)
    {
        ivalue = *(UInt32*)(pData + sOffset);
        sOffset += 4;
        pValue->SetFormValue(ivalue);
    }
    if (pHealth && sOffset < sSize)
    {
        ivalue = *(UInt32*)(pData + sOffset);
        sOffset += 4;
        pHealth->SetFormHealth(ivalue);
    }
    if (pWeight && sOffset < sSize)
    {
        char pTemp[4];
        memcpy(pTemp, pData + sOffset, 4);
        fvalue = *(float*)pTemp;
        sOffset += 4;
        pWeight->SetFormWeight(fvalue);
    }
    if (pQuality && sOffset < sSize)
    {
        char pTemp[4];
        memcpy(pTemp, pData + sOffset, 4);
        fvalue = *(float*)pTemp;
        sOffset += 4;
        pQuality->SetFormQuality((UInt8)fvalue);
    }
    if (pAttack && sOffset < sSize)
    {
        svalue = *(UInt16*)(pData + sOffset);
        sOffset += 2;
        pAttack->SetAttackDamage(svalue);
    }
    if (pAttributes)
        pAttributes->UpdateComponentValues(pData + sOffset);
}
```

**Multi-Hop Callee 1 — `src/TESShared/TESFile.h:81`:**
```cpp
    UInt32 GetChunkSize() { return m_actualChunkSize; }
```

**Multi-Hop Callee 2 — `src/TESShared/TESFile.cpp:855-867, 917-938, 970-978`:**
```cpp
bool TESFile::GetChunkData(void* pdata, UInt32 maxSize)
{
    if (!m_actualChunkSize)
        return true;
    ...
    if (maxSize && m_actualChunkSize > maxSize)
    { ... }
    if (!IsCurrentFormCompressed())
    {
        m_chunkoffset = TESFile_ReadRaw(m_pFile, pdata, m_actualChunkSize);
        ...
    }
    else
    {
        UInt32 ichunkoffset = m_formoffset + 6;
        if (!pDecompressedFormBuffer)
            DecompressCurrentForm();
        memcpy(pdata, (char*)pDecompressedFormBuffer + ichunkoffset, m_actualChunkSize);
        m_chunkoffset = m_actualChunkSize;
    }
    return true;
}

// In TESFile::ReadChunkHeader():
    m_currentchunkID = (CHUNK_ID)(tempchunk.chunk);
    m_actualChunkSize = tempchunk.length;
    if (tempchunk.chunk == 'XXXX')
    {
        UInt32 tempint = 0;
        GetChunkData(&tempint, 0);
        NextChunk();
        m_actualChunkSize = tempint;
    }
```

**Multi-Hop Callee 3 — `src/TESShared/TESAttributes.cpp:86-90`:**
```cpp
UInt32 TESAttributes::UpdateComponentValues(void* attributes)
{
    memcpy(cAttribute, attributes, sizeof(cAttribute));
    return 8;
}
```

**Multi-Hop Callers — `src/TESShared/TESCreature.cpp:124-128`, `src/TESShared/TESObjectWEAP.cpp:84-88`, `src/TESShared/TESObjectMISC.cpp:65-69`:**
```cpp
// TESCreature.cpp:124-128 (inherits TESActorBase -> TESAttributes, TESHealthForm; plus TESAttackDamageForm)
        switch (chunkid)
        {
        case 'ATAD':
            LoadData(apFile, &this->Data.eType, 6);
            break;

// TESObjectWEAP.cpp:84-88
        switch (chunkid)
        {
        case 'ATAD':
            LoadData(apFile, &data, 0x10);
            break;

// TESObjectMISC.cpp:65-69
        switch (chunkid)
        {
        case 'ATAD':
            LoadData(apFile, 0, 0);
            break;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead Preprocessor Branch):** Neither `TESForm::LoadData`, `TESFile::GetChunkData`, `TESFile::ReadChunkHeader`, nor the 29 `LoadData` callers are under `#ifdef XENON` / `TES_CS` / `#if 0`. All compile and execute unconditionally during plugin loading in `Oblivion64.exe`.
- **`FP-004` (Caller-Enforced Invariant):** Only `TESNPC::Load` (`TESNPC.cpp:752-764`) validates `apFile->GetChunkSize() - GetDataSizeAdded() == 0x15 || 0x17`. The remaining 28 callers (including `TESCreature::Load`, `TESObjectWEAP::Load`, `TESObjectMISC::Load`, `TESClass::Load`, `TESLight::Load`, `TESEffectShader::Load`) pass `apFile` straight into `LoadData` with zero size validation.
- **`FP-006` (Intentional 32-bit values):** `m_actualChunkSize` is 32-bit to support `XXXX` chunks; narrowing to `UInt16 sSize` discards the high 16 bits and turns `0x10000` into `maxSize == 0` (the sentinel for "unlimited read" in `GetChunkData`).
- **`FP-001/002/005/007..013`:** Not applicable.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Generate a minimal active `.esp` (header `TES4` + single `GRUP(MISC)` containing one `MISC` record with `EDID="TestOverflow"`, followed by a valid 4-byte `XXXX` subrecord with `length=4` and payload `uint32(0x00010000)`, followed by a `DATA` subrecord with `length=0` and `65,536` bytes of `0x41` payload).
2. Enable the `.esp` in `Plugins.txt` and launch `Oblivion64.exe` (no special flags or `--guard-heap` needed).
3. During startup `CompileFiles` -> `TESObjectMISC::Load` -> `TESForm::LoadData`, `sSize` wraps to `0`, `_alloca(0)` returns `RSP`, and `TESFile::GetChunkData(pData, 0)` reads 65,536 bytes of `0x41` onto the stack, deterministically crashing with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) or `0xC0000005`.
4. (Secondary truncated-`DATA` check: a minimal `.esp` containing a `CREA` record with a 0-byte `DATA` subrecord reaches `TESCreature::Load` -> `LoadData(apFile, &Data.eType, 6)` -> `TESAttributes::UpdateComponentValues(pData + 6)`, populating the creature's 8 attributes with uninitialized stack bytes.)

---

## EVIDENCE_PACKET: PKT-w71b42-02

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71b42-02`
- **Slice / Audit Unit:** `AU-1B-4-2` (`TESForm.h`, `TESForm.cpp`)
- **Source Leads:** `L-w7-1b42-09`
- **Primary Location:** `src/TESShared/TESForm.cpp:1454-1468` (`TESForm::AddCompileIndex`)
- **Rule / Severity:** `PB-006` (`MEDIUM`)
- **Invariant Axes:** `MOD_LIMITS`
- **PR Relation:** `COVERED_BY_OPEN_PR(#71)` (PR `#71` replaces `if ((aiID == 0 || aiID > 0x7FF) && apFile)` with `if (aiID > 0x7FF && apFile) aiID = apFile->ResolveFileFormID(aiID);`)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Not present in `G-154..G-183` or `S-1..S-108`.

### (2) Defect Claim & Violated Invariant
`TESForm::AddCompileIndex(UInt32& aiID, TESFile* apFile)` (`TESForm.cpp:1454-1468`) explicitly includes `aiID == 0` in its compile-index remapping predicate:
```cpp
if ((aiID == 0 || aiID > 0x7FF) && apFile)
```
When `apFile` is a standalone `.esp` with no masters (`apFile->GetIndexFile(1) == nullptr`) or a plugin whose first master (`GetIndexFile(1)`) has non-zero compile index `M > 0`, passing a null FormID (`aiID == 0`) erroneously rewrites `0` into `(apFile->GetCompileIndex() << 24)` or `(M << 24)` (e.g., `0x01000000` / `0x02000000`) instead of preserving `0`.

Multiple callers pass raw subrecord FormIDs into `AddCompileIndex` without a pre-check for `0`:
1. **`TESObjectDOOR::InitItem()` (`TESObjectDOOR.cpp:318-335`):** If a door in a standalone `.esp` has a valid `TNAM` followed by a null `TNAM` (`0x00000000`), `AddCompileIndex(tempint, GetFile(-1))` mutates `tempint` from `0` to `0x01000000`, `GetFormByNumericID(0x01000000)` returns `nullptr`, and `plastlist->Remove((TESForm*)(uintptr_t)tempint)` searches for `0x01000000` instead of `0`, leaving the node in `RandomTeleports` and **hanging `Oblivion64.exe` in an infinite `while (plist)` loop at startup**.
2. **`EffectItem::Load` (`Magic/EffectItem.cpp:562`):** Stores the corrupted non-zero FormID `0x01000000` into `pScriptEffectData->iScriptID` when `SCIT` script ID is `0`.
3. **`TESWeather::Load` (`TESWeather.cpp:129`), `TESTopicInfo::Load` (`TESTopicInfo.cpp:838`), `EffectSetting::InitItem` (`Magic/EffectSetting.cpp:353`), `TESTopic::Load` (`TESTopic.cpp:516`):** All persist the corrupted non-zero `(compileIndex << 24)` FormID when the subrecord field is `0`.

*(Note: The secondary Stage-1 note about unchecked `pSaveLoadGame` is dormant by `FP-004` because `pSaveLoadGame` is constructed before `CompileFiles`; the actual defect is the `aiID == 0` corruption fixed by PR `#71`.)*

### (3) Verbatim Primary & Multi-Hop Code Slices from `var\audit_tree\`

**Primary — `src/TESShared/TESForm.cpp:1454-1468`:**
```cpp
void TESForm::AddCompileIndex(UInt32& aiID, TESFile* apFile)
{
    if (pSaveLoadGame->GetLoadingCreatedBaseObjects())
    {
        aiID = pSaveLoadGame->ConvertNumericID(aiID);
        return;
    }
    if ((aiID == 0 || aiID > 0x7FF) && apFile)
    {
        TESFile* pMaster = apFile->GetIndexFile((aiID >> 24) + 1);
        if (pMaster)
            aiID = (pMaster->GetCompileIndex() << 24) | (aiID & 0xFFFFFF);
        else
            aiID = (apFile->GetCompileIndex() << 24) | (aiID & 0xFFFFFF);
    }
}
```

**Multi-Hop Caller 1 (Startup Infinite Loop) — `src/TESShared/TESObjectDOOR.cpp:315-341`:**
```cpp
        while (plist)
        {
            if (plist->IsEmpty())
                break;
            UInt32 tempint = (UInt32)(uintptr_t)plist->m_item;
            AddCompileIndex(tempint, GetFile(-1));
            TESForm* pform = TESForm::GetFormByNumericID(tempint);
            if (pform)
            {
                plist->m_item = pform;
                plastlist = plist;
                plist = plist->m_pkNext;
            }
            else
            {
                Warning("Could not find RandomTeleport (%08X) for Door '%s' (%08X).",
                             tempint, GetFormEditorID(), GetFormID());
                if (plastlist)
                {
                    plastlist->Remove((TESForm*)(uintptr_t)tempint);
                    plist = plastlist->m_pkNext;
                }
                else
                    plist->RemoveHead();
            }
        }
```

**Multi-Hop Caller 2 (Stored Corrupted FormID) — `src/TESShared/Magic/EffectItem.cpp:555-566`:**
```cpp
                        UInt32 auiData[4];
                        memset(auiData, 0, sizeof(auiData));
                        apFile->GetChunkData(auiData, 0x10);
                        pScriptEffectData->iMagicSchool = (MagicSystem::School)auiData[1];
                        pScriptEffectData->iScriptID = auiData[0];
                        pScriptEffectData->iVisualsEffectID = (MagicSystem::EffectID)auiData[2];
                        pScriptEffectData->bHostile = *(bool*)&auiData[3];
                        TESForm::AddCompileIndex(pScriptEffectData->iScriptID, apFile);
```

**PR `#71` Fix Verification (`pr_diff_AU-1B-4-2.txt:57-70`):**
```diff
-    if ((aiID == 0 || aiID > 0x7FF) && apFile)
-    {
-        TESFile* pMaster = apFile->GetIndexFile((aiID >> 24) + 1);
-        if (pMaster)
-            aiID = (pMaster->GetCompileIndex() << 24) | (aiID & 0xFFFFFF);
-        else
-            aiID = (apFile->GetCompileIndex() << 24) | (aiID & 0xFFFFFF);
-    }
+    if (aiID > 0x7FF && apFile)
+        aiID = apFile->ResolveFileFormID(aiID);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Active code compiled into `Oblivion64.exe` (no `#ifdef XENON`/`TES_CS`).
- **`FP-004`:** While some callers guard `if (id)` before calling `AddCompileIndex` (e.g., `TESLoadScreen.cpp:115`, `TESIdleForm.cpp:352`), multiple callers do not (`TESObjectDOOR.cpp:319`, `EffectItem.cpp:562`, `TESWeather.cpp:129`, `TESTopicInfo.cpp:838`, `EffectSetting.cpp:353`, `TESLand.cpp:812`, `ExtraDataList.cpp:2229,2239,2249`).
- **`FP-006`:** Remapping null `0x00000000` into a non-zero plugin FormID `0x01000000` is strictly a FormID resolution bug (and explicitly fixed by PR `#71`).
- **`FP-001/002/005/007..013`:** Not applicable.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Create a minimal standalone `.esp` (zero `MAST` subrecords, loaded at compile index `>= 1`) containing one `DOOR` record with two `TNAM` subrecords: first `0x0000003C` (valid default `Tamriel` worldspace or any valid FormID so `plastlist` becomes non-null), second `0x00000000` (null FormID).
2. Enable the `.esp` in `Plugins.txt` and launch `Oblivion64.exe` with a 15-second timeout.
3. During startup `CompileFiles` -> `TESObjectDOOR::InitItem()`, `AddCompileIndex` rewrites `0` -> `0x01000000`, `plastlist->Remove((TESForm*)0x01000000)` fails to unlink the `0` node, and `Oblivion64.exe` hangs indefinitely inside `TESObjectDOOR::InitItem` (contrast PR `#71`, where `AddCompileIndex` leaves `tempint == 0` intact and `Remove(0)` exits cleanly).

---

## EVIDENCE_PACKET: PKT-w71b42-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71b42-03`
- **Slice / Audit Unit:** `AU-1B-4-2` (`TESForm.h`, `TESForm.cpp`)
- **Source Leads:** `L-w7-1b42-11`
- **Primary Location:** `src/TESShared/TESForm.cpp:1537-1552` (`TESForm::GetFormTypeFromFormString`)
- **Rule / Severity:** `PB-008` (`HIGH`)
- **Invariant Axes:** `CONCURRENCY_LOCKFREE`
- **PR Relation:** `NONE` (PR `#71` does not modify `TESForm::GetFormTypeFromFormString`)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Not present in `G-154..G-183` or `S-1..S-108`.

### (2) Defect Claim & Violated Invariant
`TESForm::GetFormTypeFromFormString(UInt32 aiFormString)` (`TESForm.cpp:1537-1552`) caches the last looked-up fourCC and enum result in two **unsynchronized, non-atomic function-local static variables** (`static ENUM_FORM_ID lasttype;` and `static UInt32 ilastformstring;`), written in the order:
```cpp
lasttype = (ENUM_FORM_ID)i;
ilastformstring = aiFormString;
```
Contrary to any single-thread assumption, `GetFormTypeFromFormString` is actively invoked concurrently by **both** the `IOManager` background worker thread and the Main Thread during normal exterior gameplay:
- **Worker Thread (`IOManager`):** `TES::CheckGrid` (`TES.cpp:4037-4042,4115-4128`) submits `ExteriorCellLoaderTask` to `pIOManager->AddTask(...)` (`ExteriorCellLoader.cpp:555-558`). The `IOManager` thread runs `ExteriorCellLoaderTask::Run()` (`:459-462`) -> `ExteriorCellLoader::LoadCellData()` (`:653,667,672`) -> `TESWorldSpace::LoadCell()` (`TESWorldSpace.cpp:2539-2571`) -> `TESObjectCELL::LoadTempDataFromFile()` (`TESObjectCELL.cpp:5105`) / `TESFile::GetTESForm()` (`TESFile.cpp:1362`) / `TESObjectLAND::LoadVertices()` (`TESLand.cpp:3022`) / `TESPathGrid::LoadGrid()` (`TESPathGrid.cpp:514`).
- **Main Thread (simultaneously, outside `s_kLoadCellMutex`):** Runs `TESTopicInfo::GetResponseText()` (`TESTopicInfo.cpp:324-327`), `TESQuestStage::GetLogEntry()` (`TESQuestStage.cpp:253-259`), `TESDescription::GetDescription()` (`TESDescription.cpp:134`), `TESObjectCELL::LoadTempData()` (interior cells / direct calls), `TESObjectLAND::LoadVertices()`, and `TESFile::LoadForm()` (`TESFile.cpp:1420`) — all calling `TESFile::GetTESForm()` -> `TESForm::GetFormTypeFromFormString()`.

**Exact Torn-Read Failure Mechanism:**
1. Suppose `ilastformstring == 'REFR'` and `lasttype == REFR_ID (49)`.
2. Worker thread calls `GetFormTypeFromFormString('LAND')`: misses cache, scans to `i = 54 (LAND_ID)`, executes `lasttype = LAND_ID` (`:1546`).
3. Before worker executes `ilastformstring = 'LAND'` (`:1547`), Main Thread calls `GetFormTypeFromFormString('REFR')` (or vice versa while Main Thread looks up `'INFO'`/`'CELL'`/`'QUST'`):
   - Evaluates `if (aiFormString == ilastformstring)` (`'REFR' == 'REFR'` -> **TRUE**!).
   - Immediately executes `return lasttype;` -> **returns `LAND_ID (54)` for `'REFR'`!**
4. **Consequences:**
   - Inside `TESFile::LoadForm` (`TESFile.cpp:1420`): `apForm->cFormType = (UInt8)GetTESForm();` permanently corrupts a live form's `cFormType` (causing wrong virtual/switch dispatch and save corruption).
   - Inside `TESObjectCELL::LoadTempDataFromFile` (`TESObjectCELL.cpp:5105-5107`): if a concurrent `'INFO'`/`'CELL'` lookup causes `GetFormTypeFromFormString('REFR')` to return a non-cell-child type, `if (!IsFormTypeCellChild(ucType)) break;` silently aborts loading all remaining references, terrain, and pathgrid in the exterior cell.
   - Inside `TESObjectCELL::Load` / `TESLand::Load` / `TESPathGrid::Load` / `TESTopicInfo::GetResponseText`: fails the `GetTESForm() != EXPECTED_ID` check and drops cell/terrain/dialogue loads.

*(Note: The secondary Stage-1 note on `bEnumStringsChecked` at `TESForm.cpp:1566` is safe because the first `TESForm` is constructed single-threaded on the Main Thread during `TESDataHandler::TESDataHandler` before any worker thread starts.)*

### (3) Verbatim Primary & Multi-Hop Code Slices from `var\audit_tree\`

**Primary — `src/TESShared/TESForm.cpp:1537-1552`:**
```cpp
ENUM_FORM_ID TESForm::GetFormTypeFromFormString(UInt32 aiFormString)
{
    static ENUM_FORM_ID lasttype;
    static UInt32 ilastformstring;
    if (aiFormString == ilastformstring)
        return lasttype;
    for (SInt32 i = 0; i < 69; i++)
    {
        if (formEnumString[i].iFormString == aiFormString)
        {
            lasttype = (ENUM_FORM_ID)i;
            ilastformstring = aiFormString;
            return (ENUM_FORM_ID)i;
        }
    }
    return NO_FORM;
}
```

**Multi-Hop Worker Path — `src/TESShared/ExteriorCellLoader.cpp:459-463, 555-558, 647-673`:**
```cpp
void ExteriorCellLoaderTask::Run()
{
    pLoader->LoadCellData(pCellData);
    pCellData->pCell->QueueReferences();
}

// In ExteriorCellLoader::QueueCellLoad():
    NiPointer<ExteriorCellLoaderTask> sptask = new ExteriorCellLoaderTask(this, pcelldata);
    UInt32 uiKey = TESWorldSpace::GetKeyForCellCoord(aiCellX, aiCellY);
    QueuedCellMap.SetAt(uiKey, sptask, true);
    ((IOManager*)pIOManager)->AddTask((BSTask<__int64 >*)(ExteriorCellLoaderTask*)sptask);

// In ExteriorCellLoader::LoadCellData():
void ExteriorCellLoader::LoadCellData(EXTERIOR_CELL_DATA* apCellData)
{
    if (!apCellData)
        return;
    if (!apCellData->pCell)
    {
        apCellData->pCell = apCellData->pWorld->LoadCell(apCellData->iX, apCellData->iY);
        ...
    }
    apCellData->pCell->Load3D();
    TESObjectLAND* pLand = apCellData->pCell->GetLand();
    if (pLand)
    {
        pLand->LoadVertices(true);
        pLand->DrawLandBorder(tes->bShowLANDborders);
    }
    TESPathGrid* pPathGrid = apCellData->pCell->GetPathGrid();
    if (pPathGrid)
        pPathGrid->LoadGrid();
    apCellData->bDone = true;
}
```

**Multi-Hop Call Sites (Worker + Main Thread) — `src/TESShared/TESFile.cpp:1352-1363, 1418-1427` & `src/TESShared/TESObjectCELL.cpp:5103-5112`:**
```cpp
// TESFile.cpp:1352-1363
ENUM_FORM_ID TESFile::GetTESForm()
{
    if (!m_currentform.form)
    {
        if (!ReadFormHeader())
            return NO_FORM;
        m_currentchunkID = NO_CHUNK;
        m_actualChunkSize = 0;
        ReadChunkHeader();
    }
    return TESForm::GetFormTypeFromFormString(m_currentform.form);
}

// TESFile.cpp:1418-1427
void TESFile::LoadForm(TESForm* apForm)
{
    apForm->cFormType = (UInt8)GetTESForm();
    ...
}

// TESObjectCELL.cpp:5103-5112 (TESObjectCELL::LoadTempDataFromFile)
    while (pCurrent)
    {
        UInt8 ucType = TESForm::GetFormTypeFromFormString(pCurrent->form);
        if (!IsFormTypeCellChild(ucType))
            break;
        UInt32 iid = apFile->GetFormData()->iFormID;
        TESForm* pcurrform = TESForm::GetFormByNumericID(iid);
        bool bmovedReference = pSaveLoadGame->HasReferenceMoved(this, dynamic_cast<TESObjectREFR*>(pcurrform), iid);
        if (!pcurrform && !bmovedReference && !pDataHandler->ConstructObject(apFile, false))
            bretval = false;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-002` (Single-Thread-Only):** Explicitly refuted. `TESFile::GetThreadSafeFile()` exists specifically so `IOManager` (`ExteriorCellLoaderTask::Run`) can read `.esm` records in parallel with the Main Thread. `TESWorldSpace::LoadCell`'s `s_kLoadCellMutex` (`TESWorldSpace.cpp:2542`) only serializes `LoadCell` against itself; it is NOT held during `pLand->LoadVertices` (`ExteriorCellLoader.cpp:667`), `pPathGrid->LoadGrid` (`:672`), `TESTopicInfo::GetResponseText` (`TESTopicInfo.cpp:324-327`), `TESQuestStage::GetLogEntry` (`TESQuestStage.cpp:253-259`), or `TESDescription::GetDescription` (`TESDescription.cpp:134`).
- **`FP-003`:** Active code compiled unconditionally on Windows x64 `Oblivion64.exe` (`OBLIVION_VERSION >= OBLIVION_1_2_0214` uses `ExteriorCellLoaderTask` on `IOManager`).
- **`FP-004`:** No caller acquires any lock guarding `TESForm::GetFormTypeFromFormString`.
- **`FP-001/005..013`:** Not applicable.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with uncapped FPS and 2-core CPU affinity (`0x3`) on an exterior save (e.g., outside Imperial City / Tamriel).
2. Run a rapid exterior cell-streaming `@repro` loop (`player.setpos` / high-speed movement across exterior cell boundaries so `TES::CheckGrid` continuously queues `ExteriorCellLoaderTask` jobs on `IOManager`) while simultaneously triggering main-thread `TESFile::GetTESForm()` calls on different form types (`INFO`/`QUST`/`BOOK` descriptions or `TESTopicInfo::GetResponseText` via NPC dialogue / quest journal updates).
3. Under a TSan/instrumentation check or assertion verifying `formEnumString[ret].iFormString == aiFormString` on return from `TESForm::GetFormTypeFromFormString`, the torn `lasttype`/`ilastformstring` read fires deterministically; at runtime it manifests as dropped exterior cell references/land/pathgrid or corrupted `TESForm::cFormType` warnings.

---

## EVIDENCE_PACKET: PKT-w71b42-04

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71b42-04`
- **Slice / Audit Unit:** `AU-1B-4-2` (`TESForm.h`, `TESForm.cpp`)
- **Source Leads:** `L-w7-1b42-15`
- **Primary Location:** `src/TESShared/TESForm.h:56-59, 160` (`GetFormTypeName`, `TESForm::GetFormTypeString(UInt32 aeType)`)
- **Rule / Severity:** `PB-004` (`HIGH`)
- **Invariant Axes:** `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`
- **PR Relation:** `NONE` (PR `#71` does not modify `TESForm.h:56,160` or the `cFormType` call sites in `TESSaveLoadGame.cpp:758,846,1717,1723`)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Not present in `G-154..G-183` or `S-1..S-108`.

### (2) Defect Claim & Violated Invariant
`TESForm::GetFormTypeString(UInt32 aeType)` (`TESForm.h:160`) and `GetFormTypeName(UInt32 type)` (`TESForm.h:56-59`) directly index the 69-element global table `FORM_ENUM_STRING formEnumString[69]` (`TESForm.cpp:334-404`, indices `0..68`, `sizeof(FORM_ENUM_STRING) == 24` bytes on x64 = 1,656 bytes total) with **zero upper-bound check**:
```cpp
static const char* GetFormTypeString(UInt32 aeType) { return formEnumString[aeType].pFormString; }
```
Multiple `.ess` save-loader paths pass an **unvalidated 1-byte `cFormType` (`UInt8`, `0..255`) read directly from disk** into `TESForm::GetFormTypeString(...)` and immediately pass the returned `const char*` as a `%s` argument to `Warning()` / `sprintf()`:
1. **`TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1443, 1714-1725`):** Reads `LoadFormHeader header` (12 bytes) from the `.ess` file, looks up `pform = TESForm::GetFormByNumericID(header.iFormID)`, sees `pform->GetFormType() != header.cFormType` (e.g., `50 != 255`), and calls `Warning("... %s ...", header.iFormID, TESForm::GetFormTypeString(header.cFormType), pform->GetFormTypeString())`.
2. **`TESSaveLoadGame::LoadForm` (`TESSaveLoadGame.cpp:842-847`):** Reads `BufferHeader bufferHeader` from queued save data and on `apForm->GetFormType() != bufferHeader.cFormType` calls `sprintf(pmessage, "... %s ...", ..., TESForm::GetFormTypeString(bufferHeader.cFormType), ...)`.
3. **`SaveStats::PrintStats` (`TESSaveLoadGame.cpp:754-759`):** Only checks `cformType == 0` and `cformType == 0x45`, passing `70..255` straight to `TESForm::GetFormTypeString(cformType)`.

When `cFormType` is in `69..255` (e.g. `0xFF`), `formEnumString[255].pFormString` reads an out-of-bounds 8-byte slot **4,464 bytes past the end of `formEnumString[69]`** in `.data` (unrelated non-pointer global data) and dereferences it inside `vsprintf`/`sprintf` `%s`, causing a **deterministic `0xC0000005` read access violation** on save load. (Note that two other callers in `TESDataHandler.cpp:611, 2333` already guard `aType < 0x45 ? TESForm::GetFormTypeString(aType) : ""`, confirming the `0x45` (69) ceiling and missing callee guard.)

*(Minor secondary note in `TESForm.h:489-504`: `bool g_bInGetFormEditorID` in `TESForm::GetFormEditorIDLength()` is also non-TLS/non-atomic, though its impact is limited to a rare false `0` length if `TESObjectREFR::GetFormEditorID()` logs a warning on `IOManager` concurrently with a main-thread call; the primary deterministic crash in this packet is the unchecked `formEnumString[aeType]` OOB read.)*

### (3) Verbatim Primary & Multi-Hop Code Slices from `var\audit_tree\`

**Primary — `src/TESShared/TESForm.h:27-33, 56-59, 160-163`:**
```cpp
struct FORM_ENUM_STRING
{
    UInt8 cFormID;          // 00. Name src: OR PDB
    char* pFormString;      // 04. Name src: OR PDB
    UInt32 iFormString;     // 08. Name src: OR PDB
};
...
inline const char* GetFormTypeName(UInt32 type)
{
    return formEnumString[type].pFormString;
}
...
    static const char* GetFormTypeString(UInt32 aeType) { return formEnumString[aeType].pFormString; }
    char* GetFormTypeString() const { return formEnumString[cFormType].pFormString; }
```

**Primary Array Bound — `src/TESShared/TESForm.cpp:334-336, 402-404`:**
```cpp
FORM_ENUM_STRING formEnumString[69] = {
    { 0, "NONE", 0 },
    ...
    { 67, "EFSH", 0 },
    { 68, "TOFT", 0 },
};
```

**Multi-Hop Unchecked `.ess` Sink 1 — `src/TESShared/TESSaveLoadGame.cpp:1439-1445, 1713-1726` (`TESSaveLoadGame::LoadGame`):**
```cpp
        LoadFormHeader header;
        {
            UInt32 componentSize = 1;
            pNewFile->BinaryRead(&header, 0xC, &componentSize, 1);
        }
...
            TESObjectREFR* pFormRef = dynamic_cast<TESObjectREFR*>(pform);
            if (pform && pform->GetFormType() != header.cFormType)
            {
                Warning("Load Error: Form with ID %08X was saved with form type %s, but currently has form type %s.  Its loading will be skipped.",
                    header.iFormID, TESForm::GetFormTypeString(header.cFormType), pform->GetFormTypeString());
                bvalid = false;
            }
            else if (pFormRef && !pFormRef->GetObjectReference())
            {
                Warning("Load Error: Reference with ID %08X and saved with form type %s has no bound object.  Its loading will be skipped.",
                    header.iFormID, TESForm::GetFormTypeString(header.cFormType));
                bvalid = false;
            }
```

**Multi-Hop Unchecked `.ess` Sink 2 — `src/TESShared/TESSaveLoadGame.cpp:838-851` (`TESSaveLoadGame::LoadForm`):**
```cpp
    BufferHeader bufferHeader;
    pSaveLoadGame->LoadGameData(&bufferHeader, 4);
    if (apForm->GetFormType() != bufferHeader.cFormType)
    {
        char pmessage[MAX_PATH];
        sprintf(pmessage, "Load Error: Form with ID %08X was saved with form type %s, but currently has form type %s.  Its loading will be skipped.",
        apForm->GetFormID(), TESForm::GetFormTypeString(bufferHeader.cFormType), apForm->GetFormTypeString());
        MessageHandler::pHandler->Assert(pmessage);
        m_pChanges->RemoveChanges(apForm->GetFormID(), true);
        m_pBuffer = 0;
        TESSaveLoadGame::SaveGameCriticalSection.Leave();
        return false;
    }
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Active code compiled unconditionally into `Oblivion64.exe`.
- **`FP-004`:** Explicitly refuted. `TESSaveLoadGame::LoadGame` (`:1717,1723`), `TESSaveLoadGame::LoadForm` (`:846`), and `SaveStats::PrintStats` (`:758`) perform **no** `< 0x45` bounds check on `header.cFormType` / `bufferHeader.cFormType` read directly from `.ess` files before passing them to `TESForm::GetFormTypeString()`.
- **`FP-001/002/005..013`:** Not applicable.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Copy any valid `.ess` save file (e.g., a fresh save from `Oblivion64.exe`).
2. Locate the first `LoadFormHeader` in the change-records table (e.g., FormID `0x00000014` `PlayerCharacter`, or any loaded form) and overwrite its 1-byte `cFormType` field (offset `+4` inside the 12-byte `LoadFormHeader`) with `0xFF` (`255`) — or sweep `0x45..0xFF` to hit an unmapped `.data` qword.
3. Load the modified `.ess` in standalone `Oblivion64.exe` (`load <save>`).
4. `TESSaveLoadGame::LoadGame` (`:1714-1717`) hits `pform->GetFormType() != header.cFormType`, indexes `formEnumString[255].pFormString` 4,464 bytes past `formEnumString[69]`, and crashes deterministically with `0xC0000005` inside `Warning` / `vsprintf` `%s`.