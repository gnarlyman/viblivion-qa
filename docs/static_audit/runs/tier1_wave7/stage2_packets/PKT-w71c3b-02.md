## EVIDENCE_PACKET: PKT-w71c3b-02

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-02`
- **Source Leads:** `L-w7-1c3b-09`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:7909,7922-7923,7983-7991,8007-8014` (`PlayerCharacter::FastTravel`)
- **Rule / Invariant Axes / Severity:** `PB-001` | `RAW_PTR_LIFETIME` | **`CRITICAL`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*` (and distinct from `G-183` / `S-106` `ExtraTravelHorse::pHorse`).

### (2) Defect Claim & Violated Invariant
- `PlayerCharacter::FastTravel` caches `Creature* pHorsetoBring = this->pLastRiddenHorse;` at line `7909` (or `GetHorse()` at `7901`).
- At lines `7922-7923`, it explicitly checks whether `this->pLastRiddenHorse` is dead, disabled, or marked for delete (`IsDead(false) || GetDisabled() || GetDelete()`) and clears **`this->pLastRiddenHorse = 0;` — completely forgetting to clear the local `pHorsetoBring`!**
- Worse, lines `7975-7999` then execute a multi-hour world simulation loop (`g_processManager.UpdateHighList(3600.0f, 1)` .. `UpdateLowList(3600.0f, 1)` + `ChangeProcessLevelTempList()`), during which a non-persistent `0xFFxxxxxx` / summoned / `FADE_OUT_DELETE` / dead `pHorsetoBring` can be destroyed via `delete this` (`Actor.cpp:1730,1748,1760,1777`) or disabled (`TESObjectREFR::Disable` clears `pPlayer->pLastRiddenHorse`, NEVER the stack local `pHorsetoBring`!).
- At lines `8007-8014`, `FastTravel` unconditionally dereferences `pHorsetoBring->GetSpace()`, `SetLocationOnReference()`, `MoveRefToNewSpace(pHorsetoBring, ...)`, and `MoveHavok(0)`:
  1. **UAF (`CRITICAL`):** If `pHorsetoBring` is freed during the multi-hour simulation loop (`ChangeProcessLevelTempList` -> `delete this` on a dead/summoned/non-persistent `0xFFxxxxxx` horse), line `8007` deterministically faults (`0xC0000005`) under `--guard-heap 1`.
  2. **Dead/Disabled/Deleted Bypass:** Even when not yet freed, a dead, disabled, or `SetDelete(true)` horse rejected at `7922-7923` is still moved to the fast-travel destination at `8007-8014`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:7897-7925 (PlayerCharacter::FastTravel)
    bool bRiding = false;
    Creature* pHorsetoBring;
    if (GetHorse())
    {
        bRiding = true;
        pHorsetoBring = GetHorse();
        if (GetHorse()->IsAnOwner(pPlayer, true))
            pLastRiddenHorse = GetHorse();
    }
    else
    {
        if (this->pLastRiddenHorse && this->pLastRiddenHorse->GetOwner() && !this->pLastRiddenHorse->IsAnOwner(pPlayer, true))
            this->pLastRiddenHorse = 0;
        pHorsetoBring = this->pLastRiddenHorse;
    }
    TESPackage* ppack = pCurrentProcess->GetPackageThatIsRunning();
    if (ppack && pHorsetoBring)
    {
        if (ppack->GetPackType() == 0x16)
        {
            PlaceActorOnHorse(pHorsetoBring);
            bRiding = true;
        }
        else if (ppack->GetPackType() == 0x17)
            GetOffHorseQuick();
    }
    if (this->pLastRiddenHorse && (this->pLastRiddenHorse->IsDead(false) || this->pLastRiddenHorse->GetDisabled() || this->pLastRiddenHorse->GetDelete()))
        this->pLastRiddenHorse = 0;
    // BUG: local pHorsetoBring is NOT cleared!

// src/Oblivion/AI/PlayerCharacter.cpp:7980-8015 (simulation loop -> stale pHorsetoBring deref)
        while (iSleepTime > 0)
            {
                ...
                g_processManager.UpdateHighList(3600.0f, 1);
                g_processManager.UpdateMiddleHighList(3600.0f, 1);
                g_processManager.UpdateMiddleLowList(3600.0f, 1);
                g_processManager.UpdateLowList(3600.0f, 1);
                g_processManager.ChangeProcessLevelTempList();
                iSleepTime--;
                ...
            }
    ...
    g_processManager.MoveActorsToReference(apRef);
    iSleepTime = 0;
    if (pHorsetoBring && apRef->GetSpace() == pHorsetoBring->GetSpace() && !GetHorse())
    {
        TESObjectCELL* ptelcell = apRef->GetParentCell();
        TESWorldSpace* ptelworld = apRef->GetWorldSpace();
        pHorsetoBring->SetLocationOnReference(apRef->GetLocationOnReference());
        TESObjectREFR::MoveRefToNewSpace(pHorsetoBring, ptelcell, ptelworld);
        if (tes->IsCellLoaded(ptelcell, true))
            pHorsetoBring->MoveHavok(0);
    }

// src/Oblivion/AI/Actor.cpp:1726-1778 (Actor::ChangeProcessLevel — invoked via ChangeProcessLevelTempList)
        if (pCurrentProcess->GetFadeState() == BaseProcess::FADE_OUT_DELETE)
        {
            delete this;
            return false;
        }
        ...
    case 2:
        if (CheckSummonedActor())
        {
            delete this;
            return false;
        }
        ...
    case 3:
        if (!CheckSummonedActor() && GetParentCell())
        {
            ...
            pSaveLoadGame->UnloadForm(this);
        }
        delete this;
        return false;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- `FP-004` / Dropped sub-claims from `L-w7-1c3b-09`:
  - `TESForm::GetFormByNumericID(0x3A)` (`7960`): `0x3A` (`TimeScale`) is a permanent `Oblivion.esm` global (`FP-004`, dropped).
  - `dynamic_cast<SunDamageEffect*>(pactiveEffect)` (`8067-8068` and `GoToExteriorJailMarker:7854`): `SunDamageEffect::Instantiate` (`SunDamageEffect.cpp:255`) is the sole factory registered for `MagicSystem::SUN_DAMAGE` (`'GDUS'`), so every `'GDUS'` `ActiveEffect` is a `SunDamageEffect` (`FP-004`, dropped).
- For `pHorsetoBring`: `TESObjectREFR::Disable` (`TESObjectREFR.cpp:6069`) clears `pPlayer->pLastRiddenHorse`, NOT the stack local `pHorsetoBring`, and `Actor::Kill` does not clear `pLastRiddenHorse` at all. Line `7922-7923` itself proves dead/disabled/deleted horses reach `FastTravel` in `pLastRiddenHorse`. `ChangeProcessLevelTempList` runs synchronously inside `FastTravel` between `7909` and `8007`, freeing non-persistent `0xFFxxxxxx` / summoned / `FADE_OUT_DELETE` horses while `pHorsetoBring` remains live on the stack.
- `FP-010`: `0xFFxxxxxx` `PlaceAtMe`/summoned horses are non-persistent and deleted on demotion to Low process (`Actor.cpp:1777`) or summon expiry (`1748, 1760`).

### (5) Minimal Stage-4 Runtime Repro Sketch
- Launch `Oblivion64.exe --guard-heap 1`.
- In an exterior cell (e.g., `coc AnvilBay`), spawn a non-persistent `0xFFxxxxxx` horse (`player.placeatme 00032BF5 1`), mount it (sets `pLastRiddenHorse`), dismount, and either kill it (`<horseRef>.kill`) or trigger `FADE_OUT_DELETE` / script delete / summon expiry so it deletes during multi-hour travel simulation.
- Open the World Map and fast travel across Cyrodiil (e.g., to Cheydinhal / Bruma, `iSleepTime >= 10` hours).
- **Oracle:** Either immediate `0xC0000005` UAF at `PlayerCharacter.cpp:8007` (`pHorsetoBring->GetSpace()`) when the `0xFFxxxxxx` horse is freed during `ChangeProcessLevelTempList`, or (if still alive/corpse) the dead/disabled horse is erroneously teleported to the destination despite `7922-7923` clearing `this->pLastRiddenHorse`.

---
