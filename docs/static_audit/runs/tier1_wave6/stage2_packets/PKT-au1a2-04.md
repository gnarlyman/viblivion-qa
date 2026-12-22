## EVIDENCE_PACKET: PKT-au1a2-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-04`
- **Merged Stage-1 Leads:** `["AU-1A-2-L06"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESFile.cpp:1211-1246` (`TESFile::LoadTESInfo`) & `src/TESShared/TESDataHandler.cpp:1468-1492` (`TESDataHandler::ConstructObject`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` edits `LoadTESInfo` at `case 'RDEH'` only; `MANC`/`MANS`/`TSAM` and `ConstructObject` `GMST`/`MGEF` are completely untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
1. **Unclamped `_alloca(GetChunkSize())` Stack Overflow (`0xC00000FD`):** `TESFile::LoadTESInfo()` (`case 'MANC'`/`CNAM` at `:1213`, `case 'MANS'`/`SNAM` at `:1227`) and `TESDataHandler::ConstructObject()` (`GMST` `:1472`, `MGEF` `:1482`) pass the 32-bit `GetChunkSize()` (extensible up to 4 GiB via an `'XXXX'` subrecord) directly to `_alloca()`. For `CNAM`/`SNAM`, `GetChunkData` clamps the read to `0x200` bytes, yet `_alloca` still commits the full untrusted 32-bit size on the 1 MB Windows thread stack.
2. **Missing NUL-Termination -> Stack/Heap Over-Read:** When `length <= 0x200` (or `maxSize == 0` for `MAST`/`GMST`/`MGEF`), `GetChunkData` writes exact `length` bytes without appending `'\0'`. Downstream `BSStringT<char>::Set` (`BSString.h:219`), `EffectSettingCollection::GetEffectSetting` (`EffectSettingCollection.cpp:119`), `GameSettingCollection::ReadSetting` (`XGameSetting.cpp:86`), and `TESFile::GenIndexTable` (`_stricmp`, `TESFile.cpp:489`) all assume NUL-terminated C strings. For `MAST` (`FormHeap_Allocate(length)`), a non-NUL-terminated (or 0-length) `MAST` subrecord causes an immediate heap OOB read under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESFile.cpp:1211-1246`:
```cpp
        switch ((SInt32)m_currentchunkID)
        {
        case 'MANC':
        {
            char* author = (char*)_alloca(GetChunkSize());
            GetChunkData(author, 0x200);
            cCreatedBy.Set(author, 0);
            break;
        }
        case 'ATAD':
        {
            _ULARGE_INTEGER* plargeint = (_ULARGE_INTEGER*)FormHeap_Allocate(8);
            GetChunkData(plargeint, 8);
            GetMasterDataList()->Append(plargeint);
            break;
        }
        case 'MANS':
        {
            char* description = (char*)_alloca(GetChunkSize());
            GetChunkData(description, 0x200);
            cSummary.Set(description, 0);
            break;
        }
        case 'RDEH':
            GetChunkData(&fileHeaderInfo, sizeof(fileHeaderInfo));
            if (fileHeaderInfo.iNextFormID <= 0x7FF)
                this->fileHeaderInfo.iNextFormID = 0x800;
            this->fileHeaderInfo.iNextFormID = ((UInt32)cCompileIndex << 24) | (fileHeaderInfo.iNextFormID & 0xFFFFFF);
            break;
        case 'TSAM':
        {
            UInt32 length = GetChunkSize();
            char* master = (char*)FormHeap_Allocate(length);
            GetChunkData(master, 0);
            GetMasterList()->Append(master);
            iMasterCount++;
            break;
        }
        }
```

`src/TESShared/TESDataHandler.cpp:1468-1492`:
```cpp
    case 3:
    {
        if (file->GetTESChunk() == 'DIDE')
        {
            char* pMessage = (char*)_alloca(file->GetChunkSize());
            file->GetChunkData(pMessage, 0);
            GameSettingCollection* pColl = &SettingT<GameSettingCollection>::stCollection; pColl->ReadSetting(file, pMessage);
        }
        return 1;
    }
    case 0xC:
    {
        if (file->GetTESChunk() == 'DIDE')
        {
            char* pMessage = (char*)_alloca(file->GetChunkSize());
            file->GetChunkData(pMessage, 0);
            if (EffectSetting* pSetting = EffectSettingCollection::GetEffectSetting(pMessage))
            {
                TESDataHandler::LoadForm(pSetting, file);
                return 1;
            }
            EffectSetting* pSetting = new EffectSetting;
            file->LoadForm(pSetting);
            listBadForms.AddHead(pSetting);
        }
        return 1;
    }
```

`src/TESShared/BSString.h:216-220`:
```cpp
inline bool BSStringT<char>::Set(const char* apString, UInt32 aiMaxLen)
{
    UInt32 inewLen;
    if (!apString || (inewLen = strlen(apString)) <= aiMaxLen)
        inewLen = aiMaxLen;
```

`src/TESShared/Magic/EffectSettingCollection.cpp:117-124`:
```cpp
EffectSetting* EffectSettingCollection::GetEffectSetting(char* apEffectID)
{
    if (strlen(apEffectID) < 4)
        return 0;
    EffectSetting* ieffectID = 0;
    EffectSettingCollection::Instance.GetAt((MagicSystem::EffectID)((((apEffectID[3] << 8 | apEffectID[2]) << 8 | apEffectID[1]) << 8) | apEffectID[0]), ieffectID);
    return ieffectID;
}
```

`src/TESShared/Settings/XGameSetting.cpp:80-89`:
```cpp
bool GameSettingCollection::ReadSetting(TESFile* apFile, const char* apKey)
{
    bool bres = false;
    pSettingFile[0] = 0;
    pHandle = apFile;
    Setting* setting = 0;
    SettingsA.GetAt(apKey, setting);
    if (setting)
        bres = ReadSetting(*setting);
    Close();
    return bres;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry caller | `TESDataHandler::BuildFileList -> TESFile::TESFile -> LoadTESInfo` (`TESFile.cpp:654`) | `NO` | Runs on ALL `.esp`/`.esm` files in `Data\` at startup |
| Compile caller | `TESDataHandler::ConstructObjectList -> ConstructObject` (`TESDataHandler.cpp:673`) | `NO` | Runs on all `GMST`/`MGEF` records in checked plugins |
| String consumers | `BSStringT::Set` (`BSString.h:219`), `GetEffectSetting` (`:119`), `ReadSetting` (`:86`), `GenIndexTable` (`TESFile.cpp:489`) | `NO` | All scan to `'\0'` via `strlen`/`_stricmp` |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Stack overflow variant):** Place an `.esp` in `Data\` whose `TES4` header has `XXXX` (`length=4`, value `0x00200000` = 2 MB) immediately followed by `CNAM` (`length=0`).
- **T1:** Launch `Oblivion64.exe`. `BuildFileList` -> `new TESFile` -> `LoadTESInfo()` reads `XXXX` (`m_actualChunkSize = 0x200000`), then hits `case 'MANC'`.
- **T2:** `TESFile.cpp:1213` calls `_alloca(0x200000)` -> `_chkstk` probes past the 1 MB Windows stack -> deterministic `0xC00000FD` (`STATUS_STACK_OVERFLOW`).
- **T3 (Heap OOB read variant):** Place an `.esp` in `Data\` with a `MAST` subrecord of `length = 12` containing `"Oblivion.esm"` with NO trailing `'\0'`.
- **T4:** Launch `Oblivion64.exe --guard-heap 1`. `LoadTESInfo()` (`TESFile.cpp:1241`) allocates exactly 12 bytes on the guard heap (`FormHeap_Allocate(12)`), copies 12 non-NUL bytes, and `BuildFileList` -> `GenIndexTable()` (`TESFile.cpp:489`) calls `_stricmp(master, candidate)` -> reads byte 12 on the unmapped guard page -> deterministic `0xC0000005` AV.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MagicShaderHitEffect::LoadTextureChunk` had the identical unclamped `_alloca` bug (already tracked/promoted as `S-14` -> `G-166`). Other `GetChunkData(..., 0)` string allocations (e.g., `TESFullName.cpp:33`, `TESModel.cpp:390`, `TESDescription.cpp:146`, `TESFaction.cpp:219,227,235`) share the pattern across other audit units.
- **Open PR Check:** PR `#71` touches `LoadTESInfo` (`case 'RDEH'`), confirming `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a malformed `.esp`/`.esm` (an `'XXXX'`-extended `CNAM`/`SNAM`/`EDID` or a non-NUL-terminated `MAST`). Note that because `BuildFileList` scans all `.esp`/`.esm` files in `Data\` unconditionally, even an unchecked plugin crashes `Oblivion64.exe` at startup before the main menu.

---
