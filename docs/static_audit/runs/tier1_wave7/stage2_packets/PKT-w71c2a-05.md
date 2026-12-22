## EVIDENCE_PACKET: PKT-w71c2a-05

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-05`
- **Source Lead(s):** `L-w7-1c2a-07`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4561-4595` (`Actor::MovetoLow`; siblings `MovetoMiddleLow:4671-4703`, `MovetoMiddleHigh:6250-6295`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::MovetoLow` invokes two synchronous script-execution entry points **before** unlinking the actor from `aeCurrentList` and replacing `pCurrentProcess`:
1. `MagicTarget::Dispel()` (`Actor.cpp:4561`), which runs `ScriptEffect::Finish()` (`ScriptEffect.cpp:52-58`) synchronously for any active scripted magic effect; and
2. `RunScript()` (`Actor.cpp:4568`, inside `if (IsDying())` immediately after `pCurrentProcess->FinishDying(this)`), which runs the actor's `Begin OnDeath` script block (`TESObjectREFR.cpp:1267-1297`).

If either script executes `Disable` on the actor (a ubiquitous vanilla and mod pattern in `Begin OnDeath` / `ScriptEffectFinish`), `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6075-6090`) removes `this` from `g_processManager`, **deletes `pCurrentProcess`**, and sets **`pCurrentProcess = 0`**. When `Dispel()` / `RunScript()` returns to `Actor::MovetoLow`, line `:4578` unconditionally executes `if (pCurrentProcess->pCurrentPackage && ...)` (and `:4567` / `:4570` if nulled by `Dispel()`), causing an immediate `0xC0000005` null-pointer crash. Similarly, in `Actor::MovetoMiddleHigh` (`:6255-6283`), `Disable()` inside `RunScript()` faults at `:6259` (`pCurrentProcess->GetCurrentFurniture()` if sitting/sleeping) or allocates and re-inserts a brand-new `MiddleHighProcess` into `g_processManager` onto a disabled actor.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4557-4595`):**
```cpp
    UInt32 aeCurrentList = pCurrentProcess->GetProcessLevel();
    Actor::DispelPermanentMagic();
    if (aeCurrentList == 1 || aeCurrentList == 0)
        UnloadPermanentMagic();
    MagicTarget::Dispel();
    if (!pDataHandler->GetClearingData() && !pSaveLoadGame->GetLoading())
        g_processManager.RemoveActorInDetectionLists(this);
    if (IsDying())
    {
        DoDeathStuff();
        pCurrentProcess->FinishDying(this);
        RunScript();
    }
    else if (IsDead(false) && !pCurrentProcess->GetProcessLevel())
        SetHavokDeath(true);
    g_processManager.RemoveReference(this, (PROCESS_TYPE)aeCurrentList);
    bool baddcombat = false;
    TESForm* ptarget = 0;
    UInt8 bevalflag;
    bevalflag = IsContinuingPackageforPC();
    bool startCombat = false;
    if (pCurrentProcess->pCurrentPackage && pCurrentProcess->pCurrentPackage->IsInterruptPackage())
    {
...
    }
    LowProcess* pNewProcess = new LowProcess;
    pNewProcess->Copy(pCurrentProcess);
    delete pCurrentProcess;
    pCurrentProcess = pNewProcess;
```

**Re-Entrant Script & Teardown Callees:**
- `src/TESShared/TESObjectREFR.cpp:1286-1296` (`TESObjectREFR::RunScript`):
  ```cpp
    Script* pScript = pList->GetScript();
    if (pScript)
    {
        ScriptLocals* pscriptlocals = pList->GetScriptLocals();
        if (pScript->Run(this, pscriptlocals, 0, 0))
            bInvalidateCellList = true;
  ```
- `src/Oblivion/Magic/ScriptEffect.cpp:52-58`:
  ```cpp
  void ScriptEffect::Finish()
  {
      if (pScript)
      {
          if (!pSaveLoadGame->GetSaveGameLoading() || pSaveLoadGame->GetIniting())
              this->pScript->RunScriptEffectFinish(pTarget->GetTargetStatsObject(), pEffectLocals);
      }
  ```
- `src/TESShared/TESObjectREFR.cpp:6075-6090` (`TESObjectREFR::Disable`):
  ```cpp
        g_processManager.RemoveReference((MobileObject*)this, ((MobileObject*)this)->GetCurrentProccesType());
        ...
        if (((MobileObject*)this)->GetCurrentAIProcess())
        {
            ...
            if (((MobileObject*)this)->GetCurrentAIProcess())
                delete ((MobileObject*)this)->GetCurrentAIProcess();
            ((MobileObject*)this)->pCurrentProcess = 0;
        }
  ```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven for the `Dispel()`/`RunScript()` re-entrancy path: `pCurrentProcess` is non-null on entry, then synchronously destroyed and nulled by `this->Disable()` invoked from the actor's own `Begin OnDeath` or `Begin ScriptEffectFinish` script.
- **`FP-011` / Honest scope pruning:** Stage-1's primary claim about `pCurrentProcess->GetCommandingActor()->IsPc()` at `Actor.cpp:4605` is **non-crashing on Windows x64 MSVC** because `Actor::IsPc()` (`Actor.cpp:7324`) is non-virtual `return this == (Actor*)pPlayer;` and never dereferences `this` (same class as `FP-011`). Likewise, `pCurrentProcess` on entry (`:4557`) is non-null across all three callers (`Actor.cpp:1766`, `MobileObject.cpp:320`, `TESObjectREFR.cpp:802`). The surviving defect is strictly the synchronous `Dispel()` / `RunScript()` -> `Disable()` -> null `pCurrentProcess` crash at `:4567/:4570/:4578`.

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a minimal `.esp` placing a persistent NPC with an attached object script: `Begin OnDeath; Disable; End` (or cast a custom spell whose `Begin ScriptEffectFinish; Disable; End` runs on dispel).
2. Kill the NPC (so `eLifeState == ACTOR_LIFE_STATE_DYING`) or cast the `ScriptEffectFinish`-`Disable` spell on the persistent NPC, then immediately `coc` to a distant interior cell (triggering `Actor::ChangeProcessLevel` -> `MovetoLow` on the persistent NPC).
3. Observe deterministic `0xC0000005` null read AV at `Actor::MovetoLow` (`Actor.cpp:4578` `pCurrentProcess->pCurrentPackage`).

---
