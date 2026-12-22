# Stage-2 Investigation Report — `AU-1A-2` (`TESDataHandler.{h,cpp}`, `TESFile.{h,cpp}`)

## Part 1: Disposition Summary Fence (`stage2_decisions.json`)

```json
{
  "cluster_id": "au1a2",
  "audit_unit_id": "AU-1A-2",
  "killed_leads": [
    {
      "lead_id": "AU-1A-2-L02",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESFile.cpp:278-283,301-307,1249-1260 & src/TESShared/TESDataHandler.cpp:463,1133-1136,2082-2091 — TESFile::GetActive() tests m_Flags & 8, LoadTESInfo() only copies header bits 0x1/0x10/0x80, and across the entire Oblivion64.exe tree TESFile::SetActive(true) and TESDataHandler::SetActiveFile() have 0 callers (the sole TESFile::SetActive call is ClearData's SetActive(false)). pActiveFile is permanently nullptr in Oblivion64.exe (dormant Construction-Set-only bug)."
    },
    {
      "lead_id": "AU-1A-2-L03",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Destructor-cleared global cache pointer & teardown-only ClearData",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESWorldSpace.cpp:552-555 explicitly clears `if (pLastFoundWorld == this) pLastFoundWorld = 0;` in TESWorldSpace::~TESWorldSpace(). TESDataHandler::ConstructObjectList (TESDataHandler.cpp:631-633) unconditionally zeroes pLastLoadedCell/pLastLoadedWorld/pLastLoadedInfo on entry. ClearData() has only 2 callers in Oblivion64.exe: TES::~TES() (TES.cpp:4984, process exit) and TESSaveLoadGame::RevertCurrentChanges() (TESSaveLoadGame.cpp:6423, immediately followed by CompileFiles():6447 -> GenerateDefaultObjects():1154 which repopulates pDefLootBag/pStolenGoods/pJailShirt/pJailPants/pJailShoes)."
    },
    {
      "lead_id": "AU-1A-2-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/TESFile.cpp:681 is the sole caller of ClearThreadSafeFiles(). At exit, TES::~TES() (TES.cpp:4984-4996) deletes pModelLoader (:4986) and pIOManager (:4989) before deleting pDataHandler (:4995) -> ClearFileList() -> ~TESFile(). The sole mid-session BuildFileList() call (TESSaveLoadGame.cpp:6434 during GameReload/bResetGame) only races workers due to S-47 (unpaused IOManager on Exit-to-Main-Menu), and only invokes delete pfile (:1021) if a loaded plugin was deleted from disk mid-session."
    },
    {
      "lead_id": "AU-1A-2-L15",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "All reachable GenIndexTable() callers (TESDataHandler.cpp:1036,1053,1095; TESFile.cpp:570) pass non-empty GetFileList() containing at least the file itself (TESDataHandler.cpp:1084 is unreachable because bSaveLoadGame is permanently false), so m_pMasterPtrs is always initialized. For scalar delete on m_pMasterPtrs (TESFile.cpp:473,679), SDK/BSMemory/MemoryHeap.cpp:251-280 defines identical operator new/new[] and operator delete/delete[] over g_formHeap, and TESFile* is trivial (no array cookie emitted on MSVC x64)."
    }
  ],
  "survived_packets": [
    "PKT-au1a2-01",
    "PKT-au1a2-02",
    "PKT-au1a2-03",
    "PKT-au1a2-04",
    "PKT-au1a2-05",
    "PKT-au1a2-06",
    "PKT-au1a2-07",
    "PKT-au1a2-08",
    "PKT-au1a2-09",
    "PKT-au1a2-10"
  ]
}
```

---

## Part 2: Self-Contained 7-Block Evidence Packets

---

