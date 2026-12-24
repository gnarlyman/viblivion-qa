## EVIDENCE_PACKET: PKT-w81c5mh-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-06`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L10"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.h:660`, `src/Oblivion/Magic/CommandEffect.cpp:65-71, 139-145`, `src/Oblivion/Magic/ReanimateEffect.cpp:118-124, 355-361`, `src/Oblivion/AI/ProcessLists.cpp:3492-3625` (`MiddleHighProcess::pCommandingActor`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by all open PRs and existing `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::pCommandingActor` stores a raw non-refcounted `Actor*` set by `CommandEffect::InitCommandedActor` (used by Command Humanoid/Creature, `SummonCreatureEffect`, and `ReanimateEffect`). It suffers a **triple teardown failure**: (1) `ProcessLists::ReferDestructorNullOut` never scrubs `pCommandingActor`; (2) `CommandEffect::CheckDeletedCaster` and `ReanimateEffect::CheckDeletedCaster` call `ActiveEffect::CheckDeletedCaster(apCaster)` **first** (setting `this->pCaster = 0`) and **then** call `Dispel(true)` -> `Finish()`, where `if (ptarget && pcaster)` is ALWAYS false because `pCaster` was already nulled, permanently skipping `CleanupCommandedActor(ptarget, pcaster, true)` (`SetCommandingActor(0)`); and (3) `ReanimateEffect::Finish()` explicitly passes `abClearCommandingActor = false` even on normal expiration. Deleting any `0xFFxxxxxx` commanding/reanimating caster leaves `pCommandingActor` dangling for deterministic UAF on the next AI tick or `SaveGame`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:660` & `src/Oblivion/AI/MiddleHighProcess.cpp:1903-1906`
```cpp
    Actor* pCommandingActor;            // 13C. Name src: OR PDB
```
```cpp
        UInt32 icommandingActorID = 0;
        if (pCommandingActor)
            icommandingActorID = pCommandingActor->GetFormID();
        pSaveLoadGame->SaveNumericID(&icommandingActorID, 4);
```

`src/Oblivion/Magic/ActiveEffect.cpp:675-696`
```cpp
bool ActiveEffect::CheckDeletedCaster(MagicCaster* apCaster)
{
    bool result = false;
    if (apCaster == pCaster)
    {
        this->pCaster = 0;
        result = true;
    }
    return result;
}
...
void ActiveEffect::Dispel(bool abNow)
{
    bFinished = 1;
    if (abNow)
        UpdateEffect(0.0f);
}
```

`src/Oblivion/Magic/CommandEffect.cpp:65-78, 129-145`
```cpp
void CommandEffect::Finish()
{
    Actor* ptarget = GetTarget() ? pTarget->GetTargetAsActor() : 0;
    Actor* pcaster = GetCaster() ? pCaster->GetCasterAsActor() : 0;
    if (ptarget && pcaster)
        CleanupCommandedActor(ptarget, pcaster, true);
}

void CommandEffect::InitCommandedActor(Actor* apTarget, Actor* apCaster)
{
    apTarget->ModifyDispositionTowardActor(apCaster, 100.0f);
    apTarget->GetCurrentAIProcess()->SetCommandingActor(apCaster);
```
```cpp
void CommandEffect::CleanupCommandedActor(Actor* apTarget, Actor* apCaster, bool abClearCommandingActor)
{
    if (apTarget->GetCurrentAIProcess() && abClearCommandingActor)
        apTarget->GetCurrentAIProcess()->SetCommandingActor(0);
    apTarget->ModifyDispositionTowardActor(apCaster, -100.0f);
    apTarget->MagicModActorValue(ActorValue::CONFIDENCE, -100, 0);
}

bool CommandEffect::CheckDeletedCaster(MagicCaster* apCaster)
{
    bool bresult = ActiveEffect::CheckDeletedCaster(apCaster);
    if (bresult)
        Dispel(true);
    return bresult;
}
```

`src/Oblivion/Magic/ReanimateEffect.cpp:118-124, 355-361`
```cpp
    if (GetCaster())
    {
        Actor* pcaster = this->pCaster->GetCasterAsActor();
        if (pcaster)
            CommandEffect::CleanupCommandedActor(ptarget, pcaster, false);
    }
}
```
```cpp
bool ReanimateEffect::CheckDeletedCaster(MagicCaster* apCaster)
{
    bool bresult = ActiveEffect::CheckDeletedCaster(apCaster);
    if (bresult)
        Dispel(true);
    return bresult;
}
```

