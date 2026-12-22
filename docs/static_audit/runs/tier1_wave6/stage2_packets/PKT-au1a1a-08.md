## EVIDENCE_PACKET: PKT-au1a1a-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1a1a-08`
- **Merged Stage-1 Leads:** `["AU-1A-1a-L10"]`
- **Playbook Rule & Axes:** `PB-012` / `PB-004` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TESSaveLoadGame.cpp:3783-3791, 3899-3916` (`TESSaveLoadGame::SaveFileName` / `TESSaveLoadGame::LoadFileName`)
- **Impact Class:** `UNINIT_STACK_READ` & `HEAP_STACK_OVERFLOW` (over-read from temp-effects slab / `UInt8` length truncation)
- **`pr_relation`:** `NONE` *(Untouched by PRs `#71`, `#115`, `#144`, and not tracked in `G-*` or `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::SaveFileName` and `LoadFileName` serialize decal texture paths for `BSTempEffectDecal` and `BSTempEffectGeometryDecal` inside the `LoadFinalData` temp-effects buffer. Both callers (`BSTempEffectDecal::LoadGame:184-186`, `BSTempEffectGeometryDecal::LoadGame:242-244`) pass an **uninitialized** stack buffer `char ptextureFileName[0x104]` and guard `tes->CreateTextureImage(ptextureFileName, 0, 0)` solely on `if (pSaveLoadGame->LoadFileName(ptextureFileName))`. When `SaveFileName(nullptr)` legitimately saves `clength = 0` (when `pDecalData->spDecalTexture == nullptr`), `LoadFileName` skips `memset(apFileName, 0, MAX_PATH)` because `if (clength)` is false, executes `memcpy(result, pos, 0)`, and returns **non-null `apFileName` pointing to uninitialized stack garbage**, which both callers immediately pass to `tes->CreateTextureImage` as a NUL-terminated path! Additionally, `LoadFileName` reads up to 255 bytes from `m_pBuffer` without checking remaining `LoadFinalData` slab bounds (heap over-read on truncated temp-effects buffers), and `SaveFileName` truncates paths `>= 256` chars to `UInt8`. *(Note: Stage-1's `MAX_PATH` overflow and `memcpy(nullptr, pos, 0)` sub-claims are disproven because both callers pass non-null `char[0x104]` == `260` == `MAX_PATH`.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `SaveFileName` and `LoadFileName` (`src/TESShared/TESSaveLoadGame.cpp:3783-3791, 3899-3916`)
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3783-3791
void TESSaveLoadGame::SaveFileName(const char* apFileName)
{
    UInt8 clength = 0;
    if (apFileName)
        clength = strlen(apFileName);
    SaveGameData(&clength, 1);
    if (clength)
        SaveGameData((void*)apFileName, clength);
}
```
```cpp
// src/TESShared/TESSaveLoadGame.cpp:3899-3916
char* TESSaveLoadGame::LoadFileName(char* apFileName)
{
    UInt8 clength = *(UInt8*)m_pBuffer; m_pBuffer = (UInt8*)m_pBuffer + 1;
    char* result = apFileName;
    if (clength)
    {
        if (!apFileName)
        {
            result = (char*)FormHeap_Allocate(clength + 1);
            memset(result, 0, clength + 1);
        }
        else
            memset(apFileName, 0, MAX_PATH);
    }
    void*& pos = pSaveLoadGame->m_pBuffer;
    memcpy(result, pos, clength);
    pos = (UInt8*)pos + clength;
    return result;
}
```

#### 2. Caller #1: `BSTempEffectDecal::SaveGame` & `LoadGame` (`src/TESShared/TempEffects/BSTempEffectDecal.cpp:128-135, 180-188`)
```cpp
// src/TESShared/TempEffects/BSTempEffectDecal.cpp:128-135
    NiSourceTexture* pTexture = pDecalData->spDecalTexture;
    const char* pFileName;
    if (pTexture)
        pFileName = pTexture->GetFilename();
    else
        pFileName = 0;
    pSaveLoadGame->SaveFileName(pFileName);
```
```cpp
// src/TESShared/TempEffects/BSTempEffectDecal.cpp:180-188
    bool bvalid = BSTempEffect::LoadGame();
    pDecalData = new DECAL_DATA();
    char ptextureFileName[0x104];
    if (pSaveLoadGame->LoadFileName(ptextureFileName))
        pDecalData->spDecalTexture = tes->CreateTextureImage(ptextureFileName, 0, 0);
    if (!pDecalData->spDecalTexture)
        bvalid = false;
```

#### 3. Caller #2: `BSTempEffectGeometryDecal::SaveGame` & `LoadGame` (`src/TESShared/TempEffects/BSTempEffectGeometryDecal.cpp:177-184, 238-246`)
```cpp
// src/TESShared/TempEffects/BSTempEffectGeometryDecal.cpp:177-184
    NiSourceTexture* pTexture = pDecalData->spDecalTexture;
    const char* pFileName;
    if (pTexture)
        pFileName = pTexture->GetFilename();
    else
        pFileName = 0;
    pSaveLoadGame->SaveFileName(pFileName);
```
```cpp
// src/TESShared/TempEffects/BSTempEffectGeometryDecal.cpp:238-246
    bool bvalid = BSTempEffect::LoadGame();
    pDecalData = new DECAL_DATA();
    char ptextureFileName[0x104];
    if (pSaveLoadGame->LoadFileName(ptextureFileName))
        pDecalData->spDecalTexture = tes->CreateTextureImage(ptextureFileName, 0, 0);
    if (!pDecalData->spDecalTexture)
        bvalid = false;
