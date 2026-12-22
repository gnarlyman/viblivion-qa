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
