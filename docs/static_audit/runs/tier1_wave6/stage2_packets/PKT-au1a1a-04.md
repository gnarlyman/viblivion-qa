## EVIDENCE_PACKET: PKT-au1a1a-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-04`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L04"]`
- **Playbook Rule & Axes:** `PB-003` (`SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:2315-2357` (`TESSaveLoadGame::LoadCreatedBaseObjects`)
- **Impact Class:** `SAVE_CORRUPTION`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` modifies `LoadCreatedBaseObjects` to set `pfile->SetCompileIndex(PluginFormID::Created)` and call `pform->ClearFiles()`, but leaves line 2356 `else pfile->SetOffset(formData.length + ioffset);` completely unchanged. Not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::LoadCreatedBaseObjects` iterates `icount` serialized `FORM` records (`sizeof(FORM) == 0x14` bytes header followed by `formData.length` payload bytes) directly from `apFile`. When `!pDataHandler->IsFormIDCreated(formData.iFormID)`, the `else` branch must position `apFile` at the exact start of the next record (`ioffset + sizeof(FORM) + formData.length`). Instead, line 2356 calls `pfile->SetOffset(formData.length + ioffset)`, which has a **compound defect**: (1) it omits `+ sizeof(FORM)` (`0x14`), seeking 20 bytes early into the tail of the skipped record's payload; and (2) `TESFile::SetOffset` is not a raw stream seek — it immediately invokes `GetTESForm()`, which calls `ReadFormHeader()` (+20 bytes, parsing the skipped record's last 20 bytes as a bogus `FORM` header) AND `ReadChunkHeader()` (+6 bytes, advancing `apFile` **6 bytes past** the start of the next record's header, or invoking `DecompressCurrentForm()` on bogus payload bytes if bit `0x40000` is set in the tail bytes), permanently desynchronizing `apFile` for the rest of `LoadCreatedBaseObjects` and `LoadGame`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. Broken skip offset in `TESSaveLoadGame::LoadCreatedBaseObjects` (`src/TESShared/TESSaveLoadGame.cpp:2302-2361`)
```cpp
void TESSaveLoadGame::LoadCreatedBaseObjects(BSFile* apFile)
{
    m_CreatedBaseObjectsList.RemoveAll();
    UInt32 icount;
#ifdef XENON
    ReadFileEndian(apFile, &icount, 4, 4);
#else
    ReadFile(apFile, &icount, 4);
#endif
    if (!icount)
        return;
    SetLoadingCreatedBaseObjects(true);
    TESFile* pfile = new TESFile(0, 0, (NiFile::OpenMode)0);
    pfile->SetFile(apFile);
    for (UInt32 i = 0; i < icount; i++)
    {
        UInt32 ioffset = apFile->Tell();
        FORM formData;
        ReadFile(apFile, &formData, sizeof(formData));
        pfile->SetOffset(ioffset);
#ifdef XENON
        EndianConvert(&formData, sizeof(formData), 4);
#endif
        if (pDataHandler->IsFormIDCreated(formData.iFormID))
        {
            UInt32 uiFormID = formData.iFormID;
            ClearFormID(uiFormID);
            bool breset = pDataHandler->GetSaveLoad();
            pDataHandler->SetSaveLoad(true);
            pDataHandler->ConstructObject(pfile, 0);
            pDataHandler->SetSaveLoad(breset);
            UInt32 ilength = apFile->Tell() - ioffset;
            TESForm* pform = TESForm::GetFormByNumericID(formData.iFormID);
            if (pform)
            {
                BSSimpleList<TESFile*>* pMods = pform->GetFileList();
                if (pMods)
                    pMods->RemoveAll();
                pform->InitItem();
                AddCreatedBaseObject(pform);
                if (m_pSaveLoadStats)
                {
                    LoadFormHeader header;
                    header.cFormType = pform->GetFormType();
                    header.iFormID = pform->GetFormID();
                    header.iSize = (UInt16)ilength;
                    header.iFlags = 0;
                    m_pSaveLoadStats->AddStats(&header);
                }
            }
            else
                Warning("Could not construct created base object with form ID %08X", formData.iFormID);
        }
        else
            pfile->SetOffset(formData.length + ioffset);
    }
    pfile->SetFile(0);
    delete pfile;
    SetLoadingCreatedBaseObjects(false);
}
```

#### 2. `FORM` header definition confirming `length` excludes the 20-byte header (`src/TESShared/TESForm.h:64-71`)
```cpp
struct FORM
{
    UInt32 form;            // 00. Name src: OR PDB
    UInt32 length;          // 04 size of the data after the header. Name src: OR PDB
    UInt32 flags;           // 08. Name src: OR PDB
    UInt32 iFormID;         // 0C. Name src: OR PDB
    UInt32 iVersionControl; // 10. Name src: OR PDB
};
```

#### 3. `TESFile::SetOffset`, `GetTESForm`, and `ReadChunkHeader` advance `m_pFile` by `20 + 6` bytes (`src/TESShared/TESFile.cpp:1321-1363, 945-961`)
```cpp
// src/TESShared/TESFile.cpp:1321-1363
bool TESFile::SetOffset(UInt32 newoffset)
{
    FreeDecompressedBuffer();
    m_fileoffset = newoffset;
    if ((UInt32)newoffset >= m_filesize)
    {
        memset(&m_currentform, 0, sizeof(FORM));
        return false;
    }
    m_pFile->Seek((UInt32)newoffset, NiFile::ms_iSeekSet);
    this->m_fileoffset = m_pFile->Tell();
    if (this->m_fileoffset == 0xFFFFFFFF)
    {
        ...
        return false;
    }
    m_formoffset = 0;
    m_chunkoffset = 0;
    memset(&m_currentform, 0, sizeof(FORM));
    GetTESForm();
    return true;
}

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
```
```cpp
// src/TESShared/TESFile.cpp:945-961
bool TESFile::ReadChunkHeader()
{
    CHUNK tempchunk;
    memset(&tempchunk, 0, sizeof(tempchunk));
    if (!IsCurrentFormCompressed())
    {
        if (!TESFile_ReadRaw(m_pFile, &tempchunk, sizeof(tempchunk)))
        {
            ClearCurrentChunk();
            return false;
        }
    }
    else
    {
        UInt32 ichunkoffset = m_formoffset;
        if (!pDecompressedFormBuffer)
            DecompressCurrentForm();
```

#### 4. `IsFormIDCreated` rejects pre-1.2.0416 created FormIDs (`src/TESShared/TESDataHandler.cpp:393, 1654-1657`)
```cpp
// src/TESShared/TESDataHandler.cpp:393
    // 1.0 - 1.2.0214 created ids still carry the save's compile index; 1.2.0416 moved them to 0xFF.
```
```cpp
// src/TESShared/TESDataHandler.cpp:1654-1657
bool TESDataHandler::IsFormIDCreated(UInt32 aiFormID)
{
    return aiFormID >= 0xFF000000;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `TESSaveLoadGame::LoadGlobalData` (`TESSaveLoadGame.cpp:7490+`) | `NO` | Calls `LoadCreatedBaseObjects(apFile)` directly on the open `.ess` stream before loading subsequent global blocks and form records. |
| Primary Sink | `TESSaveLoadGame::LoadCreatedBaseObjects` (`TESSaveLoadGame.cpp:2356`) | `NO` | Calls `pfile->SetOffset(formData.length + ioffset)` instead of `apFile->Seek(ioffset + sizeof(FORM) + formData.length, NiFile::ms_iSeekSet)`. |
| Callee | `TESFile::SetOffset` -> `GetTESForm` (`TESFile.cpp:1321-1363`) | `NO` | Seeks to `ioffset + formData.length`, then reads 20 bytes (`ReadFormHeader`) + 6 bytes (`ReadChunkHeader`), leaving `apFile` at `ioffset + formData.length + 26` (6 bytes past the next record start) or invoking `DecompressCurrentForm()` on arbitrary payload bytes. |
| Writer Guard | `TESSaveLoadGame::AddCreatedBaseObject` (`TESSaveLoadGame.cpp:4362-4378`) | `YES` (1.2.0416 only) | Rejects `< 0xFF000000` on save creation in 1.2.0416, but pre-1.2.0416 Retail saves (`< 0xFF000000` compile-indexed created forms) and modded/edited `.ess` saves legitimately contain non-`0xFF` IDs in this section. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a pre-1.2.0416 `.ess` save containing a created potion/spell/enchanted item (whose `iFormID` has compile index `< 0xFF` instead of `0xFF`), or a sandbox `.ess` whose created-base-objects section has a record with `iFormID = 0x01000800` (`!IsFormIDCreated`) followed by subsequent records/global blocks.
- **T1:** `LoadCreatedBaseObjects(apFile)` captures `ioffset = apFile->Tell()` (`:2317`) and reads the 20-byte `FORM` header (`:2319`). The next record/section starts at `ioffset + 20 + formData.length`.
- **T2:** `pDataHandler->IsFormIDCreated(formData.iFormID)` (`:2325`) returns `false` (`0x01000800 < 0xFF000000`).
- **T3:** Line 2356 calls `pfile->SetOffset(formData.length + ioffset)`. `TESFile::SetOffset` seeks `apFile` to `ioffset + formData.length`, then `GetTESForm()` reads 20 payload bytes as `m_currentform` and 6 bytes of the NEXT record's header as `tempchunk`.
- **T4:** `apFile` is now misaligned by +6 bytes (or crashed inside `DecompressCurrentForm()` if the bogus `flags` had bit `0x40000`). Every remaining created base object and all subsequent global blocks (`LoadGlobalData` -> `LoadGame`) read misaligned garbage, corrupting or crashing the load.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `SaveCreatedBaseObjects` (`TESSaveLoadGame.cpp:2220-2295`) writes raw `TESForm::pFormBuffer` (`sizeof(FORM) + length` bytes per record). No other function in `TESSaveLoadGame.cpp` uses `TESFile::SetOffset` to skip records on a `.ess` stream.
- **Sink Call-Site Siblings:** `TESFile::SetOffset` is used elsewhere on `.esm`/`.esp` files (e.g., `FindInFileFast`) where callers intentionally seek to a known `FORM` header offset and expect `GetTESForm()` to prime `m_currentform` and `m_currentchunkID`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Modern 1.2.0416 save reachability:** Saves produced exclusively by `Oblivion` v1.2.0416 / `Oblivion64.exe` pass `AddCreatedBaseObject` which enforces `IsFormIDCreated(formID)` (`>= 0xFF000000`). Thus line 2356 is only reached on legacy Retail v1.0–1.2.0214 saves (where created IDs used the active compile index) or externally edited/corrupted `.ess` files. However, the `else` branch exists specifically to handle non-created IDs cleanly and instead deterministically corrupts the stream position by +6 bytes (or invokes zlib on arbitrary data).

---
