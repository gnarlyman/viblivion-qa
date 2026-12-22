## EVIDENCE_PACKET: PKT-au1b3-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1b3-06`
- **Merged Stage-1 Leads:** `["AU-1B-3-L08"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESObjectCELL.cpp:1892-1897` (`TESObjectCELL::Load` `'DIDE'` / `EDID` handler)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(untouched by PRs `#71`, `#105`, `fork#15`; distinct class/site from `S-14`/`G-166` `MagicShaderHitEffect::LoadTextureChunk`)*

### Block 2: Defect Claim & Violated Engine Invariant
Plugin subrecord loaders must bound stack allocations (`_alloca`) before allocating from an untrusted 32-bit chunk size, and must guarantee NUL termination before passing chunk bytes to `strlen()`. In `TESObjectCELL::Load()`, the `'DIDE'` (`EDID`) case calls `_alloca(apFile->GetChunkSize())` where `GetChunkSize()` returns `UInt32 m_actualChunkSize` — arbitrarily controllable up to 4 GiB via a preceding `'XXXX'` subrecord in `TESFile::GetTESChunk()`. This triggers three distinct memory-safety defects: (1) a large `XXXX`+`EDID` chunk size (`>= 1 MB`) immediately causes `0xC00000FD` (`STATUS_STACK_OVERFLOW`) in `_alloca`; (2) a zero-length `EDID` chunk (`GetChunkSize() == 0`) causes `TESFile::GetChunkData` to return `true` immediately without writing a byte, so `SetFormEditorID(pMessage)` runs `strlen()` on uninitialized stack memory; (3) a non-NUL-terminated `EDID` chunk of length `1..0x200` is read verbatim without NUL-termination, causing `strlen()` OOB stack read.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. `src/TESShared/TESObjectCELL.cpp:1892-1897` & `997-1002` (`TESObjectCELL::Load` `'DIDE'` + `SetFormEditorID`):
```cpp
        case 'DIDE':
            {
                char* pMessage = (char*)_alloca(apFile->GetChunkSize());
                apFile->GetChunkData(pMessage, 0x200);
                SetFormEditorID(pMessage);
            }
            break;
```
```cpp
bool TESObjectCELL::SetFormEditorID(const char* apEditorID)
{
    if (strlen(apEditorID))
        ExtraData.SetEditorID(apEditorID);
    return true;
}
```

2. `src/TESShared/TESFile.h:77` & `src/TESShared/TESFile.cpp:974-983` (`GetChunkSize` returns unbounded 32-bit `XXXX` size):
```cpp
    UInt32 GetChunkSize() { return m_actualChunkSize; }
```
```cpp
    m_currentchunkID = (CHUNK_ID)(tempchunk.chunk);
    m_actualChunkSize = tempchunk.length;
    if (tempchunk.chunk == 'XXXX')
    {
        UInt32 tempint = 0;
        GetChunkData(&tempint, 0);
        NextChunk();
        m_actualChunkSize = tempint;
    }
    return true;
```