## EVIDENCE_PACKET: PKT-au1a2-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-01`
- **Merged Stage-1 Leads:** `["AU-1A-2-L01"]`
- **Playbook Rule & Axes:** `PB-006` (`MOD_LIMITS`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:1120-1153` (`TESDataHandler::CompileFiles`)
- **Impact Class:** `PREMATURE_SILENT_EXIT` *(Stage-1 overclaimed `HEAP_STACK_OVERFLOW` — see Block 2 & Block 7)*
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#71)` *(PR `#71` expands `pFileIndex[0xFFFFF]`, widens `cCompileIndex` to `UInt32`, and moves the slot-exhaustion check before storing with `return false`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::pFileIndex[255]` (`TESDataHandler.h:384`) and `TESDataHandler::GetCompiledFile` (`index <= 0xFE`, `TESDataHandler.cpp:2144`) allocate **255** valid plugin compile slots (`0x00..0xFE`, reserving `0xFF` for runtime-created forms). In `TESDataHandler::CompileFiles`, the registration loop stores `loadedFiles[iNumCompile] = pfile`, post-increments `iNumCompile++`, and immediately tests `if (iNumCompile >= 0xFF) Error("Too many selected files to compile!");` without breaking/returning. On Windows x64 (`OBLIVION_VERSION >= 1.1`), `Error()` dispatches through global `g_kMessageHandler` to `MessageHandler::Error()`, which calls `ExitProcess(0)` with no log or dialog. Thus: (1) Stage-1's claimed OOB write to `pFileIndex[255]` cannot execute while `g_kMessageHandler` is live because `ExitProcess(0)` fires at `iNumCompile == 254 -> 255`; (2) however, selecting **255** valid plugins (`0x00..0xFE`, the nominal 255-plugin ceiling) hits `iNumCompile == 255 >= 0xFF` on the 255th plugin and silently kills `Oblivion64.exe` with exit code `0` (effective ceiling reduced to 254).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.h:382-398`:
```cpp
private:
    UInt32 iNumCompile;             // 8D0 number of loaded files. Name src: OR PDB
    TESFile* pFileIndex[255];       // 8D4 loaded files by compile index. Name src: OR PDB
    bool bMasterSave;              // CD0 Name src: OR PDB. Name src: OR PDB
    bool bSaveLoadGame;            // CD1 Name src: OR PDB. Name src: OR PDB
#if OBLIVION_VERSION < OBLIVION_1_2_0214
    bool bSaveLoad;                 // CCA in 1.0/1.1. Name src: inferred
#endif
    bool bAutoSaving;            // CD2 Name src: OR PDB. Name src: OR PDB
    bool bExportingPlugin;       // CD3 Name src: OR PDB. Name src: OR PDB
    bool bClearingData;             // CD4 Name src: OR PDB. Name src: OR PDB
    bool bHasDesiredFiles;       // CD5 Name src: OR PDB. Name src: OR PDB
    bool bCheckingModels;        // CD6 Name src: OR PDB. Name src: OR PDB
    bool bLoadingFiles;          // CD7 Name src: OR PDB. Name src: OR PDB
```

`src/TESShared/TESDataHandler.cpp:1120-1153`:
```cpp
    TESFile** loadedFiles = (TESFile**)pFileIndex;
    for (BSSimpleList<TESFile*>* node = pList; node; node = node->m_pkNext)
    {
        TESFile* pfile = node->m_item;
        if (!pfile)
            break;
        if (!pfile->GetChecked())
            continue;
        if (!pfile->GetMaster() && !bMasterSave && pfile->MastersChanged())
        {
            warned = true;
            Warning(sMasterMismatch.uValue.str, pfile->GetFilename());
        }
        if (pfile->GetActive())
        {
            pActiveFile = pfile;
            continue;
        }
        loadedFiles[iNumCompile] = pfile;
        pfile->SetCompileIndex((UInt8)iNumCompile++);
        if (iNumCompile >= 0xFF)
            Error("Too many selected files to compile!");
    }
    iNextID = 0xFF000800;
    if (warned)
        Warning(sGMMismatch.uValue.str);
    MessageHandler::SetDisableWarningMessageBox(savedWarnings);
    if (pActiveFile)
    {
        loadedFiles[iNumCompile] = (TESFile*)pActiveFile;
        ((TESFile*)pActiveFile)->SetCompileIndex((UInt8)iNumCompile++);
        if (iNumCompile >= 0xFF)
            Error("Too many selected files to compile!");
    }
```

`src/TESShared/TESDataHandler.cpp:2142-2147`:
```cpp
TESFile* TESDataHandler::GetCompiledFile(SInt32 index)
{
    if (index >= 0 && (UInt32)index <= 0xFE)
        return ((TESFile**)pFileIndex)[index];
    return 0;
}
```

`src/Oblivion/AI/PlayerCharacter.cpp:527-532`:
```cpp
void Error(const char* format, ...)
{
    va_list args;
    va_start(args, format);
    MessageHandler::VSend(M_ERROR, format, args);
}
```

`src/TESShared/MessageHandler.cpp:284-293` & `830-845`:
```cpp
void MessageHandler::Error(const char* apMessage)
{
#if OBLIVION_VERSION < OBLIVION_1_1_425
    // 1.0: log and show the error before exiting; 1.1.511 and 1.2 just exit.
    WriteFile(GetWarningFileName(), apMessage, false);
    OutputDebugStringA(apMessage);
    DoMessageBox(apMessage, "Error", 0x2010);
#endif
    ExitProcess(0);
}
```
```cpp
    if (pHandler)
    {
        SInt32 iLength = vsprintf(acBuffer, apMessage, aList);
        if (iLength >= 0)
        {
            if (acBuffer[iLength - 2] != '\r' || acBuffer[iLength - 1] != '\n')
                strcat(acBuffer, "\r\n");
            switch (aeType)
            {
            case M_ERROR:
                pHandler->Error(acBuffer);
                break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry caller | `Main::Init` (`Main.cpp:3259`) | `NO` | Loads `Plugins.txt` and calls `pDataHandler->CompileFiles(false, false)` |
| Reload caller | `TESSaveLoadGame::RevertCurrentChanges` (`TESSaveLoadGame.cpp:6447`) | `NO` | Calls `CompileFiles(false, false)` |
| Global handler | `g_kMessageHandler` (`Defines.cpp:17`, `MessageHandler.cpp:346`) | `YES` (terminates) | Sets `MessageHandler::pHandler = &g_kMessageHandler` before `WinMain`; no subclass overrides `Error` |
| Fatal sink | `MessageHandler::Error` (`MessageHandler.cpp:284-293`) | `YES` (`ExitProcess(0)`) | Prevents OOB write to `loadedFiles[255]`, but aborts silently on the 255th valid plugin (`0xFE`) |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Configure `Plugins.txt` with `Oblivion.esm` + 254 minimal dummy `.esp` plugins (total 255 plugins, occupying valid compile indices `0x00..0xFE`).
- **T1:** Launch `Oblivion64.exe`. `Main.cpp:3259` invokes `TESDataHandler::CompileFiles(false, false)`.
- **T2:** On the 255th plugin (`iNumCompile == 254`), `TESDataHandler.cpp:1138-1139` writes `loadedFiles[254] = pfile` (valid last slot of `pFileIndex[255]`) and increments `iNumCompile` to `255` (`0xFF`).
- **T3:** `TESDataHandler.cpp:1140` evaluates `if (iNumCompile >= 0xFF)` -> `true` (`255 >= 255`), invoking `Error("Too many selected files to compile!")`.
- **T4:** `Error()` -> `MessageHandler::VSend(M_ERROR, ...)` -> `MessageHandler::Error()` (`MessageHandler.cpp:292`) calls `ExitProcess(0)`, silently terminating `Oblivion64.exe` with exit code `0` and zero diagnostics instead of loading the 255th slot (`0xFE`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESDataHandler.cpp:1149-1152` (`pActiveFile` branch) has the exact same post-increment `>= 0xFF` check (dormant in `Oblivion64.exe` since `pActiveFile == nullptr`). `TESDataHandler.cpp:2144` (`GetCompiledFile`) permits `index <= 0xFE` (255 entries), confirming `0xFE` was intended to be valid.
- **Open PR `#71` Diff Verification:** PR `#71` replaces `pFileIndex[255]` with `pFileIndex[0xFFFFF]`, widens `cCompileIndex` to `UInt32`, and checks `slot == PluginFormID::Invalid` *before* storing, returning `false` cleanly.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **No memory corruption on Windows x64:** Because `g_kMessageHandler` sets `MessageHandler::pHandler` during static init and `MessageHandler::Error()` unconditionally calls `ExitProcess(0)`, Stage-1's claimed OOB write to `pFileIndex[255]` / `bMasterSave..bLoadingFiles` is unreachable on `Oblivion64.exe`.
2. **Vanilla intentional 254-plugin behavior vs bug:** Retail 1.2.0416 has the identical `if (iNumCompile >= 0xFF)` check after `iNumCompile++` (Wait: 255 plugins `0x00..0xFE` triggers it on vanilla too, leaving `0xFE` unusable because `iNumCompile` becomes `255` right after assigning index `254`!). Stage-3 should decide whether this off-by-one silent `ExitProcess(0)` at 255 plugins merits a `COVERED_BY_OPEN_PR(#71)` `S-n` row (mod-limit ceiling `PB-006`) or `REJECT` as vanilla behavior.

---

## EVIDENCE_PACKET: PKT-au1a2-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-02`
- **Merged Stage-1 Leads:** `["AU-1A-2-L04"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESFile.cpp:1047-1099` (`TESFile::DecompressCurrentForm`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#147`, `#148` and `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESFile::DecompressCurrentForm()` parses untrusted 32-bit `m_currentform.length` from a compressed plugin record (`m_currentform.flags & 0x40000`) with zero lower-bound (`>= 4`) or upper-bound (`< 0xFFFFFFFF`) validation:
1. When `1 <= m_currentform.length <= 3`, `allocationSize = length + 1` allocates only `2..4` bytes; `*(UInt32*)compressed` reads 4 bytes (OOB heap read for `length == 1, 2`), `compressed + 4` points past the allocation, and `zstream.avail_in = m_currentform.length - 4` underflows unsigned `UInt32` to `0xFFFFFFFD..0xFFFFFFFF` (`~4 GiB`), feeding an out-of-bounds pointer and 4 GiB length into zlib `inflate()`.
2. When `m_currentform.length == 0xFFFFFFFF`, `UInt32 allocationSize = m_currentform.length + 1` wraps modulo `2^32` to `0`; `g_formHeap.AllocateMemory(0, 1)` returns a non-null 0-byte allocation on `VIBLIVION` (`malloc(0)` / `GuardHeap::Alloc(0)`), and `NiBinaryStream::Read(compressed, 0xFFFFFFFF)` overflows the 0-byte heap buffer with the remainder of the plugin file.
3. Returning early on `inflateInit` failure (`:1076`) also leaks `compressed`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESFile.cpp:1047-1099`:
```cpp
void TESFile::DecompressCurrentForm()
{
    BS_ASSERT_LINE(!pDecompressedFormBuffer && !iDecompressedFormBufferSize, "C:\\Projects\\tes4\\TES Shared\\TESFile.cpp", 3154);
    if (!m_currentform.length || !IsCurrentFormCompressed())
        return;
    if (!(UInt8)TESForm::GetFormTypeFromFormString(m_currentform.form))
        return;
    UInt32 allocationSize = m_currentform.length + 1;
    UInt8* compressed = (UInt8*)g_formHeap.AllocateMemory(allocationSize, 1);
    if (!compressed)
        return;
    if (((NiBinaryStream*)m_pFile)->NiBinaryStream::Read(compressed, m_currentform.length) != m_currentform.length)
        Warning("TESFile: Failed to read in buffer data for compressed form.");
    else
    {
        UInt32 decompressedSize = *(UInt32*)compressed;
        compressed[m_currentform.length] = 0;
        pDecompressedFormBuffer = (char*)FormHeapAllocate(decompressedSize);
        iDecompressedFormBufferSize = decompressedSize;
        z_stream zstream;
        zstream.zalloc = (alloc_func)BSArchiveZlibAllocate;
        zstream.zfree = (free_func)BSArchiveZlibFree;
        zstream.opaque = 0;
        zstream.avail_in = 0;
        zstream.next_in = 0;
        if (inflateInit(&zstream) != Z_OK)
        {
            inflateEnd(&zstream);
            Warning("TESFile: Error initializing ZLib inflate stream.");
            FreeDecompressedBuffer();
            return;
        }
        zstream.avail_in = m_currentform.length - 4;
        zstream.next_in = compressed + 4;
        zstream.avail_out = decompressedSize;
        zstream.next_out = (Bytef*)pDecompressedFormBuffer;
        int result = inflate(&zstream, Z_NO_FLUSH);
        if (result == Z_STREAM_ERROR || result == Z_NEED_DICT || result == Z_DATA_ERROR || result == Z_MEM_ERROR)
        {
            inflateEnd(&zstream);
            Warning("TESFile: Error inflating ZLib stream.");
            FreeDecompressedBuffer();
        }
        else if (result != Z_STREAM_END)
        {
            inflateEnd(&zstream);
            Warning("TESFile: Error: ZLib stream did not terminate.");
            FreeDecompressedBuffer();
        }
        else
            inflateEnd(&zstream);
    }
    g_formHeap.FreeIfNotNull(compressed);
}
```

`src/SDK/BSMemory/MemoryHeap.cpp:1002-1014`:
```cpp
void* MemoryHeap::Allocate(size_t aSize, bool __formal)
{
    if (!uiHeapSize)
    {
#ifdef VIBLIVION
        if (GuardHeap::Enabled())
            return GuardHeap::Alloc(aSize);
        if (CanaryHeap::Enabled())
            return CanaryHeap::Alloc(aSize);
#endif
        return malloc(aSize);
    }
```

`src/TESShared/TESFile.cpp:956-967` (reachable caller via `GetTESForm -> ReadChunkHeader`):
```cpp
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
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry caller | `TESDataHandler::CompileFiles -> ConstructObjectList` (`TESDataHandler.cpp:635-717`) | `NO` | Calls `file->GetTESForm()` / `NextForm()` on every record of every checked plugin |
| Header reader | `TESFile::ReadFormHeader` (`TESFile.cpp:794-836`) | `NO` | Reads raw 20-byte `FORM` header into `m_currentform` without validating `length` |
| Direct callers | `TESFile::ReadChunkHeader` (`:960`), `TESFile::GetChunkData` (`:896`, `:935`) | `NO` | Neither checks `m_currentform.length >= 4` or `< 0xFFFFFFFF` |
| Allocator | `MemoryHeap::Allocate` (`MemoryHeap.cpp:1002-1014`) | `NO` | Under `VIBLIVION` (`uiHeapSize == 0`), routes to `GuardHeap::Alloc`/`CanaryHeap::Alloc`/`malloc`, which return a non-null 0-byte block for `aSize == 0` |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Create a minimal `.esp` plugin containing a valid `TES4` header followed by a single valid form record (e.g., `BOOK` or `MISC`) with `flags = 0x00040000` (compressed) and `length = 1` (1 trailing payload byte `0x04`).
- **T1:** Enable the `.esp` in `Plugins.txt` and launch `Oblivion64.exe --guard-heap 1`.
- **T2:** `CompileFiles -> ConstructObjectList -> NextForm -> GetTESForm -> ReadChunkHeader` (`TESFile.cpp:960`) sees `IsCurrentFormCompressed() == true` and calls `DecompressCurrentForm()`.
- **T3:** `DecompressCurrentForm()` allocates `allocationSize = 1 + 1 = 2` bytes (`compressed`) right before a guard page (`--guard-heap 1`) and reads 1 byte from the `.esp`.
- **T4:** Line 1062 executes `UInt32 decompressedSize = *(UInt32*)compressed;` — reading 4 bytes from a 2-byte allocation immediately faults (`0xC0000005` AV) on the guard page. Even with `length = 3` (4-byte allocation), line 1079-1083 passes `next_in = compressed + 4` and `avail_in = 0xFFFFFFFF` into `inflate()`, faulting immediately on the first input byte read.
- **T5 (Wraparound variant):** With `length = 0xFFFFFFFF` and any trailing bytes in the `.esp`, `allocationSize = 0xFFFFFFFF + 1 = 0`, `AllocateMemory(0, 1)` returns a 0-byte block, and `NiBinaryStream::Read(compressed, 0xFFFFFFFF)` writes file bytes straight into the guard page (`0xC0000005`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESFile::GetChunkData` (`TESFile.cpp:896, 935`) also fails to check `pDecompressedFormBuffer != nullptr` after `DecompressCurrentForm()` returns (covered in `PKT-au1a2-03`).
- **Secondary Detail Checked:** Stage-1's 3rd sub-claim (null `pDecompressedFormBuffer` passed to `inflate()` on huge `decompressedSize`) is caught internally by zlib `inflate()` checking `strm->next_out == Z_NULL` -> `Z_STREAM_ERROR` -> `FreeDecompressedBuffer()`, so it does not crash inside `inflate()`, though it still leaves `pDecompressedFormBuffer == nullptr` for `GetChunkData` (`PKT-au1a2-03`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a malformed/corrupt compressed record in a loaded `.esp`/`.esm` plugin (untrusted user/mod input rather than vanilla `Oblivion.esm`). Consistent with prior confirmed `PB-004` plugin/co-save parser findings (`G-166`, `G-170`, `G-171`).

---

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

## EVIDENCE_PACKET: PKT-au1a2-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-05`
- **Merged Stage-1 Leads:** `["AU-1A-2-L07", "AU-1A-2-L08"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESFile.cpp:362-363, 519-521, 700-725, 1110-1129` (`MastersChanged`, `IsFileVersionTooHigh`, `OpenTES`, `CloseTES`) & `src/TESShared/TESDataHandler.cpp:712, 922-925, 1009-1010, 3716-3746, 4216-4261` (`ConstructObjectList`, `BuildFileList`, `CheckModels`, `CheckIcons`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71, #147, #148)_STILL_PRESENT` *(PRs `#71`, `#147`, `#148` edit `TESFile::MastersChanged`, `TESFile::OpenTES`, `TESDataHandler::BuildFileList`, and `TESDataHandler::ConstructObjectList`, leaving every `char[0x104]` / `MAX_PATH` unbounded `sprintf`/`lstrcpyA`/`lstrcatA` intact. Distinct from `S-52`, which covers `Main.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Multiple `TESFile` and `TESDataHandler` routines format or concatenate untrusted plugin-file strings (`MAST` names, model paths, texture/icon paths, editor IDs) and valid NTFS filenames (up to 255 chars) with fixed prefixes/suffixes into fixed `char[0x104]` (`260`-byte `MAX_PATH`) stack buffers using unbounded `sprintf`, `lstrcpyA`, and `lstrcatA`, causing deterministic `/GS` stack buffer overflows (`0xC0000409`):
1. `TESFile::MastersChanged` (`:521`): `sprintf(message, "%s", pMNList->GetItem())` overflows `message[260]` on any `.esp` `MAST` subrecord `>= 260` bytes (unconstrained by filesystem limits).
2. `TESFile::IsFileVersionTooHigh` (`:363`): 49-byte message + `m_Filename` overflows `ptempstr[260]` for valid NTFS filenames `>= 211` chars.
3. `TESDataHandler::ConstructObjectList` (`:712`): `"Loading Files %d%% (%s)"` (20–22 bytes) + `file->GetFilename()` overflows unused `message[260]` for valid NTFS filenames `>= 239` chars.
4. `TESFile::OpenTES` (`:1110-1129`), `TESFile::CloseTES` (`:700-725`), `TESDataHandler::BuildFileList` (`:1009-1010`): `Data\` (5 bytes) + 255-char NTFS filename = 261 bytes (overflows `char[260]` by 1 byte, or up to 5 bytes when appending `".tes"`). Also `OpenTES(mode, lock)` (`:1274`) passes `m_Path, m_Filename` to `OpenTES`, executing overlapping self-copies in `lstrcpyA`.
5. `TESDataHandler::CheckModels` (`:3716-3746`) & `CheckIcons` (`:4216, 4242, 4261`) (reachable via console `TestAllCells` / `tac 1`): `_splitpath` fills `afile[0x200]` then `sprintf(fname, "x%s", afile)` copies up to 513 bytes into `fname[260]`; `sprintf(ucMessage, ...)` concatenates model + label + editorID into 260 bytes; `CheckIcons` formats default path + arbitrary `.esp` icon/texture string into `message[260]`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESFile.cpp:354-366` (`IsFileVersionTooHigh`):
```cpp
bool TESFile::IsFileVersionTooHigh()
{
    bool result = false;
    if (fileHeaderInfo.fVersion > 1.0f)
    {
        result = true;
        bool saved = MessageHandler::QDisableWarningMessageBox();
        MessageHandler::SetDisableWarningMessageBox(false);
        char ptempstr[0x104];
        sprintf(ptempstr, "File %s is a higher version than this EXE can load.", m_Filename);
        Warning(ptempstr);
        MessageHandler::SetDisableWarningMessageBox(saved);
    }
    return result;
}
```

`src/TESShared/TESFile.cpp:512-523` (`MastersChanged`):
```cpp
bool TESFile::MastersChanged()
{
    BSSimpleList<char*>* pMNList = &listMasters;
    BSSimpleList<_ULARGE_INTEGER*>* pMDList = &listMastersData;
    bool filechanged = false;
    while (pMNList && pMNList->GetItem() && pMDList && pMDList->GetItem())
    {
        char message[MAX_PATH];
        WIN32_FIND_DATAA fdata;
        sprintf(message, "%s", pMNList->GetItem());
        _ULARGE_INTEGER* plargeint = pMDList->GetItem();
```

`src/TESShared/TESFile.cpp:1106-1135` (`OpenTES`):
```cpp
bool TESFile::OpenTES(const char* ppath, const char* pfilename, NiFile::OpenMode accessmode, bool lock)
{
    if (!ppath || !pfilename)
        return false;
    if (lock)
        accessmode = (NiFile::OpenMode)1;
    char szFilename[0x104];
    lstrcpyA(szFilename, ppath);
    lstrcpyA(this->m_Path, ppath);
    lstrcatA(szFilename, pfilename);
    lstrcpyA(this->m_Filename, pfilename);
```

`src/TESShared/TESDataHandler.cpp:621, 708-714` (`ConstructObjectList`):
```cpp
    char message[0x104];
...
        SInt32 ipercent = (SInt32)((float)++iFormsLoaded / (float)iTotalForms * 100.0f);
        if (ipercent != lastPercent)
        {
            lastPercent = ipercent;
            sprintf(message, "Loading Files %d%% (%s)", ipercent, file->GetFilename());
            Interface::LoadingPercent(Interface::eLoadingTESDataHandler, (float)ipercent);
        }
```

`src/TESShared/TESDataHandler.cpp:1005-1012` (`BuildFileList`):
```cpp
    while (pCheck && pCheck->GetItem())
    {
        TESFile* pfile = pCheck->m_item;
        lstrcpyA(acSearch, pfile->m_Path);
        lstrcatA(acSearch, pfile->GetFilename());
        HANDLE hFind = FindFirstFileA(acSearch, &kFind);
```

`src/TESShared/TESDataHandler.cpp:3712-3746` (`CheckModels`):
```cpp
                if (pmodel->cModel.Length())
                {
                    char fname[0x104];
                    if (iType == 0xC)
                        sprintf(fname, "Trees\\%s", pmodel->GetModel());
                    else
                        sprintf(fname, "Meshes\\%s", pmodel->GetModel());
                    if (!FileFinder::Locate(fname, 0, 0, (UInt32)-1))
                    {
                        if (bFileGoneMessage.uValue.b)
                        {
                            char adrive[3];
                            char adir[0x104];
                            char afile[0x200];
                            char aext[0x100];
                            _splitpath(pmodel->GetModel(), adrive, adir, afile, aext);
                            sprintf(fname, "x%s", afile);
                            strcpy(afile, fname);
                            sprintf(fname, "Meshes\\%s", adir);
                            strcpy(adir, fname);
                            _makepath(fname, adrive, adir, afile, aext);
...
                    char ucMessage[0x104];
                    sprintf(ucMessage, "Loading \"%s\" for %s \"%s\".", pmodel->GetModel(), objectLabel[iType],
                        pboundObj->GetFormEditorID());
```

`src/TESShared/TESDataHandler.cpp:4215-4217` (`CheckIcons`):
```cpp
            char message[0x104];
            sprintf(message, "%s%s", picon->GetDefaultPath(), picon->GetTextureName());
```

`src/TESShared/TES.cpp:4325-4331` (reachable console entry `TestAllCells`):
```cpp
            Warning("\r\n\r\n**************** Base Object Models ****************");
            pDataHandler->CheckModels(false);
            Warning("\r\n\r\n**************** Base Object Icons/Textures ****************");
            pDataHandler->CheckIcons();
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Startup compile | `CompileFiles -> MastersChanged` (`TESDataHandler.cpp:1128`) | `NO` | Called on every non-master checked `.esp`; overflows on `MAST >= 260` bytes |
| Startup compile | `CompileFiles -> IsFileVersionTooHigh` (`TESDataHandler.cpp:1096`) | `NO` | Overflows on valid NTFS filename `>= 211` chars with `fVersion > 1.0f` |
| Startup compile | `CompileFiles -> ConstructObjectList` (`TESDataHandler.cpp:712`) | `NO` | Overflows unused `message[260]` on valid NTFS filename `>= 239` chars |
| Startup scan | `BuildFileList -> OpenTES` (`TESDataHandler.cpp:964,1010`) | `NO` | Overflows `char[260]` on `Data\` + 255-char NTFS filename |
| Console `tac 1` | `TES::TestAllCells -> CheckModels / CheckIcons` (`TES.cpp:4328-4330`) | `NO` | Overflows `char[260]` on `.esp` model/icon/texture paths `>= 253` chars |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Filename trigger — 100% valid `.esp`):** Copy any valid minimal `.esp` to `Data\<245 'a' chars>.esp` (249-char filename, well within NTFS's 255-char filename limit) and enable it in `Plugins.txt`.
- **T1:** Launch `Oblivion64.exe`. `Main.cpp:3259` -> `CompileFiles` -> `ConstructObjectList` (`TESDataHandler.cpp:712`).
- **T2:** `sprintf(message, "Loading Files %d%% (%s)", ipercent, file->GetFilename())` writes `20 + 249 + 1 = 270` bytes into `char message[260]`, corrupting the stack cookie -> deterministic `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash at startup.
- **T3 (`MAST` trigger):** Or load an `.esp` with a 300-byte `MAST` + `DATA` subrecord (with a matching dummy master or prior check): `TESFile::MastersChanged()` (`TESFile.cpp:521`) executes `sprintf(message, "%s", ...)` writing 301 bytes into `char message[260]` -> `0xC0000409`.
- **T4 (`TestAllCells` trigger):** Or load an `.esp` adding a `MISC` form with a 265-char `MODL` or `ICON` string, enter game, run console `tac 1` -> `CheckModels`/`CheckIcons` overflows `char[260]` -> `0xC0000409`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `S-52` covers `MAX_PATH` overflows in `Main.cpp` (`Main::Swap`, `WinMain`, `Main::LoadPluginsFromFile`). `TESFile::CloseTES` (`TESFile.cpp:700-725`) has the identical `lstrcpyA`/`lstrcatA` `".tes"` pattern (only hit when `m_pLockedFile != nullptr`).
- **PR Overlap Check:** PR `#147` and `#148` modify lines immediately surrounding `TESFile::MastersChanged` (`:521`), `TESFile::OpenTES` (`:1115`), and `TESDataHandler::BuildFileList` (`:925, 1010`), and PR `#71` modifies `ConstructObjectList` (`:651`) and `OpenTES` (`:1112`), without fixing any of the `char[0x104]` overflows.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Note for the `MAST` trigger in `MastersChanged()`: `CompileFiles` (`:1102`) checks `if (!psearch)` before reaching `MastersChanged` (`:1128`), so to hit `MastersChanged` on a `>= 260`-byte `MAST` without aborting early, the `MAST` file must exist (not possible on Windows `MAX_PATH` unless long paths enabled). However, the **239-char NTFS plugin filename** in `ConstructObjectList:712`, **211-char filename** in `IsFileVersionTooHigh:363`, **255-char filename** in `OpenTES:1113`/`BuildFileList:1010`, and **260-char `.esp` model/icon path** in `CheckModels:3718`/`CheckIcons:4216` all trigger cleanly on stock Windows without long-path registry settings!

---

## EVIDENCE_PACKET: PKT-au1a2-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-06`
- **Merged Stage-1 Leads:** `["AU-1A-2-L09"]`
- **Playbook Rule & Axes:** `PB-006`, `PB-004` (`MOD_LIMITS`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:3984-4058` (`TESDataHandler::GetExtCellDataFromFileByEditorID`)
- **Impact Class:** `STATE_CORRUPTION` (Part A) / `HEAP_STACK_OVERFLOW` (Part B)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` deletes the double-remap lines `:4025-4028` [Part A fixed], but leaves the `uiSize = GetChunkSize() + 1` wraparound & unchecked `AllocateMemory` `:4036-4039` [Part B] untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::GetExtCellDataFromFileByEditorID()` (called by console `coc <ExteriorCellEdid>` and `sStartingCell`) contains two defects:
- **Part A (Double-Remap of WRLD FormID — fixed by PR `#71`):** `TESFile::ReadFormHeader()` (`TESFile.cpp:800-835`) ALREADY remaps `m_currentform.iFormID`'s top byte from local master index to resolved load-order compile index. `GetExtCellDataFromFileByEditorID` (`:4025-4028`) then passes that ALREADY-remapped `iformID >> 24` back into `pfile->GetIndexFile((iformID >> 24) + 1)` — treating a load-order index as a local master table index! Whenever a plugin overrides/adds an exterior cell in a worldspace from a master whose load-order index differs from its local master index in that plugin, `pcellworld` resolves to `nullptr` or the wrong plugin's worldspace, breaking `coc <ExteriorCellEdid>` and `sStartingCell`.
- **Part B (`chunkSize + 1` Wraparound & Unchecked NULL `AllocateMemory` — STILL PRESENT in PR `#71`):** At `:4036-4039`, `UInt32 uiSize = pfile->GetChunkSize() + 1;` wraps to `0` on an `'XXXX'`-extended `EDID` of `0xFFFFFFFF`, allocating 0 bytes and overflowing the heap via `pfile->GetChunkData(pfileID, 0)`; and if `AllocateMemory` fails (`nullptr`), `memset(pfileID, 0, uiSize)` immediately crashes (`0xC0000005`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.cpp:4017-4043`:
```cpp
                while (pFORM && !bfound)
                {
                    UInt32 uiType = pFORM->form;
                    if (uiType == formEnumString[53].iFormString)
                    {
                        UInt32 iformID = pFORM->iFormID;
                        TESFile* pformfile = pfile->GetIndexFile((iformID >> 24) + 1);
                        if (!pformfile)
                            pformfile = pfile;
                        iformID = ((UInt32)pformfile->GetCompileIndex() << 24) | (iformID & 0xFFFFFF);
                        pcellworld = dynamic_cast<TESWorldSpace*>(TESForm::GetFormByNumericID(iformID));
                    }
                    else if (uiType == formEnumString[48].iFormString)
                    {
                        CHUNK_ID chunk = pfile->GetTESChunk();
                        if (chunk == EDID_ID)
                        {
                            UInt32 uiSize = pfile->GetChunkSize() + 1;
                            char* pfileID = (char*)g_formHeap.AllocateMemory(uiSize, 1);
                            memset(pfileID, 0, uiSize);
                            pfile->GetChunkData(pfileID, 0);
```

`src/TESShared/TESFile.cpp:800-835` (first remap already performed by `ReadFormHeader`):
```cpp
    TESFile* pMaster = 0;
    if (m_pMasterPtrs)
        pMaster = GetIndexFile((m_currentform.iFormID >> 24) + 1);
...
    if (pMaster)
    {
        m_currentform.iFormID = (CHUNK_ID)((pMaster->cCompileIndex << 24) | (m_currentform.iFormID & 0xFFFFFF));
        return true;
    }
    if (notGlobal && TESForm::IsDefaultForm(m_currentform.iFormID & 0xFFFFFF))
    {
        ((UInt8*)&m_currentform.iFormID)[3] = 0;
        return true;
    }
    m_currentform.iFormID = (CHUNK_ID)((cCompileIndex << 24) | (m_currentform.iFormID & 0xFFFFFF));
    return true;
```

`src/Oblivion/AI/PlayerCharacter.cpp:6674-6686` (reachable `coc` entry):
```cpp
    apCellIn = pDataHandler->GetCellByEditorID(apCellID);
    if (!apCellIn)
    {
        SInt32 ix, iy;
        TESWorldSpace* pworld = pDataHandler->GetExtCellDataFromFileByEditorID(apCellID, ix, iy);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Console `coc` | `PlayerCharacter::CenterOnCell` (`PlayerCharacter.cpp:6683`) | `NO` | Primary runtime caller whenever an exterior cell isn't yet loaded |
| INI startup | `Main::Init` (`Main.cpp:5070, 5922`) | `NO` | Called for `sStartingCell` |
| First remap | `TESFile::ReadFormHeader` (`TESFile.cpp:817-834`) | Already remaps | `pFORM->iFormID` already holds resolved compile index in bits 31..24 |
| Double remap | `TESDataHandler.cpp:4025-4028` | `NO` (corrupts ID) | Re-indexes `m_pMasterPtrs` with compile index instead of local master index |
| Alloc/read | `TESDataHandler.cpp:4036-4039` | `NO` | 32-bit `+ 1` wraparound + unchecked `AllocateMemory` -> `memset` / `GetChunkData(..., 0)` |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Part A — real multi-mod load order):** Load `00: Oblivion.esm`, `01: Dummy.esp`, `02: CustomWorld.esm` (defines worldspace `02001000`), `03: Patch.esp` (masters: `0: Oblivion.esm`, `1: CustomWorld.esm`; adds/names exterior cell `MyExtCell` in `CustomWorld`).
- **T1:** In-game, run console `coc MyExtCell`.
- **T2:** `GetCellByEditorID` misses unloaded exterior cell; `PlayerCharacter.cpp:6683` calls `GetExtCellDataFromFileByEditorID("MyExtCell", ix, iy)`.
- **T3:** Scanning `Patch.esp` (`i = 3`), `ReadFormHeader` remaps `WRLD` `01001000 -> 02001000`.
- **T4:** Line 4025 calls `pfile->GetIndexFile((0x02) + 1 = 3)` -> `nullptr` (`Patch.esp` only has 2 masters) -> falls back to `pformfile = Patch.esp` (`cCompileIndex = 3`) -> looks up `03001000` -> `GetFormByNumericID(0x03001000) == nullptr` -> `pcellworld = nullptr` -> `coc MyExtCell` fails!
- **T5 (Part B — malformed `.esp`):** A `CELL` record in `WRLD` group with `XXXX`=`0xFFFFFFFF` + `EDID` wraps `uiSize = 0` at `:4036`, allocates 0 bytes, and overflows the heap in `GetChunkData(pfileID, 0)` (`:4039`) -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **PR `#71` Diff Check:** PR `#71` removes lines 4025–4028 (fixing Part A completely), leaving lines 4036–4039 (Part B) completely unchanged.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Part A does not trigger for cells in `Oblivion.esm` (`compile index 0`, since `GetIndexFile(1)` is usually `Oblivion.esm` at local master 0); it specifically breaks **mod-added worldspaces** (e.g., Shivering Isles / DLC / custom `.esm` worldspaces at compile index `>= 2` referenced by a later `.esp` whose local master table has fewer masters or different order). Part B requires a malformed `'XXXX'` `EDID` chunk in a loaded plugin.

---

## EVIDENCE_PACKET: PKT-au1a2-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-07`
- **Merged Stage-1 Leads:** `["AU-1A-2-L11"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESFile.cpp:751-765, 1378-1396, 1463-1472` (`TESFile::GetNextForm`, `TESFile::NextChunk`, `TESFile::NextGroup`)
- **Impact Class:** `INFINITE_LOOP_HANG`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#147`, `#148` and `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESFile::NextGroup()`, `TESFile::GetNextForm()`, and `TESFile::NextChunk()` perform unchecked 32-bit unsigned offset arithmetic on untrusted record/group/subrecord lengths while `BS_ASSERT_LINE` compiles to `((void)0)` on `OBLIVION_VERSION >= 1.1` (`BSAssert.h:20`). Specifically:
1. In `NextGroup()` (`:1469`), `m_currentform.length -= 0x14` runs without checking `length >= 0x14`. On a `GRUP` with `length == 0`, `m_currentform.length` wraps to `0xFFFFFFEC`; `GetNextForm()` (`:758`) then computes `m_fileoffset += 0xFFFFFFEC + 0x14` (`+ 0 mod 2^32`), seeking back to the exact same `GRUP` header and spinning forever.
2. In `GetNextForm()` (`:758`), any non-`GRUP`/non-`TOFT` record with `length == 0xFFFFFFEC` advances `m_fileoffset` by `0` (or wraps backwards below `m_filesize` for smaller negative deltas), hanging `ConstructObjectList` / `FindForm` forever.
3. In `NextChunk()` (`:1384`), `m_formoffset += m_actualChunkSize + 6` wraps to `+ 0` (or backwards `< iformlength`) when an `'XXXX'` subrecord sets `m_actualChunkSize = 0xFFFFFFFA`, hanging chunk iteration forever.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/BSShared/BSAssert.h:11-22`:
```cpp
#if OBLIVION_VERSION < OBLIVION_1_1_425 && !defined(VIBLIVION_GAMEBRYO_LIB)
int BSAssertHandler(int aiUnused, const char* apFile, int aiLine);
#define BS_ASSERT_LINE(cond, file, line) if (!(cond)) BSAssertHandler(0, file, line)
...
#else
#define BS_ASSERT_LINE(cond, file, line) ((void)0)
#define BS_ASSERT_FAIL(file, line) ((void)0)
#define BS_ASSERT_MSG(cond, msg, file, line) ((void)0)
#endif
```

`src/TESShared/TESFile.cpp:1463-1472` (`NextGroup`):
```cpp
bool TESFile::NextGroup()
{
    bool bResult = false;
    if (m_currentform.form == formEnumString[2].iFormString)
    {
        m_currentform.form = 0;
        m_currentform.length -= 0x14;
        bResult = GetNextForm();
    }
    return bResult;
}
```

`src/TESShared/TESFile.cpp:751-768` (`GetNextForm`):
```cpp
bool TESFile::GetNextForm()
{
#if OBLIVION_VERSION < OBLIVION_1_1_425
    UInt32 uiOldOffset = m_fileoffset;
#endif
    if (m_currentform.form != formEnumString[2].iFormString && m_currentform.form != formEnumString[68].iFormString)
        m_fileoffset += m_currentform.length + 0x14;
    else
        this->m_fileoffset += 0x14;
    BS_ASSERT_LINE(m_fileoffset > uiOldOffset, "C:\\Projects\\tes4\\TES Shared\\TESFile.cpp", 1553);
    BS_ASSERT_LINE(m_fileoffset > uiOldOffset, "C:\\Projects\\tes4\\TES Shared\\TESFile.cpp", 1555);
    if (this->m_fileoffset >= m_filesize)
    {
        memset(&m_currentform, 0, sizeof(FORM));
        return false;
    }
    m_pFile->Seek(this->m_fileoffset, NiFile::ms_iSeekSet);
```

`src/TESShared/TESFile.cpp:1378-1397` (`NextChunk`):
```cpp
bool TESFile::NextChunk()
{
    UInt32 iformlength = m_currentform.length;
    if (IsCurrentFormCompressed())
    {
        iformlength = iDecompressedFormBufferSize;
        BS_ASSERT_LINE(iformlength, "C:\\Projects\\tes4\\TES Shared\\TESFile.cpp", 1837);
    }
    m_formoffset += m_actualChunkSize + 6;
    if (m_formoffset >= iformlength)
    {
        m_currentchunkID = NO_CHUNK;
        m_actualChunkSize = 0;
        return false;
    }
    UInt32 currentoffset = m_fileoffset + m_formoffset + 0x14;
    if (!IsCurrentFormCompressed())
        m_pFile->Seek(currentoffset, NiFile::ms_iSeekSet);
    m_chunkoffset = 0;
    m_currentchunkID = NO_CHUNK;
    m_actualChunkSize = 0;
    ReadChunkHeader();
    return true;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Compile loop | `TESDataHandler::ConstructObjectList` (`TESDataHandler.cpp:635-717`) | `NO` | Calls `file->NextGroup()` on skipped `GRUP`s and `file->NextForm(true)` on records |
| Search loop | `TESFile::FindForm` (`TESFile.cpp:1505-1531`) | `NO` | Loops `while (m_currentform.form && bkeeplooking)` calling `NextGroup()` / `NextForm(true)` |
| Header scan | `TESFile::LoadTESInfo` (`TESFile.cpp:1209-1248`) | `NO` | Loops `do { ... } while (NextChunk())` on ALL `.esp`/`.esm` files in `Data\` at startup |
| Assert macro | `BS_ASSERT_LINE` (`BSAssert.h:20`) | `NO` (no-op) | Compiled out on `OBLIVION_VERSION >= 1.1` (including `Oblivion64.exe` 1.2.0416) |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Place a 60-byte `.esp` in `Data\` with a valid `TES4` header followed by a `GRUP` header whose `length = 0`, `label = 0`, `groupType = 9` (exterior temporary children, so `FormGroupLoadsInGame` returns `false`). Enable it in `Plugins.txt`.
- **T1:** Launch `Oblivion64.exe`. `CompileFiles` -> `ConstructObjectList` (`TESDataHandler.cpp:641-647`) reaches the `GRUP` and calls `file->NextGroup()`.
- **T2:** `NextGroup()` (`TESFile.cpp:1468-1470`) sets `m_currentform.form = 0`, computes `m_currentform.length = 0 - 0x14 = 0xFFFFFFEC`, and calls `GetNextForm()`.
- **T3:** `GetNextForm()` (`TESFile.cpp:758`) computes `m_fileoffset += 0xFFFFFFEC + 0x14` = `m_fileoffset + 0`, seeks to the identical offset, re-reads the exact same `GRUP` header, and returns `true`.
- **T4:** `ConstructObjectList` repeats T1–T3 indefinitely — `Oblivion64.exe` hangs at 100% single-core CPU forever during startup. (Similarly, an unchecked `.esp` with `XXXX`=`0xFFFFFFFA` inside `TES4` hangs `BuildFileList -> LoadTESInfo -> NextChunk()` at startup!)

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `TESDataHandler::GetExtCellDataFromFileByEditorID` (`TESDataHandler.cpp:4006`) calls `pfile->NextGroup()` in the same pattern (`while (pFORM && !bfound)`), hanging `coc` identically on a zero-length `GRUP`.
- **Note on `0 < length < 0x14` in `NextGroup`:** For `1 <= length <= 19`, `(length - 0x14) + 0x14 == length` (mod `2^32`), which advances by `length` into garbage bytes rather than stalling; exact `0`-delta stall occurs at `GRUP` `length == 0`, non-`GRUP` `length == 0xFFFFFFEC`, and `NextChunk` `m_actualChunkSize == 0xFFFFFFFA` (plus backwards wrap for larger `0xFFFFxxxx` values).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a malformed `.esp`/`.esm` plugin. Consistent with confirmed `PB-004` malformed-input hang `S-17` -> `G-170` (`ReadGlobals` `dataLen` underflow hang).

---

## EVIDENCE_PACKET: PKT-au1a2-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-08`
- **Merged Stage-1 Leads:** `["AU-1A-2-L12"]`
- **Playbook Rule & Axes:** `PB-006` (`MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:1028-1051` (`TESDataHandler::BuildFileList`)
- **Impact Class:** `INFINITE_LOOP_HANG`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#147, #148)_STILL_PRESENT` *(PR `#147` only swaps `FindFirstFileA` -> `port::FindFirstFileModA`; PR `#148` adds cycle detection in `ApplyLoadOrder()` inside `CompileFiles()`, which runs AFTER `BuildFileList()` has ALREADY hung forever at `:1028-1051`, even for unchecked/unlisted `.esm` files in `Data\`!)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESDataHandler::BuildFileList()` topologically reorders all `.esm` files present in `Data\` by moving any master `pmaster` appearing at or after `pNode` to the head of `pNode` and **not advancing `pNode` whenever `bMoved == true`**. Because `pNode->IsInList(pmaster)` includes `pNode->m_item` itself (`pmaster == pfile`) and there is no visited set or iteration bound:
1. Any `.esm` in `Data\` listing itself in `MAST` removes and re-inserts itself at `pNode`, setting `bMoved = true` on every iteration -> deterministic startup infinite loop.
2. Any cyclic pair/chain of `.esm` files in `Data\` (`A.esm` depends on `B.esm`, `B.esm` depends on `A.esm`) ping-pongs `[A, B] -> [B, A] -> [A, B]` forever -> deterministic startup infinite loop.
3. Because `BuildFileList` scans ALL `.esm` files in `Data\` before `Plugins.txt` or PR `#148`'s `Loadorder.ini` is consulted, even an **unchecked/disabled** `.esm` in `Data\` hangs `Oblivion64.exe` before the main menu loads.
*(Secondary defects in `BuildFileList`: `:909` `pNode->RemoveHead()` leaks rejected `TESFile*`; `:1021` `delete pfile` runs with `bClearingData == false`, so `CloseTES()` returns early at `TESFile.cpp:694` without freeing `m_pFile`/`pDecompressedFormBuffer`.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.cpp:1028-1057`:
```cpp
    for (BSSimpleList<TESFile*>* pNode = GetFileList(); pNode && !pNode->IsEmpty();)
    {
        TESFile* pfile = pNode->m_item;
        bool bMoved = false;
        if (pfile->GetMaster())
        {
            pfile->GenIndexTable(GetFileList(), false);
            for (UInt32 i = 0; i < pfile->GetMasterCount(); i++)
            {
                TESFile* pmaster = pfile->GetIndexFile(i + 1);
                if (!pmaster)
                    continue;
                if (!pNode->IsInList(pmaster))
                    continue;
                pNode->Remove(pmaster);
                pNode->AddHead(pmaster);
                bMoved = true;
            }
        }
        if (!bMoved)
            pNode = pNode->m_pkNext;
    }
    for (BSSimpleList<TESFile*>* pNode = GetFileList(); pNode && !pNode->IsEmpty(); pNode = pNode->m_pkNext)
        pNode->m_item->GenIndexTable(GetFileList(), false);
    for (BSSimpleList<TESFile*>* pNode = GetFileList(); pNode && pNode->GetItem(); pNode = pNode->m_pkNext)
        pNode->m_item->CloseTES();
    return true;
```

`src/TESShared/TESDataHandler.cpp:898-913` & `1011-1024` (secondary leak / skipped cleanup):
```cpp
            if (result)
                pNode->RemoveHead();
            else
                pNode = pNode->m_pkNext;
```
```cpp
        if (hFind == INVALID_HANDLE_VALUE)
        {
            if (!pCheck->GetNext() && pPrevNode)
            {
                pPrevNode->Remove(pfile);
                pCheck = pPrevNode->m_pkNext;
            }
            else
                pCheck->RemoveHead();
            delete pfile;
        }
```

`src/TESShared/TESFile.cpp:692-699`:
```cpp
bool TESFile::CloseTES()
{
    if (pDataHandler && !pDataHandler->GetClearingData())
        return true;
    CloseAllOpenGroups();
    ReleaseFileStream();
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Startup caller | `TES::TES -> pDataHandler->BuildFileList` (`TES.cpp:4685`) | `NO` | Runs unconditionally on every launch before `Plugins.txt` / `Loadorder.ini` / `CompileFiles` |
| Reload caller | `TESSaveLoadGame::RevertCurrentChanges` (`TESSaveLoadGame.cpp:6434`) | `NO` | Calls `pDataHandler->BuildFileList("Data\\")` |
| PR `#148` order | `TESDataHandler::ApplyLoadOrder` (`pr_diff_AU-1A-2.txt`, `CompileFiles`) | `NO` (too late) | Only runs inside `CompileFiles()`, AFTER `BuildFileList()` has already hung forever |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Place a minimal `.esm` (`TES4` flag `0x01` Master) named `SelfMaster.esm` in `Data\` with a single `MAST` subrecord `"SelfMaster.esm\0"` (or two `.esm` files `CycleA.esm` <-> `CycleB.esm`). Do NOT even enable it in `Plugins.txt`.
- **T1:** Launch `Oblivion64.exe`. `TES::TES` (`TES.cpp:4685`) calls `pDataHandler->BuildFileList("Data\\")`.
- **T2:** `BuildFileList` discovers `SelfMaster.esm` (`GetMaster() == true`) and inserts it into `listFiles`.
- **T3:** At `TESDataHandler.cpp:1028`, when `pNode->m_item == SelfMaster.esm`, `GenIndexTable` maps `GetIndexFile(1)` to `SelfMaster.esm`. `pNode->IsInList(SelfMaster.esm)` returns `true`.
- **T4:** `pNode->Remove(SelfMaster.esm)` and `pNode->AddHead(SelfMaster.esm)` leave `pNode->m_item == SelfMaster.esm` and set `bMoved = true`. `pNode` never advances — `Oblivion64.exe` hangs permanently at 100% CPU before reaching the main menu (both on `main` and with PR `#148` applied!).

### Block 6: Sibling & Ripple-Surface Inventory
- **PR `#148` Contrast:** PR `#148`'s `ApplyLoadOrder()` explicitly handles both self-masters (`if (!_stricmp(pName, pFile->GetFilename())) continue;`) and cycles (`if (uiChosen == 0xFFFFFFFF) { Warning("...cycle"); break; }`), proving cyclic/self-master load orders are a real concern actively targeted by upstream — yet `BuildFileList()` runs first and hangs before `ApplyLoadOrder()` is ever reached!
- **PR `#71` Partial Mitigation of Secondary Leak:** PR `#71` adds `ReleaseFileStream()` to `~TESFile()`, mitigating the `m_pFile` handle leak on `delete pfile` (`:1021`), but does not touch the `:1028-1051` infinite loop.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a self-master or cyclically dependent `.esm` file to exist in `Data\` (note: `.esp` files without the `0x01` Master header flag skip `:1034 if (pfile->GetMaster())`). Because modders/tools occasionally create circular ESM dependencies or drop broken ESMs in `Data\` while leaving them disabled in `Plugins.txt`/`Loadorder.ini`, hanging even on *disabled* `.esm` files (and defeating PR `#148`'s cycle detector) is a crisp, high-value defect.

---

## EVIDENCE_PACKET: PKT-au1a2-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-09`
- **Merged Stage-1 Leads:** `["AU-1A-2-L13"]`
- **Playbook Rule & Axes:** `PB-006` (`MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:461, 1606-1641, 2090` (`TESDataHandler::GetNextIDUnlocked`, `TESDataHandler::GetNextID`, `TESDataHandler::TESDataHandler`)
- **Impact Class:** `INFINITE_LOOP_HANG`
- **`pr_relation`:** `COVERED_BY_OPEN_PR(#71)` *(PR `#71` initializes `iNextID = iNextIDStart (0xFF000800u)` in ctor/`:474` and `ClearData`:2134, and rewrites `GetNextIDUnlocked()` with a full-cycle bound `while (iNextID != firstID)` terminating cleanly on exhaustion.)*

### Block 2: Defect Claim & Violated Engine Invariant
1. **Unbounded Saturation Spin Holding Global Lock:** `TESDataHandler::GetNextID()` acquires `TESForm::ScopedAllFormsLock` and calls `GetNextIDUnlocked()`, whose `for (;;)` / `while (TESForm::allForms.GetAt(AdvanceCreatedRefIDInline(iNextID), form) || pSaveLoadGame->IsFormIDInChangesMap(iNextID));` loop has no wrap-cycle counter. If all `16,775,168` dynamic `0xFF000800..0xFFFFFFFF` IDs become occupied in `allForms` + `m_pChanges`, the thread spins forever holding `ScopedAllFormsLock`, deadlocking the entire engine.
2. **Wrong Initial Prefix (`0x800` vs `0xFF000800`):** `TESDataHandler::TESDataHandler()` (`:461`) initializes `iNextID = 0x800` (missing the `0xFF000000` created-form prefix) with `SetSaveLoad(false)`. When `Main.cpp:3252` executes `pPlayer = new PlayerCharacter;` *before* `CompileFiles()`, `TESForm::TESForm()` (`TESForm.cpp:1610`) calls `GetNextIDUnlocked()` and hands out base-master-range ID `0x00000800` (advancing `iNextID` within `0x00xxxxxx` until `CompileFiles()` resets `iNextID = 0xFF000800` at `:1143`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.cpp:458-466`:
```cpp
TESDataHandler::TESDataHandler()
    : arrayInteriorCells(0, 1)
{
    iNextID = 0x800;
    iNumCompile = 0;
    pActiveFile = 0;
    bMasterSave = 0;
    bSaveLoadGame = 0;
    SetSaveLoad(false);
```

`src/TESShared/TESDataHandler.cpp:1606-1635`:
```cpp
#ifdef VIBLIVION
UInt32 TESDataHandler::GetNextIDUnlocked()
{
    TESForm* form;
    for (;;)
    {
        UInt32 iRetID = iNextID;
#if OBLIVION_VERSION < OBLIVION_1_2_0416
        while (TESForm::allForms.GetAt(++iNextID, form));
        if (!pSaveLoadGame->IsFormIDInChangesMap(iRetID) && !TESForm::allForms.GetAt(iRetID, form))
#else
        while (TESForm::allForms.GetAt(AdvanceCreatedRefIDInline(iNextID), form) || pSaveLoadGame->IsFormIDInChangesMap(iNextID));
        if (!TESForm::allForms.GetAt(iRetID, form) && !pSaveLoadGame->IsFormIDInChangesMap(iRetID))
#endif
            return iRetID;
    }
}
#endif

UInt32 TESDataHandler::GetNextID()
{
#ifdef VIBLIVION
    TESForm::ScopedAllFormsLock kAllFormsLock;
    return GetNextIDUnlocked();
```

`src/Oblivion/Misc/Main.cpp:3252-3259` & `src/TESShared/TESForm.cpp:1603-1616`:
```cpp
    pPlayer = new PlayerCharacter;
    pPlayer->SetFormID(0x14, true);

    SendInitFlowMessage("Loading Files...");
    pDataHandler->CompileFiles(false, false);
```
```cpp
#ifdef VIBLIVION
    if (pDataHandler && !pDataHandler->GetSaveLoad())
    {
        TESFile* file = (TESFile*)pDataHandler->GetActiveFile();
        if (file)
            SetFile(file);
        ScopedAllFormsLock kAllFormsLock;
        UInt32 uiNextID = pDataHandler->GetNextIDUnlocked();
        if (uiNextID <= 0x7FF)
            uiNextID = 0x800;
        this->iFormID = uiNextID;
        TESForm::allForms.SetAt(this->iFormID, this);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Pre-compile caller | `Main.cpp:3252 -> PlayerCharacter() -> TESForm()` (`TESForm.cpp:1610`) | `NO` (overwritten at `:3253`) | Allocates `0x00000800` transiently before `SetFormID(0x14)` and `CompileFiles` resets `iNextID = 0xFF000800` |
| Runtime callers | `TESForm::TESForm` (`:1610`), `TESSaveLoadGame` (`:4356`), `EffectSetting` (`:209`) | `NO` | No saturation check; `ScopedAllFormsLock` held throughout |
| `pSaveLoadGame` | `Main.cpp` / `TES.cpp` | `YES` (non-null) | `pSaveLoadGame` is allocated before `new PlayerCharacter` and destroyed after gameplay; null deref is not reachable |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a save / long modded playthrough where all `16,775,168` IDs in `0xFF000800..0xFFFFFFFF` are present in `TESForm::allForms` or `pSaveLoadGame->m_pChanges`.
- **T1:** Any runtime form creation (`PlaceAtMe`, alchemy potion, spellmaking, projectile spawn) enters `TESForm::TESForm()` -> `TESDataHandler::GetNextIDUnlocked()` holding `TESForm::ScopedAllFormsLock`.
- **T2:** `AdvanceCreatedRefIDInline(iNextID)` wraps `0xFFFFFFFF -> 0xFF000800` endlessly without a termination check -> permanent deadlock holding `ScopedAllFormsLock`.

### Block 6: Sibling & Ripple-Surface Inventory
- **PR `#71` Verification:** PR `#71` fixes both the missing cycle guard (`do { ... } while (iNextID != firstID); Error(...); std::abort();`) and the `iNextID = 0x800` initializers (`TESDataHandler.cpp:474, 2134`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Practicality of `16.77M` ID saturation:** Occupying all `16,775,168` dynamic `0xFFxxxxxx` IDs in RAM/changes map requires extreme scale (~several GB of live/changed forms), making it a theoretical/extreme-scale `PB-006` exhaustion hazard rather than an everyday gameplay trigger.
2. **Harmless transient `iNextID = 0x800` on `Oblivion64.exe`:** `pPlayer = new PlayerCharacter` (`Main.cpp:3252`) is immediately followed by `pPlayer->SetFormID(0x14, true)` and `CompileFiles()` (`:1143`) sets `iNextID = 0xFF000800` before any real forms are created; `ClearData:2090` is inside `if (!bSaveLoadGame && pActiveFile)` which is dead in `Oblivion64.exe`. Passed forward strictly because `COVERED_BY_OPEN_PR(#71)` leads must reach Stage 3.

---

## EVIDENCE_PACKET: PKT-au1a2-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a2-10`
- **Merged Stage-1 Leads:** `["AU-1A-2-L14"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TESDataHandler.cpp:1323-1326, 1352-1357` (`TESDataHandler::ConstructObject`) & `src/TESShared/TESDataHandler.cpp:2927-2935` (`TESDataHandler::CreateBarterContainer`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#147`, `#148` and `ISSUE_TRACKER.md`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Two unchecked NULL dereferences in `TESDataHandler` survive multi-hop caller closure (while the other 4 Stage-1 `L14` sites are proven `FP-004` caller-guarded — see Block 4):
1. **`ConstructObject` null `pLastLoadedWorld` (`:1323-1326`, `:1352-1357`):** When loading a `ROAD` (`0x38`) or exterior `CELL` (`0x30`) record before any `WRLD` record exists in `listWorldSpaces`, `if (!pLastLoadedWorld) pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;` leaves `pLastLoadedWorld == nullptr` and immediately calls `pLastLoadedWorld->SetRoad(proad)` or `pLastLoadedWorld->AddCell(...)` (`0xC0000005`).
2. **`CreateBarterContainer` null `pActorlist` (`:2934-2935`):** `ExtraDataList::GetContainerChanges()` (`ExtraDataList.cpp:2419`) returns `nullptr` when a reference has no `EXTRA_CONTAINER_CHANGES`. Unlike the sibling `pmerchant` block 6 lines below (`if (pChanges)` at `:2940`), `:2935` unconditionally calls `pActorlist->CreateCopyofList(...)`, which immediately dereferences `this` in `GetOriginalContainer()` (`InventoryChanges.cpp:2417`) -> `0xC0000005`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/TESShared/TESDataHandler.cpp:1311-1365`:
```cpp
    case 0x38:
    {
        bool badd = false;
        TESRoad* proad = (TESRoad*)pnewform;
        if (!proad)
        {
            proad = new TESRoad;
            badd = true;
        }
        TESDataHandler::LoadForm(proad, file);
        if (badd)
        {
            if (!pLastLoadedWorld)
                pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;
            pLastLoadedWorld->SetRoad(proad);
            proad->pParentWorld = pLastLoadedWorld;
        }
        return 1;
    }
    case 0x30:
    {
        bool bAddCell = false;
        TESObjectCELL* pcell = (TESObjectCELL*)pnewform;
        if (!pnewform)
        {
            pnewform = new TESObjectCELL;
            pcell = (TESObjectCELL*)pnewform;
            bAddCell = true;
        }
        TESDataHandler::LoadForm(pnewform, file);
        if (bSaveLoadGame)
            pnewform->SetAltered(true);
        pnewform->SetMaster(true);
        if (bAddCell)
        {
            if (((TESObjectCELL*)pnewform)->GetInterior())
            {
                arrayInteriorCells.SetAtGrow(arrayInteriorCells.GetSize(), pcell);
            }
            else
            {
                if (!pLastLoadedWorld)
                    pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;
                if (!pLastLoadedWorld->AddCell((TESObjectCELL*)pnewform))
                {
                    Warning("Error adding %scell (%08X) to world space (%08X). Cell will be destroyed.",
                        pnewform->TESForm::GetQuestObject() ? "Persistent " : "", pnewform->GetFormID(), pLastLoadedWorld->GetFormID());
                    delete pnewform;
                    pnewform = 0;
                }
            }
        }
        pLastLoadedCell = (TESObjectCELL*)pnewform;
        return 1;
    }
```

`src/TESShared/TESDataHandler.cpp:2927-2946`:
```cpp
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

`src/TESShared/ExtraDataList.cpp:2419-2423` & `src/TESShared/InventoryChanges.cpp:2415-2418`:
```cpp
InventoryChanges* ExtraDataList::GetContainerChanges()
{
    ExtraContainerChanges* pChanges = (ExtraContainerChanges*)GetExtraData(EXTRA_CONTAINER_CHANGES);
    return pChanges ? pChanges->pChanges : 0;
}
```
```cpp
void InventoryChanges::CreateCopyofList(InventoryChanges* apCopy, TESObjectREFR* apRef, bool bdontcopyquestitems)
{
    TESContainer* pContainer = GetOriginalContainer();
    for (BSSimpleList<ContainerObject*>* pEntry = &pContainer->objectList; pEntry; pEntry = pEntry->m_pkNext)
```

`src/Oblivion/Interface/Menus/ContainerMenu.cpp:570-574`:
```cpp
    if (abBarter)
    {
        ptile->Set(Tile::eUser8, 1.0f);
        pDataHandler->CreateBarterContainer(apContainer);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| **Surviving #1** | `TESDataHandler::ConstructObject` (`:1325, 1354`) | `NO` | Null `pLastLoadedWorld` if `ROAD` or exterior `CELL` appears before any `WRLD` |
| **Surviving #2** | `ContainerMenu.cpp:573,885,997` -> `CreateBarterContainer` (`:2935`) | `NO` | No check for `apActor->GetExtra()->GetContainerChanges() != nullptr` |
| *Disproved (FP-004)* | `UnloadCell` (`:2895`) | `YES` | `TESObjectCELL::GetLand()` (`TESObjectCELL.cpp:2517-2526`) lazily allocates `pCellLand` for all non-persistent exterior cells; `pExteriorBuffer` never holds persistent (`0x400`) cells |
| *Disproved (FP-004)* | `GetCellByEditorID` (`:3138`) | `YES` | All `arrayInteriorCells` removals (`ReleaseForm:3883-3884`) immediately call `Compact()` (`:3829-3860`), leaving zero null slots |
| *Disproved (FP-004)* | `CompileFiles` (`:1080-1084`) | `YES` | `bSaveLoadGame` is initialized to `0` (`:465`) and never set `true` in `Oblivion64.exe` |
| *Disproved (FP-004)* | `FindEntryPoint` (`:3056, 3078`) | `YES` | `TESObjectCELL::BuildTeleportDoorList` (`TESObjectCELL.cpp:877`) filters `&& pref->GetTeleport()` before adding every door |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (`ConstructObject` trigger):** Load a standalone `.esm` (or first-in-load-order `.esp` without `Oblivion.esm` loaded yet, or malformed total-conversion `.esm`) containing a `ROAD` or exterior `CELL` record prior to any `WRLD` record.
- **T1:** `CompileFiles -> ConstructObjectList -> ConstructObject` hits `case 0x38` (`:1323`) or `case 0x30` (`:1352`). `pLastLoadedWorld` is `0` and `listWorldSpaces.m_item` is `0`.
- **T2:** `pLastLoadedWorld->SetRoad(proad)` (`:1325`) or `pLastLoadedWorld->AddCell(...)` (`:1354`) dereferences `nullptr` -> deterministic `0xC0000005`.
- **T3 (`CreateBarterContainer` trigger):** Open barter (`ContainerMenu::Create(apVendor, abBarter=true)`) on a merchant `TESObjectREFR*` whose `ExtraDataList` lacks `EXTRA_CONTAINER_CHANGES` (e.g., an empty/uninitialized vendor or scripted `ShowBarterMenu`/barter trigger on a ref without container changes).
- **T4:** `CreateBarterContainer` (`:2934-2935`) receives `pActorlist == nullptr` and calls `pActorlist->CreateCopyofList(...)` -> `GetOriginalContainer()` dereferences `this == nullptr` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Sibling:** `TESDataHandler::CreateBarterContainer` (`:2939-2944`) explicitly null-checks `if (pChanges)` for `pmerchant` right below the unchecked `pActorlist` call, and `ContainerMenu.cpp:519-520` explicitly null-checks `if (pinventory)` for `pPrisonContainer`, confirming `GetContainerChanges()` is legitimately nullable.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **`ConstructObject`:** In normal play with `Oblivion.esm` loaded first, `Oblivion.esm` contains `WRLD` records before exterior `CELL`/`ROAD` records; only a malformed standalone `.esm`/total-conversion plugin triggers `listWorldSpaces.m_item == nullptr`.
2. **`CreateBarterContainer`:** In vanilla gameplay, active NPC actors typically acquire `ExtraContainerChanges` during `InitInventoryIfWorn` / 3D load / AI process promotion. Stage-3 should evaluate whether a merchant NPC with zero base items/equipment (or a freshly spawned/scripted barter target whose `ExtraContainerChanges` hasn't been lazily created yet) can reach `ContainerMenu::Create(..., abBarter=true)` with `GetContainerChanges() == nullptr`.
