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
