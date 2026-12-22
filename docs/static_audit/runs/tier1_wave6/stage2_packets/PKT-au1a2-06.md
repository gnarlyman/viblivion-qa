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