3. `src/TESShared/TESFile.cpp:864-920` (`TESFile::GetChunkData` — early return on size 0; no NUL-termination when `m_actualChunkSize <= maxSize`):
```cpp
bool TESFile::GetChunkData(void* pdata, UInt32 maxSize)
{
    if (!m_actualChunkSize)
        return true;
    if (m_chunkoffset > 0)
    {
        if (!IsCurrentFormCompressed())
            m_pFile->Seek(m_fileoffset + m_formoffset + 0x1A, NiFile::ms_iSeekSet);
        m_chunkoffset = 0;
    }
    if (maxSize && m_actualChunkSize > maxSize)
    {
        ((char*)pdata)[maxSize - 1] = 0;
        if (!IsCurrentFormCompressed())
        {
            m_chunkoffset = m_pFile->NiBinaryStream::Read(pdata, maxSize - 1);
            ...
        }
        else
        {
            UInt32 ichunkoffset = m_formoffset + 6;
            if (!pDecompressedFormBuffer)
                DecompressCurrentForm();
            memcpy(pdata, (char*)pDecompressedFormBuffer + ichunkoffset, maxSize - 1);
            m_chunkoffset = maxSize - 1;
        }
        ...
        return true;
    }
    if (!IsCurrentFormCompressed())
    {
        m_chunkoffset = TESFile_ReadRaw(m_pFile, pdata, m_actualChunkSize);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Parser | `TESFile::GetTESChunk` (`TESFile.cpp:976-982`) | `NO` | Allows `'XXXX'` subrecord to set arbitrary 32-bit `m_actualChunkSize` (up to `0xFFFFFFFF`). |
| Reader | `TESFile::GetChunkData` (`TESFile.cpp:864-916`) | `PARTIAL` | Clamps read & NUL-terminates ONLY when `m_actualChunkSize > maxSize` (`0x200`); returns early without writing when `m_actualChunkSize == 0`; omits NUL-termination when `1 <= m_actualChunkSize <= 0x200`. |
| Alloc/Crash Sink | `TESObjectCELL::Load` (`TESObjectCELL.cpp:1894-1896`) | `NO` | Passes raw `GetChunkSize()` to `_alloca()` before calling `GetChunkData(pMessage, 0x200)`, then calls `SetFormEditorID(pMessage)` -> `strlen(pMessage)`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` plugin containing a `CELL` record with an `'XXXX'` subrecord (`uint32 = 0x00400000`, 4 MiB) immediately preceding its `'EDID'` (`'DIDE'`) subrecord.
- **T1:** Startup plugin loading calls `TESDataHandler::ConstructObject` -> `TESObjectCELL::Load(apFile)`.
- **T2:** `apFile->GetTESChunk()` (`TESFile.cpp:976-982`) reads `'XXXX'`, advances to `'EDID'`, and sets `m_actualChunkSize = 0x00400000`.
- **T3:** `TESObjectCELL.cpp:1894` executes `_alloca(0x00400000)`, exceeding the default 1 MiB Windows thread stack (`__chkstk` probe faults past stack guard page) -> deterministic `0xC00000FD` (`STATUS_STACK_OVERFLOW`) crash!
- **T3 (Alt — 0-byte `EDID`):** If a `CELL` record contains a 0-byte `'EDID'` subrecord, `_alloca(0)` returns an uninitialized stack pointer, `GetChunkData` returns `true` at line 866 without writing anything, and `SetFormEditorID` runs `strlen(pMessage)` on uninitialized stack bytes.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (same exact `_alloca(apFile->GetChunkSize())` pattern confirmed in `var/audit_tree`):** `BirthSigns.cpp:55`, `Package.cpp:507`, `TESAmmo.cpp:65`, `TESClass.cpp:118`, `TESClimate.cpp:47`, `TESCombatStyle.cpp:552`, `TESCreature.cpp:132,140,154`, `TESDataHandler.cpp:1472,1482`, `TESDescription.cpp:145`, `TESEffectShader.cpp:440`, `TESEyes.cpp:68`, `TESFaction.cpp:181,218,226,234`, `TESFile.cpp:1213,1227` (plus `MagicShaderHitEffect::LoadTextureChunk` already logged under `S-14`/`G-166`).
- **Sink Call-Site Siblings:** All `.esp`/`.esm` `CELL` records pass through `TESObjectCELL::Load` during startup `TESDataHandler::LoadFiles` and save reconstruction.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. Standard Construction Set `.esp` files do not emit `'XXXX'` before `'EDID'` or 0-byte `'EDID'` subrecords, so triggering requires a malformed/crafted `.esp` (same threat model as `S-14`/`G-166` and `S-17`/`G-170`).
2. When `0x200 < m_actualChunkSize < ~1 MB`, `_alloca` succeeds and `GetChunkData(pMessage, 0x200)` safely truncates and NUL-terminates at `0x1FF` — so the stack overflow strictly requires `m_actualChunkSize` exceeding remaining thread stack (via `'XXXX'`), while the uninitialized/OOB `strlen` occurs for `m_actualChunkSize == 0` or non-NUL-terminated chunks `<= 0x200`.