`src/Oblivion/AI/ProcessLists.cpp:3573` (calls `CheckDeletedCaster` during `~TESObjectREFR`; `pCommandingActor` is never scrubbed anywhere in `ReferDestructorNullOut:3492-3625`)
```cpp
                pactor->CheckDeletedCaster(apActor->GetMagicCaster());
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `CommandEffect::InitCommandedActor` (`CommandEffect.cpp:77`), `UpdateCommandedActor` (`:109`) | `NO` | Writes raw `Actor* apCaster` into `pCommandingActor` (also called from `SummonCreatureEffect.cpp:454`, `ReanimateEffect.cpp:337`). |
| Teardown Sink 1 | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3625`) | `NO` | Zero occurrences of `GetCommandingActor`/`SetCommandingActor`. |
| Teardown Sink 2 | `CommandEffect::CheckDeletedCaster` (`CommandEffect.cpp:139-145`) -> `Finish` (`:65-71`) | `NO` (BROKEN ORDER) | `ActiveEffect::CheckDeletedCaster` clears `this->pCaster = 0` BEFORE `Dispel(true)` -> `Finish()`, making `pcaster == nullptr` and skipping `CleanupCommandedActor`. |
| Teardown Sink 3 | `ReanimateEffect::Finish` (`ReanimateEffect.cpp:118-123`) & `CheckDeletedCaster` (`:355-361`) | `NO` | Both skips on nulled `pCaster` AND passes `abClearCommandingActor = false` even on normal expiration. |
| Deref Sinks | `MiddleHighProcess::SaveGame:1905`, `HighProcess.cpp:640,668`, `Actor.cpp:4605`, `HUDInfoMenu.cpp:311` | `NO` | Unconditionally dereferences `pCommandingActor` (`->GetFormID()`, `->IsInCombat(1)`, `->GetCombatController()`, `->IsPc()`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In `Oblivion64.exe --guard-heap 1`, spawn a dynamic `0xFFxxxxxx` NPC caster `C` (e.g., `PlaceAtMe` or leveled Necromancer/Conjurer) that casts Command Humanoid/Creature or Reanimate on a persistent NPC `M`. `CommandEffect::InitCommandedActor` (`CommandEffect.cpp:77`) sets `M->pCurrentProcess->pCommandingActor = C`.
- **T1:** Delete/purge `C` (e.g., `C` dies/disables and `UnLoadAllTempData`/`pcb` frees `C`, or `DeleteFullActorCopy`). `~TESObjectREFR` calls `ProcessLists::ReferDestructorNullOut(C)`.
- **T2:** `ReferDestructorNullOut` calls `M->CheckDeletedCaster(C)` (`ProcessLists.cpp:3573`) -> `CommandEffect::CheckDeletedCaster` (`CommandEffect.cpp:141`) -> `ActiveEffect::CheckDeletedCaster` zeroes `this->pCaster = 0` (`ActiveEffect.cpp:680`) -> `Dispel(true)` invokes `CommandEffect::Finish()` (`CommandEffect.cpp:65-71`), which sees `pcaster == 0` and skips `CleanupCommandedActor`! `ReferDestructorNullOut` never scrubs `pCommandingActor`. `C` is freed.
- **T3:** On the next frame tick (`HighProcess.cpp:640 pCommandingActor->IsInCombat(1)` / `Actor.cpp:4605` / `HUDInfoMenu.cpp:311`) or on `save` (`MiddleHighProcess::SaveGame:1905 pCommandingActor->GetFormID()`), `Oblivion64.exe` dereferences freed `C` -> deterministic `0xC0000005` UAF.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ReanimateEffect::Finish` (`ReanimateEffect.cpp:122`, passes `abClearCommandingActor = false` even on normal dispel); `SummonCreatureEffect::Finish` (`SummonCreatureEffect.cpp:82-101`, uses `pTarget` as `pownerActor` rather than `pCaster`, so `SummonCreatureEffect` is safe when `pTarget` is the caster, though `ReferDestructorNullOut` still misses `pCommandingActor` if `pSummonedCreature` survives).
- **Sink Call-Site Siblings:** `Actor.cpp:4605,8970,14346`, `HighProcess.cpp:640,668,10666,10672,10854,10858`, `ProcessLists.cpp:774`, `SpectatorPackage.cpp:921,924`, `HUDInfoMenu.cpp:311`, `MiddleHighProcess.cpp:1905`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- None for `CommandEffect` / `ReanimateEffect` with a dynamic `0xFFxxxxxx` caster: `ActiveEffect::CheckDeletedCaster` unconditionally clears `this->pCaster = 0` before `Dispel(true)` runs `Finish()`, and `ReferDestructorNullOut` has zero scrub logic for `pCommandingActor`. Even `pPlayer` cannot hit this as caster (never freed), so the trigger requires a non-player `0xFFxxxxxx` caster (e.g., spawned/leveled NPC or `PlaceAtMe` caster) commanding or reanimating a surviving actor.

---