```

#### 4. `LoadFinalData` exact-size slab allocation (`src/TESShared/TESSaveLoadGame.cpp:5822-5839`)
```cpp
        if (isize)
        {
            if (m_pSaveLoadStats)
                m_pSaveLoadStats->AddExtraStat(isize, "Temp Effects List");
            m_pBuffer = (UInt8*)g_formHeap.AllocateMemory(isize, 1);
            if (!m_pBuffer)
                Error("Could not create save buffer, out of memory.");
            UInt8* ptempBuffer = (UInt8*)m_pBuffer;
            if (pSaveLoadGame->m_cCurrentVersion >= 0x5E)
            {
                ReadFile(apFile, ptempBuffer, isize);
                g_processManager.LoadTempEffectsList();
            }
            if (pSaveLoadGame->m_cCurrentVersion < 0x5E)
                AdvanceBuffer(isize);
            if (ptempBuffer + isize != m_pBuffer)
                MessageHandler::pHandler->Assert("LoadTempEffectsList() call did not properly empty buffer.  See Warnings.txt for more info.");
            g_formHeap.FreeIfNotNull(ptempBuffer);
            m_pBuffer = 0;
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Save Caller #1 | `BSTempEffectDecal::SaveGame` (`BSTempEffectDecal.cpp:130-134`) | `NO` | Explicitly passes `pFileName = 0` when `spDecalTexture == nullptr`, writing `clength = 0`. |
| Save Caller #2 | `BSTempEffectGeometryDecal::SaveGame` (`BSTempEffectGeometryDecal.cpp:179-183`) | `NO` | Identically passes `pFileName = 0` when `spDecalTexture == nullptr`, writing `clength = 0`. |
| Load Caller #1 | `BSTempEffectDecal::LoadGame` (`BSTempEffectDecal.cpp:184-186`) | `NO` | Uninitialized `char ptextureFileName[0x104]`; calls `tes->CreateTextureImage(ptextureFileName, 0, 0)` whenever `LoadFileName` returns non-null (always true since `apFileName != nullptr`). |
| Load Caller #2 | `BSTempEffectGeometryDecal::LoadGame` (`BSTempEffectGeometryDecal.cpp:242-244`) | `NO` | Identical uninitialized stack buffer passed to `CreateTextureImage` on `clength == 0`. |
| Primary Sink | `TESSaveLoadGame::LoadFileName` (`TESSaveLoadGame.cpp:3901-3915`) | `NO` | Skips `memset` when `clength == 0` and returns non-null `apFileName`; does not bounds-check `clength` against `LoadFinalData` slab end. |
| Truncation Sink | `TESSaveLoadGame::SaveFileName` (`TESSaveLoadGame.cpp:3787`) | `NO` | `UInt8 clength = strlen(apFileName)` wraps lengths `256..259` modulo 256. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Uninitialized stack read on `clength == 0`):**
  - **T0:** A `BSTempEffectDecal` or `BSTempEffectGeometryDecal` with `spDecalTexture == nullptr` (or empty filename `""`) is saved via `SaveFileName(0)` -> writes `clength = 0` into the temp-effects section of `.ess` (or a crafted `.ess` temp-effects entry has `clength = 0`).
  - **T1:** On `LoadGame` -> `LoadFinalData` -> `g_processManager.LoadTempEffectsList()` -> `BSTempEffectDecal::LoadGame()` (`BSTempEffectDecal.cpp:184`), `char ptextureFileName[0x104]` is allocated uninitialized on the stack.
  - **T2:** `LoadFileName(ptextureFileName)` (`TESSaveLoadGame.cpp:3901-3915`) reads `clength == 0`, skips `if (clength)` (no `memset`), executes `memcpy(ptextureFileName, pos, 0)`, and returns `ptextureFileName` (non-null).
  - **T3:** `if (pSaveLoadGame->LoadFileName(ptextureFileName))` evaluates `true` and invokes `tes->CreateTextureImage(ptextureFileName, 0, 0)` on uninitialized stack memory (reading arbitrary stack bytes until a stray `0x00` byte, potentially past `ptextureFileName[0x104]`, and attempting filesystem/BSA lookup on garbage).
- **Path B (Heap buffer over-read on truncated temp-effects buffer):**
  - **T0:** A truncated/malformed `.ess` temp-effects block (`LoadFinalData` `isize` = e.g. 20 bytes) contains a decal record with `clength = 255` near the end of the 20-byte `m_pBuffer` slab.
  - **T1:** `LoadFileName` (`:3913`) executes `memcpy(result, pos, 255)`, reading ~240 bytes past the end of `m_pBuffer` and faulting immediately with `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Exhaustive grep confirmed `BSTempEffectDecal` and `BSTempEffectGeometryDecal` are the only two callers of `SaveFileName` / `LoadFileName` across `src/`.
- **Sink Call-Site Siblings:** `LoadFileName` itself has an `if (!apFileName)` allocation branch (`:3905-3909`) that is dead across current callers; if ever called with `nullptr` and `clength == 0`, it invokes UB `memcpy(nullptr, pos, 0)` (not counted as a crash here per `FP-004`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Severity of Path A (`clength == 0`):** If the uninitialized stack frame happens to contain a `0x00` byte within the first 260 bytes (very common on Windows x64), `CreateTextureImage` simply fails to find the garbage texture path, returns `nullptr`, and sets `bvalid = false` without crashing — though if `ptextureFileName` has no NUL byte in the 260 bytes (e.g., dirty stack memory) or triggers an inner `strcpy` into a fixed `char[260]` path buffer inside `CreateTextureImage` / `FileFinder`, it can overflow or crash.
- **Reachability of `spDecalTexture == nullptr`:** In vanilla gameplay, decals normally have a loaded texture; reaching `clength == 0` requires a decal whose texture failed to load or a crafted `.ess` temp-effects entry (and Path B requires a truncated `.ess` temp-effects section).
