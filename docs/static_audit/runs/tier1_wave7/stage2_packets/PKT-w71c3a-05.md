## EVIDENCE_PACKET: PKT-w71c3a-05

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-05`
- **Source Lead(s) / Ripples:** `L-w7-1c3a-05`, `RIP-149` (closes `PlayerCharacter.cpp:3539` callsite sibling of `S-71`; related to `S-47` & `S-71`)
- **Rule / Axes / Severity:** `PB-008` | `CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::RestoreInitialState` (`src/Oblivion/AI/PlayerCharacter.cpp:3511-3545`), callers `Script::RevertWorld` (`src/TESShared/TESScriptFunctions.cpp:4040-4053`) and `WinMain` `bResetGame` (`src/Oblivion/Misc/Main.cpp:5268-5305`)
- **Line Shifts vs Stage-1:** `3511-3545`, `LoadQueuedData(0)` at `:3539` (matches `RIP-149`; Stage-1 wrote `3502-3538` / `3530`). Note `Main.cpp:6108` is inside `#ifdef XENON` (`FP-003`), while `Main.cpp:5291` and `TESScriptFunctions.cpp:4051` are live Windows x64 callers.
- **Open PR / Dedup Status:** `NONE` (distinct from `S-71` which only covers `PurgeSavedDataForLocation`/`LoadQueuedData` inside `TESSaveLoadGame.cpp`, and `S-47` which only covers `WinMain` `bResetGame`; neither covers `RestoreInitialState` directly mutating `m_pBuffer`/`m_bUseNumericIDArray` or the mid-gameplay `Script::RevertWorld` console entry point).

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::RestoreInitialState` (`PlayerCharacter.cpp:3511-3545`) performs two unsynchronized mutations against global `TESSaveLoadGame` state while `pIOManager` and `BackgroundCloneThread` remain running:
1. Lines `3528-3532`: Temporarily redirects `pSaveLoadGame->m_pBuffer` to `pInitialStateBuffer` via `SetBufferPointer`, advances it through `LoadGameData`/`LoadGame`, flips `m_bUseNumericIDArray` (`0` -> `1`), and zeroes `m_pBuffer` (`SetBufferPointer(0)`) **without acquiring `TESSaveLoadGame::SaveGameCriticalSection` and without pausing `pIOManager`**.
2. Line `3539` (`RIP-149`): Invokes `pSaveLoadGame->LoadQueuedData(0)` (`TESSaveLoadGame.cpp:4284-4310`), which mutates `m_pBuffer` across `LoadAnimations`/`LoadAttachedAnimations`/`LoadCharControllers`/`LoadHavokData` without `SaveGameCriticalSection` or pausing `pIOManager`.
- Both active Windows x64 callers—especially `Script::RevertWorld` (`TESScriptFunctions.cpp:4040-4053`, callable mid-gameplay via console `RevertWorld` while exterior streaming is active) and `WinMain` `bResetGame` (`Main.cpp:5291`)—never pause `pIOManager` or cancel queued `ModelLoader` tasks before calling `RestoreInitialState`. Concurrent `BackgroundCloneThread` execution of `TESObjectREFR::Load3D` -> `RestoreSavedAnimationData` races directly on `pSaveLoadGame->m_pBuffer` (null-pointer / wild-pointer read AV or stream corruption).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:3511-3545 (PlayerCharacter::RestoreInitialState)
void PlayerCharacter::RestoreInitialState(UInt32 aiFlags)
{
    if (appMain->GameReload())
        return;
    if (!pInitialStateBuffer)
    {
        Warning(" PlayerCharacter::RestoreInitialState(): Attempting to restore player's initial state, but the initial state buffer is empty");
        return;
    }
    pSaveLoadGame->ResetCurrentVersion();
    pSaveLoadGame->m_cCurrentVersion = pSaveLoadGame->m_cMinorVersion;
    bShowDeathMessage = 0;
    bool brestoreLoadingState = pSaveLoadGame->GetLoading();
    pSaveLoadGame->SetLoading(true);
    RevertStateInfo* prevertStateInfo = pSaveLoadGame->GetRevertStateInfo(this);
    pSaveLoadGame->m_iRevertState = TESSaveLoadGame::REVERT_BEFORE;
    Revert(aiFlags & TESSaveLoadGame::REVERT_BEFORE);
    pSaveLoadGame->SetBufferPointer((UInt8*)pInitialStateBuffer);
    UInt32 iflags;
    LoadGameData(&iflags, 4);
    pSaveLoadGame->SetUseNumericIDArray(0);
    LoadGame(iflags, aiFlags);
    pSaveLoadGame->SetBufferPointer(0);
    pSaveLoadGame->m_iRevertState = 0x60000000;
    Revert(aiFlags & 0x60000000);
    pSaveLoadGame->ProcessRevertStateInfo(this, prevertStateInfo);
    InitLoadGame(iflags, aiFlags);
    FinishInitLoadGame(iflags, aiFlags);
    pSaveLoadGame->LoadQueuedData(0);
    pSaveLoadGame->SetUseNumericIDArray(1);
    ForceChange(iflags);
    Interface::UpdateActorValue(ActorValue::VALUE_NONE);
    Interface::UpdateActorValue(ActorValue::FATIGUE);
    Interface::UpdateActorValue(ActorValue::HEALTH);
    Interface::UpdateActorValue(ActorValue::MAGICKA);
    pSaveLoadGame->SetLoading(brestoreLoadingState);
}

// src/TESShared/TESScriptFunctions.cpp:4040-4053 (Script::RevertWorld — live console caller, never pauses pIOManager)
bool Script::RevertWorld(SCRIPT_FUNCTION_ARGS)
{
    UInt32 iflags = pSaveLoadGame->GetChangeFlags(pPlayer, 0);
    pSaveLoadGame->SetLoading(true);
    pSaveLoadGame->RevertCurrentChanges(false);
    pSaveLoadGame->PerformDeferredDeletions();
    pSaveLoadGame->SetLoading(false);
    pSaveLoadGame->PerformDeferredInitActorPackages();
    g_processManager.InitPackageLocations();
    pDataHandler->UpdateAutoCalcNPCs();
    pPlayer->RestoreInitialState(iflags);
    return true;
}

// src/TESShared/TESSaveLoadGame.cpp:4284-4310 (TESSaveLoadGame::LoadQueuedData — no SaveGameCriticalSection)
void TESSaveLoadGame::LoadQueuedData(bool abUpdateWorld)
{
    if (!GetLoading())
        return;
    LoadAnimations();
    LoadAttachedAnimations();
    LoadCharControllers();
    ...
    LoadHavokData();
    FinalizeQueuedForms();
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** `Main.cpp:6108` is `#ifdef XENON` and excluded; `Main.cpp:5291` and `TESScriptFunctions.cpp:4051` are active on Windows x64.
- **Buffer lifetime check:** `pInitialStateBuffer` is allocated once in `SaveInitialState` (`Main.cpp:5192`) and freed only in `~PlayerCharacter` (`:4636`), so it does not dangle itself; the hazard is strictly the concurrent unlocked mutation of `TESSaveLoadGame::m_pBuffer` and queued load lists against `BackgroundCloneThread`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe --guard-heap 1` pinned to 2 cores (affinity `0x3`).
2. Rapidly alternate exterior cell streaming (`coc ICWaterfront`, `coc WeynonPriory`) to keep `BackgroundCloneThread` executing `Load3D` / `RestoreSavedAnimationData`, and while cells are streaming execute console `RevertWorld` (or Exit-to-Main-Menu `bResetGame`) repeatedly.
3. **Expected failure:** `0xC0000005` AV when `SetBufferPointer(0)` at `PlayerCharacter.cpp:3532` or `LoadQueuedData(0)` at `:3539` collides with `BackgroundCloneThread` dereferencing `TESSaveLoadGame::m_pBuffer`.

---
