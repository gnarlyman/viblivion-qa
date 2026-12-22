## EVIDENCE_PACKET: PKT-au1a2-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-03`
- **Merged Stage-1 Leads:** `["AU-1A-2-L05"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESFile.cpp:864-983` (`TESFile::GetChunkData`, `TESFile::ReadChunkHeader`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#147`, `#148` and `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESFile::ReadChunkHeader()` and `TESFile::GetChunkData()` enforce four broken bounds invariants when reading plugin subrecords:
1. **Stack Buffer Overflow on `'XXXX'`:** `ReadChunkHeader` (`:976-981`) calls `GetChunkData(&tempint, 0)` into a 4-byte stack `UInt32 tempint`. Because `maxSize == 0`, `GetChunkData` (`:873`) bypasses its truncation check and copies up to `65,535` bytes (`tempchunk.length`) onto the stack.
2. **Unbounded `'XXXX'` Recursion:** Consecutive `'XXXX'` chunks recurse `ReadChunkHeader -> NextChunk -> ReadChunkHeader` without a depth cap, exhausting the thread stack (`0xC00000FD`).
3. **5-Byte Heap OOB Read in `ReadChunkHeader`:** Line 963 checks `ichunkoffset < iDecompressedFormBufferSize` instead of `ichunkoffset + sizeof(CHUNK) <= iDecompressedFormBufferSize` (`sizeof(CHUNK) == 6`), allowing `*(CHUNK*)pBuffer` to read 1–5 bytes past `pDecompressedFormBuffer`.
4. **Unchecked NULL & Heap OOB Read in `GetChunkData`:** Lines 895-897 and 934-936 call `memcpy(pdata, (char*)pDecompressedFormBuffer + ichunkoffset, ...)` without checking `pDecompressedFormBuffer != nullptr` (after a failed `DecompressCurrentForm`) or `ichunkoffset + len <= iDecompressedFormBufferSize`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESFile.cpp:864-983`:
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
            if (m_chunkoffset != maxSize - 1)
            {
#ifndef XENON
                char* lpMsgBuf;
                FormatMessageA(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS,
                    0, GetLastError(), MAKELANGID(LANG_NEUTRAL, SUBLANG_DEFAULT), (char*)&lpMsgBuf, 0, 0);
                Warning("First ReadFile() in GetChunkData failed with error:\n%s", lpMsgBuf);
                LocalFree(lpMsgBuf);
#endif
                return false;
            }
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
        if (m_chunkoffset != m_actualChunkSize)
        {
            ...
            return false;
        }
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
        char* pbuff = (char*)pDecompressedFormBuffer;
        char* pBuffer = pbuff;
        if (pBuffer && ichunkoffset < iDecompressedFormBufferSize)
        {
            pBuffer += ichunkoffset;
            tempchunk = *(CHUNK*)pBuffer;
        }
        else
        {
            ClearCurrentChunk();
            return false;
        }
    }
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
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry caller | `TESFile::TESFile -> LoadTESInfo` (`TESFile.cpp:654,1194`) | `NO` | Invoked automatically on EVERY `.esp`/`.esm` discovered in `Data\` during `BuildFileList`, even if unchecked! |
| Header caller | `TESFile::GetTESForm -> ReadChunkHeader` (`TESFile.cpp:1361`) | `NO` | Reads first subrecord header of `TES4` or any record |
| Recursive hop | `TESFile::NextChunk -> ReadChunkHeader` (`TESFile.cpp:1395`) | `NO` | Unbounded recursion on back-to-back `'XXXX'` chunks |
| Decompressed sink | `TESFile::GetChunkData` (`TESFile.cpp:895-897,934-936`) | `NO` | Zero null check on `pDecompressedFormBuffer`; zero check that `m_formoffset + 6 + len <= iDecompressedFormBufferSize` |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Place a minimal `.esp` in `Data\` whose `TES4` header contains an `'XXXX'` subrecord with `length = 0x0100` (256 bytes of `'A'`) instead of 4 bytes.
- **T1:** Launch `Oblivion64.exe` (the plugin does not even need to be enabled in `Plugins.txt`).
- **T2:** `BuildFileList("Data\\")` constructs `new TESFile(...)` -> `OpenTES` -> `TESRewind(true)` -> `GetTESForm()` -> `ReadChunkHeader()` (`TESFile.cpp:976`).
- **T3:** `tempchunk.chunk == 'XXXX'` matches; `m_actualChunkSize` is `0x0100`. Line 979 calls `GetChunkData(&tempint, 0)`.
- **T4:** `GetChunkData` skips `if (maxSize && ...)` because `maxSize == 0`, reads 256 bytes into 4-byte stack variable `tempint`, smashing the stack frame and security cookie -> deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`).
- **T5 (Decompressed OOB/NULL variant):** A compressed record whose decompressed payload ends with a 1-byte trailing chunk or a chunk declaring `length = 0x1000` (exceeding `iDecompressedFormBufferSize`) triggers an immediate `0xC0000005` under `--guard-heap 1` at `TESFile.cpp:966` or `TESFile.cpp:936`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (52 `GetChunkData(..., 0)` call sites across `src/TESShared/`):** Multiple record loaders pass fixed stack/member addresses with `maxSize = 0`, including `TESLevCreature.cpp:280,312` (`&cdata`, `&cLLFlags`), `TESLevItem.cpp:67,91`, `TESLevSpell.cpp:58,75`, `TESLand.cpp:689,714,741` (`norms`, `clrarray`, `&hgts`), and `TESQuestStage.cpp:217` (`cResultScript.GetHeader()`), inheriting the exact same unchecked stack/object overwrite whenever a subrecord is oversized.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a malformed `.esp`/`.esm` file in `Data\`. Notably, because `BuildFileList()` parses `TES4` headers of **all** `.esp`/`.esm` files present in `Data\` during startup, even an unchecked/disabled `.esp` triggers the `'XXXX'` stack overflow immediately at launch.

---
