## EVIDENCE_PACKET: PKT-w71c3a-09

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-09`
- **Source Lead(s):** `L-w7-1c3a-12`
- **Rule / Axes / Severity:** `PB-002` | `TEARDOWN_ORDER`, `RAW_PTR_LIFETIME` | `MEDIUM`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::Resurrect` (`src/Oblivion/AI/PlayerCharacter.cpp:1572-1599`), `HighProcess::~HighProcess` (`src/Oblivion/AI/HighProcess.cpp:7787-7792`), `MiddleHighProcess::~MiddleHighProcess` (`src/Oblivion/AI/MiddleHighProcess.cpp:5387-5425`), `CameraCaster` (`src/TESShared/Havok/CameraCaster.h:40-76`), caller `Script::ResurrectActorFunction` (`src/TESShared/TESScriptFunctions.cpp:3733-3743`)
- **Line Shifts vs Stage-1:** `1572-1599` (Stage-1 `1563-1590`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
When `player.resurrect` is invoked (`TESScriptFunctions.cpp:3741` -> `PlayerCharacter::Resurrect` at `PlayerCharacter.cpp:1572-1599`):
1. **Live `HighProcess` teardown & state desync:** Line `1576` executes `delete pCurrentProcess;` while `pPlayer->pCurrentProcess == this`, explicitly tripping Bethesda's own fatal warning in `HighProcess::~HighProcess` (`HighProcess.cpp:7790-7791`: `"Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash."`). `MiddleHighProcess::~MiddleHighProcess` (`:5401-5421`) deletes `pWeapon`, `pTorch`, `pAmmo`, `pShield`, `pAnimation`, and nulls `pLightingProperty` / `spCharController`. `PlayerCharacter::Resurrect` then replaces `pCurrentProcess` with a blank `HighProcess` copied from a fresh `LowProcess`, calls `Actor::Resurrect(0, 0, 0)` (which immediately returns for `this == pPlayer` at `Actor.cpp:10566`), and only calls `InitHavok()` + `InitAnimation()`—leaving `pLightingProperty` null and equipped `pWeapon`/`pAmmo`/`pTorch`/`pShield` desynchronized from `ExtraWorn` inventory flags.
2. **Orphaned & leaked `CameraCaster` with live Havok phantoms:** Lines `1589, 1592` overwrite `pCameraCaster = new CameraCaster(8.0f, kFilter.GetGroup());` (or `0`) **without calling `pCameraCaster->Remove()` or `delete pCameraCaster`**. The prior `CameraCaster` is leaked on every call and its two `NiPointer<bhkSimpleShapePhantom>` objects (`spPlayerShapePhantom`, `spHorseShapePhantom`) remain permanently attached to the cell's `bhkWorld` broadphase without an owner.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:1572-1599 (PlayerCharacter::Resurrect)
void PlayerCharacter::Resurrect(bool abResetInventory, bool abAttach3D, bool abGetupResurect)
{
    fMagickaModifier = fHealthModifier = fFatigueModifier = 0.0f;
    Interface::UpdateActorValue(ActorValue::FATIGUE);
    Interface::UpdateActorValue(ActorValue::HEALTH);
    Interface::UpdateActorValue(ActorValue::MAGICKA);
    delete pCurrentProcess;
    this->pCurrentProcess = new LowProcess;
    HighProcess* phighProcess = new HighProcess;
    phighProcess->Copy(pCurrentProcess);
    g_processManager.RemoveReference(this, GetCurrentProccesType());
    delete pCurrentProcess;
    pCurrentProcess = phighProcess;
    g_processManager.RemoveReference(this, GetCurrentProccesType());
    InitHavok();
    bhkCharacterController* pcon = GetCharController();
    if (pcon)
    {
        CFilter kFilter;
        kFilter = pcon->GetCollisionFilter();
        pCameraCaster = new CameraCaster(8.0f, kFilter.GetGroup());
    }
    else
        this->pCameraCaster = 0;
    Actor::Resurrect(0, 0, 0);
    InitAnimation();
}

// src/Oblivion/AI/HighProcess.cpp:7787-7791 (HighProcess::~HighProcess)
HighProcess::~HighProcess()
{
    BaseProcess* playerProcess = pPlayer->GetCurrentAIProcess();
    if (playerProcess == this && !pDataHandler->GetClearingData())
        Warning("Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash.");

// src/TESShared/TESScriptFunctions.cpp:3733-3743 (Script::ResurrectActorFunction)
bool Script::ResurrectActorFunction(SCRIPT_FUNCTION_ARGS)
{
    Actor* pActor = dynamic_cast<Actor*>(apRefObject);
    ...
    if (pActor)
        pActor->Resurrect(true, pActor->m_spData3D != 0, iGetupResurect == 1);
    return true;
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Narrowed vs Stage-1:** `pPlayer` is intentionally never registered in `g_processManager`'s `ReferenceProcessList`s (the identical `new HighProcess; Copy; RemoveReference; delete; RemoveReference` sequence appears in `PlayerCharacter::PlayerCharacter` at `:4436-4443`), so the double `RemoveReference` is NOT a bug.
- **`FP-005`:** Unlike a one-time process-exit leak, `pCameraCaster` leaks mid-session on every `player.resurrect` AND leaves orphaned `bhkSimpleShapePhantom`s active in the cell's `bhkWorld` while `delete pCurrentProcess` destroys active player process state (`pWeapon`/`pAmmo`/`pTorch`/`pShield`/`pLightingProperty`).

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any save with a weapon/torch equipped in 3rd person (so `pCameraCaster` is attached to `bhkWorld`).
2. Run console `player.kill` (or while alive) followed by `player.resurrect`.
3. **Expected failure:** Fires `HighProcess::~HighProcess` warning, leaks the active `CameraCaster` + its `bhkWorld` phantoms, and drops `pCurrentProcess->pWeapon`/`pAmmo`/`pTorch`/`pLightingProperty` out of sync with worn equipment (attacking/unequipping/lighting updates break or fault).

---
