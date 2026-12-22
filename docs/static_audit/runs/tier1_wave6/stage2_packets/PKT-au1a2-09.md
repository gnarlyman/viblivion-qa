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
