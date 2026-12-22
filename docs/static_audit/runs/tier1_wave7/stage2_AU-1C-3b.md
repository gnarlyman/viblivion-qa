### DECISIONS_JSON
```json
{
  "slice_id": "AU-1C-3b",
  "audit_unit_id": "AU-1C-3-2",
  "killed_leads": [
    {
      "lead_id": "L-w7-1c3b-02",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "AU-1C-3a:L-w7-1c3a-01",
      "kill_proof": "Primary RIP-017 pGrabbedObject raw TESObjectREFR* UAF is owned by AU-1C-3a:L-w7-1c3a-01. The distinct CreateMouseSpring:9239 null-deref sink (apObject->IsActor() two lines before if (!apObject) at 9241, reachable via UpdateDropSpring:4101 after missing-ESP InitLoadGame) has been preserved and folded into PKT-w71c3b-04."
    },
    {
      "lead_id": "L-w7-1c3b-03",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-1",
      "kill_proof": "PlayerCharacter.cpp:6130-6131 computes UInt16 isize = GetSaveSize(iflags); pSaveLoadGame->CreateBuffer(isize + 4);. Because CreateBuffer(UInt32 aiSize) (TESSaveLoadGame.cpp:2060) takes UInt32 and C++ integral promotion widens isize to int before + 4, 0xFFFF + 4 evaluates to 65539 with NO S-59 UInt16 addition wraparound and no 16-bit BufferHeader::iSize written. The inherited UInt16 GetSaveSize wraparound is a duplicate of S-1 (and AU-1C-3a:L-w7-1c3a-04), and SaveInitialState is only invoked once at cold startup (Main.cpp:5192; Main.cpp:6018 is #ifdef XENON dead per FP-003)."
    },
    {
      "lead_id": "L-w7-1c3b-05",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "dup_of": "S-91",
      "kill_proof": "Primary RIP-189 RemoveStolenItems (PlayerCharacter.cpp:6726) and RemoveNonStolenItems (PlayerCharacter.cpp:7793) UAF is already covered by S-91 (which explicitly cites PlayerCharacter.cpp:7793 and InventoryChanges.cpp:7496). Secondary checks: pPrisonContainer is cleared in Revert:1804, SetEscaped:3458, GoToExteriorJailMarker:7834, ContainerMenu.cpp:524, and re-resolved via GetFormByNumericID in InitLoadGame:2721; JailMarkerList entries enforce GetTeleport() != nullptr in AddJailMarker:3442 (FP-004); pPlayer ExtraContainerChanges is initialized by InitDefaultWorn/inventory setup (FP-004)."
    },
    {
      "lead_id": "L-w7-1c3b-13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "In PlayerCharacter::HavokActivateDroppedReference (PlayerCharacter.cpp:6040-6064), BSSimpleList::Remove (ModifierList.cpp:854-876) calls RemoveHead (NiTSimpleList.inl:115-124) on head removal, copying N1 into &DroppedRefList (pPrev) in place and deleting N1; pNode = pPrev->m_pkNext reads valid &DroppedRefList->m_pkNext (zero UAF). Because PlayerCharacter::Update:5267 runs HavokActivateDroppedReference every frame, a skipped promoted head item is activated and removed on the very next frame (1-frame delay only). Flag 0x400000 (IsRecentPCDrop) is exclusively set at PlayerCharacter.cpp:1723 and cleared only at 6055 immediately after DroppedRefList.Remove(pref), so ~TESObjectREFR:3244-3245 always scrubs destroyed dropped refs."
    }
  ],
  "survived_packets": [
    "PKT-w71c3b-01",
    "PKT-w71c3b-02",
    "PKT-w71c3b-03",
    "PKT-w71c3b-04",
    "PKT-w71c3b-05",
    "PKT-w71c3b-06",
    "PKT-w71c3b-07",
    "PKT-w71c3b-08"
  ],
  "ripple_checks": [
    {
      "ripple_id": "RIP-127",
      "status": "SAFE",
      "ref": "PlayerCharacter.cpp:6131 passes UInt16 isize + 4 to TESSaveLoadGame::CreateBuffer(UInt32 aiSize) (TESSaveLoadGame.cpp:2060): C++ integral promotion evaluates 65535 + 4 = 65539 with no S-59 UInt16 addition wraparound and no 16-bit BufferHeader::iSize; inherited UInt16 GetSaveSize wraparound is dup of S-1 / AU-1C-3a:L-w7-1c3a-04 and only runs once at cold startup (Main.cpp:5192)."
    },
    {
      "ripple_id": "RIP-189",
      "status": "SAFE",
      "ref": "PlayerCharacter.cpp:6726 (PayFine) and :7793 (GoToExteriorJailMarker) are already covered by S-91's InventoryChanges.cpp root-cause fix; no independent UAF exists at these call sites (pPrisonContainer cleared in Revert:1804 and resolved in InitLoadGame:2721; HighProcess.cpp:2931 is outside AU-1C-3b)."
    }
  ],
  "new_ripples": [
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/TESShared/TESScriptFunctions.cpp:9474-9490 (Script::AdvancePCSkill)",
      "reason": "Mirrors AdvanceSkill:8314 unchecked phudMainMenu->IsLevelUpIconVisible() null deref when HUDMainMenu is absent, unbounded sprintf into char acMessage[500] (9477, 9489), and dereferences pSound->Play(false) at 9482 before if (pSound) at 9483.",
      "parent_pkt": "PKT-w71c3b-07"
    },
    {
      "kind": "CALLEE_CONTRACT",
      "target": "src/TESShared/Havok/CameraCaster.cpp:568-571 (CameraCaster::KeepOutOfCharacter)",
      "reason": "Evaluates (apController && apController->phkObject ? ...->getShapePhantom() : 0)->getCollidable() and ->getWorld(), deterministically null-derefing whenever UpdateChaseCamera:8808-8809 passes a null or uninitialized bhkCharacterController.",
      "parent_pkt": "PKT-w71c3b-06"
    },
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/OBSE/Commands_Player.cpp:169-170 (Cmd_SetPlayerSkeletonPath_Execute)",
      "reason": "Reassigns p3rdPersonCamera and p1stPersonCamera from GetObjectByName(\"Camera01\") without null validation or fallback, letting null p1stPersonCamera reach UpdateCamera:10883.",
      "parent_pkt": "PKT-w71c3b-06"
    }
  ]
}
```

---

## EVIDENCE_PACKET: PKT-w71c3b-01

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-01`
- **Source Leads:** `L-w7-1c3b-01`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:8830,8848,8853-8864` (`PlayerCharacter::UpdateChaseCamera`), `src/Oblivion/AI/PlayerCharacter.cpp:2164`, `src/Oblivion/AI/PlayerCharacter.h:1949` (`Actor* pHorseAlpha`)
- **Rule / Invariant Axes / Severity:** `PB-001` | `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY` | **`CRITICAL`**
- **PR Relation:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` (PR #115 / fork#16 modifies `8853-8862` to advance `fHorseAlpha` by `fChaseStepDt * 4.0`, where `fChaseStepDt == 0.0f` outside simulation ticks/dialog/RaceSexMenu — leaving `pHorseAlpha` completely unscrubbed and freezing/extending the non-null window on non-sim interpolated frames)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`. Note `AU-1C-3a:L-w7-1c3a-02` listed `pHorseAlpha` in its `Revert()` raw-pointer inventory; `AU-1C-3b` owns the actual assignment and UAF dereference sink (`UpdateChaseCamera:8830,8848,8853-8864` and `UpdateCamera:10908`).

### (2) Defect Claim & Violated Invariant
- Global raw pointer `Actor* pHorseAlpha` (`PlayerCharacter.cpp:2164`) is assigned `phorse` whenever the 3rd-person chase camera fades the player and mounted horse (`UpdateChaseCamera:8830, 8848`).
- After dismounting (`!phorse && pHorseAlpha`), `UpdateChaseCamera:8853-8864` dereferences `pHorseAlpha->UpdateAlpha()` (`8862`) on every 3rd-person camera tick until `fHorseAlpha` reaches `1.0f` (`0.25s` at `4.0/s`, or indefinitely while paused/in menus/non-sim frames under PR #115).
- **Violated Invariant (`RAW_PTR_LIFETIME`):** Across the entire codebase (all 10 occurrences of `pHorseAlpha` verified), `pHorseAlpha` is **never scrubbed** in `TESObjectREFR::~TESObjectREFR`, `TESObjectREFR::Disable`, `Actor::~Actor`, `ProcessLists::ReferDestructorNullOut`, `PlayerCharacter::Revert`, or `PlayerCharacter::LoadGame`. It is only cleared when `fHorseAlpha == 1.0f` (`8864`) or when switching to 1st person while mounted (`UpdateCamera:10908`).
- Destroying a `0xFFxxxxxx` (`PlaceAtMe`/summoned/dynamic) horse while `pHorseAlpha` points to it — via `disable`+`pcb`/cell eviction, `Actor::ChangeProcessLevel` `delete this` (`Actor.cpp:1730,1748,1760,1777`), or `LoadGame`/`Revert` into a 3rd-person save — leaves `pHorseAlpha` dangling and causes a deterministic `0xC0000005` UAF in `pHorseAlpha->UpdateAlpha()` (`8862`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.h:1949
extern Actor* pHorseAlpha;

// src/Oblivion/AI/PlayerCharacter.cpp:2164
Actor* pHorseAlpha;

// src/Oblivion/AI/PlayerCharacter.cpp:8817-8865 (PlayerCharacter::UpdateChaseCamera)
    if (bFadeOut)
    {
        if (fPlayerCameraAlpha > 0.0f)
        {
            fPlayerCameraAlpha = fPlayerCameraAlpha - appTimer.GetSeconds() * 4.0;
            if (fPlayerCameraAlpha < 0.0f)
                fPlayerCameraAlpha = 0.0f;
            UpdateAlpha();
            if (phorse)
            {
                fHorseAlpha = fPlayerCameraAlpha;
                pHorseAlpha = phorse;
                phorse->UpdateAlpha();
            }
        }
    }
    else if (fPlayerCameraAlpha < 1.0f)
    {
        fPlayerCameraAlpha = fPlayerCameraAlpha + appTimer.GetSeconds() * 4.0;
        if (fPlayerCameraAlpha > 1.0f)
            fPlayerCameraAlpha = 1.0f;
        UpdateAlpha();
        if (phorse)
        {
            fHorseAlpha = fPlayerCameraAlpha;
            pHorseAlpha = phorse;
            phorse->UpdateAlpha();
        }
    }
    // A horse the player dismounted fades back in on its own.
    if (!phorse && pHorseAlpha)
    {
        fHorseAlpha = fHorseAlpha + appTimer.GetSeconds() * 4.0;
        if (fHorseAlpha > 1.0f)
            fHorseAlpha = 1.0f;
        pHorseAlpha->UpdateAlpha();
        if (fHorseAlpha == 1.0f)
            pHorseAlpha = 0;
    }

// src/Oblivion/AI/PlayerCharacter.cpp:10903-10912 (only other write to pHorseAlpha)
        if (pCameraCaster && pCameraCaster->GetWorld())
        {
            this->pCameraCaster->Remove();
            if (GetHorse())
            {
                pHorseAlpha = 0;
                fHorseAlpha = 1.0f;
                GetHorse()->UpdateAlpha();
            }
        }

// src/Oblivion/AI/PlayerCharacter.cpp:1793-1861 (PlayerCharacter::Revert — pHorseAlpha never cleared)
void PlayerCharacter::Revert(UInt32 aiFlags)
{
    Character::Revert(aiFlags);
    if (!pSaveLoadGame->GetRevertBefore())
        return;
    ...
    PlayerCharacter::pPrisonContainer = 0;
    ...
    pPrisonMarker = 0;
    ...
    DestroyMouseSpring();
    ... // pHorseAlpha is NEVER cleared!
}

// src/TESShared/TESObjectREFR.cpp:3196-3259 (~TESObjectREFR) & :6054-6075 (Disable)
// Neither ~TESObjectREFR nor Disable clears pHorseAlpha (Disable:6069 only clears pPlayer->pLastRiddenHorse).

// src/Oblivion/AI/Actor.cpp:13219-13221 (Actor::UpdateAlpha)
    if (this == pHorseAlpha)
        ffinalAlpha = fHorseAlpha;
    SetAlpha(ffinalAlpha);
```
Repo-wide occurrence audit (10 total lines across `var\audit_tree\src`): `Actor.cpp:13172,13219`; `PlayerCharacter.cpp:2164,8830,8848,8853,8862,8864,10908`; `PlayerCharacter.h:1949`. Zero scrub sites exist.

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- `FP-001`..`FP-003`: Not applicable (Windows x64 active code; not a FormID swizzle; single-threaded main-thread UAF).
- `FP-004`: Refuted — `PlayerCharacter::Revert` and `TESObjectREFR::~TESObjectREFR` / `Disable` do not guard or scrub `pHorseAlpha`, and `LoadGame` destroys all `0xFFxxxxxx` refs from the previous session before `UpdateCamera` -> `UpdateChaseCamera` runs on the loaded 3rd-person save (where `phorse == nullptr` and `pHorseAlpha` still points to the freed horse!).
- `FP-010`: `0xFFxxxxxx` `PlaceAtMe` / summoned horses are purged by `pcb`, `Actor::ChangeProcessLevel` (`delete this`), and `LoadGame`/`Revert` regardless of `FORM_Temporary`.
- `FP-005..FP-009, FP-011..FP-013`: Not applicable.

### (5) Minimal Stage-4 Runtime Repro Sketch
- Launch `Oblivion64.exe --guard-heap 1`.
- Load or save a 3rd-person save (`save thirdperson_base` while unmounted in 3rd person).
- In exterior (e.g., `coc AnvilBay`), spawn a dynamic horse: `player.placeatme 00032BF5 1` (or any horse base form), mount it in 3rd person, back camera against a wall/object so `fPlayerCameraAlpha < 1.0f` (assigns `pHorseAlpha = phorse`).
- Open console (`~`) while faded (or immediately after dismounting) and run `load thirdperson_base` (which deletes the `0xFFxxxxxx` horse during `LoadGame`/`Revert` without clearing `pHorseAlpha`, then ticks `UpdateCamera` -> `UpdateChaseCamera` in 3rd person with `!phorse && pHorseAlpha`).
- **Oracle:** Immediate `0xC0000005` page-heap UAF inside `PlayerCharacter::UpdateChaseCamera` at `pHorseAlpha->UpdateAlpha()` (`PlayerCharacter.cpp:8862`).

---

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

## EVIDENCE_PACKET: PKT-w71c3b-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-03`
- **Source Leads:** `L-w7-1c3b-04`, `L-w7-1c3b-06` (buffer overflow sites), `L-w7-1c3b-07`, `L-w7-1c3b-08`, `L-w7-1c3b-15` (`AdvanceSkill` `pstring[500]` site)
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:6568` (`CheckPoisonWeapon`), `:6585` (`PoisonWeapon`), `:7843,7845` (`GoToExteriorJailMarker`), `:8325,8336` (`AdvanceSkill`), `:9141,9146,9148,9152,9156,9159,9163,9167,9170` (`CloneInventory3D`), `:10137,10221` (`ExportProgressData`), `:10356,10359,10367,10370` (`AddQuestStageItem`)
- **Rule / Invariant Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct file/functions from `G-166`/`S-14`, `G-174`/`S-51`, `S-43`, `S-52`, `S-58`, `S-68`, `S-72`, `S-78`, `S-93`, `S-98`, `S-103`. Consolidated by shared root cause in `PlayerCharacter.cpp` (following `S-93`/`S-98` precedent).

### (2) Defect Claim & Violated Invariant
- Seven functions in `PlayerCharacter.cpp` perform unbounded `sprintf`/`strcpy` of mod-controlled strings (weapon/poison/spell `FULL` names, skeleton `MODL` paths, quest `ICON` paths, INI `sTrackLevelUpPath`, and localized GMSTs) into fixed-size stack buffers (`256`, `260`, `500`, `2000` bytes) and `FormHeap_Allocate(MAX_PATH)` heap slabs without length checks:
  1. **`CheckPoisonWeapon:6568` (`char acText[256]`) & `PoisonWeapon:6585` (`char acText[260]`):** Overflows on any mod/OBSE-renamed weapon (`>= ~221` B) or poison (`>= ~245` B) concatenated with `sPoisonConfirmMessage`/`sPoisonBowConfirmMessage`/`sQuickKeyUsedString`.
  2. **`GoToExteriorJailMarker:7843,7845` (`char pstring[2000]`):** Calls `sprintf(pstring, "%s %s %s %s by %d.\n", pstring, ...)` inside a loop over up to 10 modified skills — **both** strict C/C++ undefined behavior (overlapping `src == dst` in `sprintf`) **and** unbounded cumulative overflow of `pstring[2000]` under long localized/modded `sYour`/`sSkillDecreased`/`sSkillIncreased` GMSTs (e.g. `10 * ~210` B > 2000 B).
  3. **`CloneInventory3D:9140-9170` (`char defaultAnim[0x104]`, `char searchName[0x104]`, `FormHeap_Allocate(MAX_PATH)`):** Prepends `"Data\\Meshes\\"` (12 B) and appends `"\\TwoHandTorchIdle.KF"` (20 B) onto `TESModel::GetModel(pBase)`, overflowing `searchName[260]` on valid `< MAX_PATH` skeleton paths (`>= 227` B) and overflowing `defaultAnim[260]` / `FormHeap_Allocate(260)` on longer paths.
  4. **`ExportProgressData:10137,10221` (`char acPath[0x104]`, `char acSpell[MAX_PATH]`):** `bTrackLevelUps` defaults to **`true`** (`PlayerCharacter.cpp:365`); `acPath[260]` overflows on `sTrackLevelUpPath >= 243` B, and `acSpell[260]` overflows on any mod spell `FULL >= 248` B when `sTrackLevelUpPath` is writable (also leaks `new BSFile` + 10 KB buffer on every level-up when `!pFile->m_bGood` at `10139-10140`).
  5. **`AddQuestStageItem:10356,10359,10367,10370` (`char picon[0x104]`, `char pfile[0x104]`):** Copies `TESQuest::GetTextureName()` and prepends `"Icons\\"` (6 B), overflowing `char[260]` on any quest `ICON >= 254` B.
  6. **`AdvanceSkill:8325,8336` (`char pstring[500]`):** Unbounded `sprintf` concatenating `sYour`, `apSkill->GetSkillName()`, `sSkillIncreased`, and `sMeditate`.
- **Violated Invariant (`BUFFER_ARITHMETIC`):** Unbounded `sprintf`/`strcpy` into fixed stack/heap buffers triggers deterministic `/GS` stack smash (`0xC0000409`) or heap overwrite (`0xC0000005` under `--guard-heap 1`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:6545-6586 (CheckPoisonWeapon & PoisonWeapon)
void PlayerCharacter::CheckPoisonWeapon(AlchemyItem* apPoison)
{
    char acText[256];
    ...
    pPendingPoison = apPoison;
    sprintf(acText, "%s%s?", (UInt8)pweapon->GetWeaponType() == WEAPON_MARKSMAN_BOW ? sPoisonBowConfirmMessage.uValue.str : sPoisonConfirmMessage.uValue.str, pweapon->GetFullName());
    Interface::CreateMessageMenu(acText, PlayerCharacter::PoisonWeapon, 2, sYes.uValue.str, sNo.uValue.str, 0);
}
void PlayerCharacter::PoisonWeapon()
{
    if (!pPlayer->pPendingPoison)
        return;
    if (Interface::GetMessageMenuResult() == 2)
    {
        char acText[260] = "";
        const char* pSuffix = sQuickKeyUsedString.uValue.str;
        AlchemyItem* pPoison = pPlayer->pPendingPoison;
        TESFullName* pName = dynamic_cast<TESFullName*>((TESForm*)pPoison);
        sprintf(acText, "%s %s", pName ? pName->GetFullName() : "", pSuffix);

// src/Oblivion/AI/PlayerCharacter.cpp:7751,7837-7847 (GoToExteriorJailMarker)
    char pstring[2000];
    ...
    for (SInt32 i = 12; i < 0x21; ++i)
    {
        TESSkill* pskill = pDataHandler->GetSkill(ActorValue::ToArrayIndex(ActorValue::SKILL, (ActorValue::Index)i));
        SInt32 iamount = FloatToInt(fTempUsage[ActorValue::ToArrayIndex(ActorValue::SKILL, (ActorValue::Index)i)]);
        if (iamount > 0 || iamount < 0)
        {
            if (i != 0x1F && i != 0x1E)
                sprintf(pstring, "%s %s %s %s by %d.\n", pstring, sYour.String(), pskill->GetSkillName(), sSkillDecreased.String(), -iamount);
            else
                sprintf(pstring, "%s %s %s %s by %d.\n", pstring, sYour.String(), pskill->GetSkillName(), sSkillIncreased.String(), iamount);
        }
    }

// src/Oblivion/AI/PlayerCharacter.cpp:9138-9170 (CloneInventory3D)
            pInventoryAnimation = new Animation;
            TESForm* pBase = GetObjectReference();
            char defaultAnim[0x104];
            sprintf(defaultAnim, "%s", TESModel::GetModel(pBase));
            char* pslash = strrchr(defaultAnim, '\\');
            if (!pslash)
                return 0;
            strcpy(pslash, "\\Idle.KF");
            char searchName[0x104];
            sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s", "Meshes", defaultAnim);
            BSSimpleList<const char*>* pkfFiles = pModelLoader->BuildFileList(searchName, TESModel::GetModel(pBase), 0);
            *pslash = 0;
            for (SInt32 n = 1; n < 6; n++)
            {
                sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s\\%sIdle.KF", "Meshes", defaultAnim, animWeaponInfo[n]);
                if (FileFinder::pFinder->Exist(searchName, 0, 0, 0xFFFFFFFF))
                {
                    char* pPath = (char*)FormHeap_Allocate(MAX_PATH);
                    strcpy(pPath, TESModel::GetModel(pBase));
                    char* pfound = strrchr(pPath, '\\');
                    if (pfound)
                    {
                        sprintf(pfound + 1, "%sIdle.KF", animWeaponInfo[n]);
                        pkfFiles->Append(pPath);
                    }
                }
                sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s\\%sTorchIdle.KF", "Meshes", defaultAnim, animWeaponInfo[n]);
                ...

// src/Oblivion/AI/PlayerCharacter.cpp:365,377,6437-6438,10134-10140,10215-10223 (ExportProgressData)
SettingT<INISettingCollection> bTrackLevelUps("bTrackLevelUps:GamePlay", true);
SettingT<INISettingCollection> sTrackLevelUpPath("sTrackLevelUpPath:GamePlay", "\\\\vault\\TES4\\LevelData\\");
...
    if (bTrackLevelUps.uValue.b)
        ExportProgressData();
...
void PlayerCharacter::ExportProgressData()
{
    char acPath[0x104];
    sprintf(acPath, "%sLevelUpData_1.txt", sTrackLevelUpPath.uValue.str);
    BSFile* pFile = new BSFile(acPath, (BSFile::OpenMode)1, 0x2800, false);
    if (!pFile || !pFile->m_bGood)
        return;
    ...
    for (BSSimpleList<SpellItem*>* pNode = &((TESActorBase*)pBase)->spellList; pNode; pNode = pNode->m_pkNext)
    {
        SpellItem* pSpell = pNode->m_item;
        if (!pSpell)
            continue;
        char acSpell[MAX_PATH];
        sprintf(acSpell, "%s (%08X),", pSpell->TESFullName::GetFullName(), pSpell->GetFormID());
        tempstring.operator+=(acSpell);
    }

// src/Oblivion/AI/PlayerCharacter.cpp:10329-10330,10356-10371 (AddQuestStageItem)
    char picon[0x104];
    char pfile[0x104];
    ...
        sprintf(picon, "%s", apNewItem->GetOwner()->GetTextureName());
        pfile[0] = 0;
        if (picon[0])
            sprintf(pfile, "%s\\%s", "Icons", picon);
    ...
    sprintf(pfile, "%s", apNewItem->GetOwner()->GetTextureName());
    picon[0] = 0;
    if (pfile[0])
        sprintf(picon, "%s\\%s", "Icons", pfile);

// src/Oblivion/AI/PlayerCharacter.cpp:8310,8325,8336 (AdvanceSkill)
        char pstring[500];
        ...
                    sprintf(pstring, "%s %s %s.  %s", sYour.String(), apSkill->GetSkillName(), sSkillIncreased.String(), sMeditate.String());
        ...
            sprintf(pstring, "%s %s %s.", sYour.String(), apSkill->GetSkillName(), sSkillIncreased.String());
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Honesty on `GoToExteriorJailMarker:7843,7845` UCRT behavior:** On Windows x64 MSVC UCRT, `sprintf(pstring, "%s ...", pstring, ...)` reads and rewrites `pstring[0..len-1]` in place before appending, so overlapping `src == dst` alone does not corrupt vanilla short strings under current UCRT (though it remains strict C/C++ UB and trips ASan/fortified CRT); however, the unbounded cumulative write into `pstring[2000]` still deterministically overflows on long GMSTs.
- **Honesty on `pPendingPoison` (`L-w7-1c3b-07` secondary claim):** `PlayerCharacter::Revert` omits clearing `pPendingPoison`, but `TESSaveLoadGame::LoadGame` and `RestoreInitialState` invoke `PlayerCharacter::LoadGame:3139` + `InitLoadGame:2710` which overwrite/resolve `pPendingPoison` before returning to gameplay, and dropping a potion from inventory does not delete its `AlchemyItem` base form — so `pPendingPoison` is NOT claimed as a `PB-001` UAF here.
- **Honesty on `ExportProgressData` `GetRace()`/`GetClass()`:** Player always has race/class by `LevelUp` (`FP-004`, omitted).
- **Primary overflow proof:** `.esp` `FULL`, `MODL`, `ICON`, and `GMST` strings (plus `setini "sTrackLevelUpPath:GamePlay" ...` and OBSE `SetName`) are unconstrained `BSStringT` / `TESModel` / `TESTexture` strings with no length cap at load time; `bTrackLevelUps` is enabled (`true`) by default. None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-ESP repro (`ExportProgressData:10137`):** Launch `Oblivion64.exe`, load any save, open console (`~`), run:
  `setini "sTrackLevelUpPath:GamePlay" "<260-char string>"`
  then `advlevel` (or advance major skills + sleep to trigger `PlayerCharacter::LevelUp`) -> immediate `0xC0000409` `/GS` stack buffer overrun in `PlayerCharacter::ExportProgressData`.
- **Minimal `.esp` repro (`CheckPoisonWeapon:6568` / `AddQuestStageItem:10359`):** Equip a mod weapon with a 240-byte `FULL` name and click any poison in inventory (or run `SetStage` on a mod quest with a 256-byte `ICON` path) -> immediate `0xC0000409` `/GS` crash.

---

## EVIDENCE_PACKET: PKT-w71c3b-04

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-04`
- **Source Leads:** `L-w7-1c3b-11`, `L-w7-1c3b-02` (distinct `CreateMouseSpring:9239` sink)
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:7138-7165` (`DestroyMouseSpring`), `:9237-9243` (`CreateMouseSpring`), `:10543-10578` (`UpdateMouseSpring`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from `S-11` (refuted `bhkUnaryAction::operator*` in `TelekinesisEffect`), `S-12` (`TelekinesisEffect::pRef` UAF), and `AU-1C-3a:L-w7-1c3a-01` (`pGrabbedObject` UAF).

### (2) Defect Claim & Violated Invariant
- Three concrete, reachable null-pointer dereferences across the player mouse-spring lifecycle:
  1. **`DestroyMouseSpring:7153-7160` (`pw == nullptr` guaranteed crash on Exit-to-Main-Menu `Revert`):** Explicitly assigns `pw = 0;` when `!GetParentCell()` (or when an interior cell lacks a `bhkWorld`), then unconditionally calls `pw->MarkForWrite()` (`7155`) and `pw->UnMarkForWrite()` (`7160`). During Exit-to-Main-Menu (`Main.cpp:5276-5285`), `pPlayer->GetParentCell()->RemoveReference(pPlayer)` sets `pPlayer->pParentCell = nullptr` (`TESObjectCELL.cpp:2892`) **before** `pSaveLoadGame->RevertCurrentChanges(false)` invokes `PlayerCharacter::Revert:1848` -> `DestroyMouseSpring()`. Whenever `spGrabSpring` is non-null (e.g., active Telekinesis when dying and selecting Main Menu on `DeathMenu`, or PauseMenu -> Exit to Main Menu while Telekinesis holds an object), `DestroyMouseSpring:7155` deterministically faults with `0xC0000005`.
  2. **`CreateMouseSpring:9239` (`apObject->IsActor()` before `if (!apObject)` at `9241`):** `LoadGame:3064` restores `eGrabType == GRAB_INVENTORY_DROP`, and `InitLoadGame:2713-2716` sets `pGrabbedObject = nullptr` if the dropped item's plugin was removed (leaving `eGrabType == GRAB_INVENTORY_DROP` and `spGrabSpring == nullptr`). `FinishInitLoadGame:4326` skips `CreateMouseSpring` because `pGrabbedObject == nullptr`, but on the very next frame `PlayerCharacter::Update:5265-5266` calls `UpdateDropSpring` (`4095-4101`), which invokes `CreateMouseSpring(nullptr, GRAB_INVENTORY_DROP, ...)`. With default `bAllowHavokGrabTheLiving == false` (`361`), `apObject->IsActor()` at `9239` immediately dereferences `nullptr` two lines before `if (!apObject || !apObject->GetParentCell()) return;` (`9241`).
  3. **`UpdateMouseSpring:10544-10545,10571`:** Dereferences `pCell->GetInterior()` and `pWorld->PickObject(pd)` unchecked (despite guarding `if (pPlayer->GetParentCell())` 29 lines later at `10573`), and dereferences `ppickedRef->Get3D()->GetWorldBound()` (`10571`) with no null check on `Get3D()` (reachable if a Telekinesis-held object loses its 3D via `Disable`/`Set3D(0)` while `spGrabSpring` still references its `hkRigidBody`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:7138-7165 (DestroyMouseSpring)
void PlayerCharacter::DestroyMouseSpring()
{
    bhkMouseSpringAction* pAction = spGrabSpring;
    if (pAction)
    {
        TESObjectCELL* pcell = GetParentCell();
        bhkWorld* pw;
        if (pcell)
        {
            if (pcell->GetInterior())
                pw = (bhkWorld*)pcell->GetExtra()->GetBHKWorld();
            else
                pw = (bhkWorld*)TESObjectCELL::spExteriorWorld;
        }
        else
            pw = 0;
        spGrabSpring->Remove();
        pw->MarkForWrite();
        hkUnaryAction* pHkAction = spGrabSpring ? (hkUnaryAction*)spGrabSpring->phkObject : 0;
        hkEntity* pEntity = pHkAction ? pHkAction->getEntity() : 0;
        if (pEntity)
            pEntity->activate();
        pw->UnMarkForWrite();
    }
    spGrabSpring = 0;
    eGrabType = PlayerCharacter::GRAB_NONE;
    pGrabbedObject = 0;
}

// src/Oblivion/Misc/Main.cpp:5276-5286 (Exit-to-Main-Menu calls RemoveReference BEFORE Revert!)
        if (pPlayer->GetParentCell())
            pPlayer->GetParentCell()->RemoveReference(pPlayer);
        ...
        pSaveLoadGame->RevertCurrentChanges(false); // -> PlayerCharacter::Revert:1848 -> DestroyMouseSpring()

// src/TESShared/TESObjectCELL.cpp:2890-2895 (RemoveReference nulls pParentCell)
    else
    {
        apRef->SetParentCell(0);
        ...
    }

// src/Oblivion/AI/PlayerCharacter.cpp:1844-1848 (Revert)
    ActiveEffect::RevertActiveEffectList(pActiveEffectList, this); // ActiveEffect::Revert is a no-op
    ...
    DestroyMouseSpring();

// src/Oblivion/AI/PlayerCharacter.cpp:9237-9243 (CreateMouseSpring)
void PlayerCharacter::CreateMouseSpring(TESObjectREFR* apObject, PlayerCharacter::GrabbingType aeGrabType, float afDistance)
{
    if (!bAllowHavokGrabTheLiving.uValue.b && apObject->IsActor() && !apObject->IsDead(false))
        return;
    if (!apObject || !apObject->GetParentCell())
        return;

// src/Oblivion/AI/PlayerCharacter.cpp:4094-4104 & 5265-5266 (UpdateDropSpring called every frame in Update)
bool PlayerCharacter::UpdateDropSpring(float afTimeDelta)
{
    if (eGrabType == PlayerCharacter::GRAB_INVENTORY_DROP)
    {
        Controls* input = appMain->GetControls();
        if (!spGrabSpring)
        {
            CreateMouseSpring((TESObjectREFR*)pGrabbedObject, PlayerCharacter::GRAB_INVENTORY_DROP, GetScale() * fPlayerDropDistance.uValue.f);
        }

// src/Oblivion/AI/PlayerCharacter.cpp:2712-2716 (InitLoadGame leaves eGrabType == GRAB_INVENTORY_DROP with pGrabbedObject == 0)
    if (pSaveLoadGame->GetCurrentVersion() >= 0x40)
    {
        UInt32 igrabbedObjectID = (UInt32)(uintptr_t)this->pGrabbedObject;
        if (igrabbedObjectID)
            this->pGrabbedObject = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(igrabbedObjectID));
    }

// src/Oblivion/AI/PlayerCharacter.cpp:10543-10546, 10564-10574 (UpdateMouseSpring)
    TESObjectCELL* pCell = pPlayer->GetParentCell();
    bhkWorld* pWorld = pCell->GetInterior() ? (bhkWorld*)pCell->ExtraData.GetBHKWorld() : (bhkWorld*)TESObjectCELL::spExteriorWorld;
    if (pWorld->PickObject(pd))
    ...
    if (this->eGrabType == PlayerCharacter::GRAB_TELEKINESIS)
    {
        ...
        TESObjectREFR* ppickedRef = (TESObjectREFR*)this->pGrabbedObject;
        NiPoint3 boundCenter = ppickedRef->Get3D()->GetWorldBound().m_kCenter;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- Does `InterfaceManager::Idle` clear `spGrabSpring` when opening PauseMenu? Checked `InterfaceManager.cpp:3010-3015`: `DestroyMouseSpring()` is ONLY called when `InventoryMenu::bDragging` is true, NOT for Telekinesis or normal grab.
- Does `ActiveEffect::RevertActiveEffectList` (`ActiveEffect.cpp:1156-1170`) destroy `spGrabSpring` before `Revert:1848`? Checked: `ActiveEffect::Revert` is an empty no-op, and even if `TelekinesisEffect` called `DestroyMouseSpring()` there, `pPlayer->GetParentCell()` is ALREADY `nullptr` from `Main.cpp:5277`!
- `FP-011`: `bhkWorld::MarkForWrite()` is NOT null-`this`-safe (it dereferences `this->phkObject` / Havok critical section), and `TESObjectREFR::IsActor()` is a virtual call on `apObject == nullptr` (immediate vptr dereference at `0x0`).
- None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-mod repro #1 (`DestroyMouseSpring:7155`):** Launch `Oblivion64.exe`, load any save, cast Telekinesis on a nearby clutter item (so `spGrabSpring != nullptr`), open Pause Menu (`Esc`) -> Quit to Main Menu (or console `player.kill` while Telekinesis is active -> select Main Menu on `DeathMenu`).
- **Oracle #1:** Immediate `0xC0000005` null dereference in `PlayerCharacter::DestroyMouseSpring` (`PlayerCharacter.cpp:7155`, `pw->MarkForWrite()`).
- **Zero-mod repro #2 (`UpdateMouseSpring:10571`):** Cast Telekinesis on a clutter item, open console (`~`), click the held item and run `disable`, close console -> `0xC0000005` null dereference on `ppickedRef->Get3D()->GetWorldBound()`.

---

## EVIDENCE_PACKET: PKT-w71c3b-05

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-05`
- **Source Leads:** `L-w7-1c3b-10`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:10636-10717` (`PlayerCharacter::PositionPlayer`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`.

### (2) Defect Claim & Violated Invariant
- `PlayerCharacter::PositionPlayer(NiPoint3 aPos, NiPoint3 aAngle, TESObjectCELL* apCell, bool abResetWeather)` has two unchecked null-pointer dereferences on `apCell` / `ptargetworld`:
  1. **Unchecked `apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly)` (`10703`) -> `apCell->AddReference(this)` (`10716`):** In the exterior branch (`10666-10705`), `PositionPlayer` saves the input cell's `(iparamcellx, iparamcelly)`, calls `tes->ClearAllCells(false, true)` when changing worldspaces (`10680`), and calls `tes->LeaveInterior(&aPos)` (`10701`) which loads the `uGridsToLoad` grid centered around **`aPos`** — NOT around `(iparamcellx, iparamcelly)`. Line `10703` then unconditionally overwrites `apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly)` (without checking `ptargetworld != nullptr` OR checking whether `GetCellFromCellCoord` returned `nullptr`) and line `10716` dereferences `apCell->AddReference(this)`. Whenever an exterior `PositionCell` (or mismatched door/script teleport) specifies coordinates outside the `uGridsToLoad` radius of `apCell`'s `(DataX, DataY)` (or `apCell` was unloaded by `ClearAllCells`), `GetCellFromCellCoord` returns `nullptr` (`TESWorldSpace.cpp:1759`) and line `10716` crashes deterministically with `0xC0000005`.
  2. **Unchecked `apCell->GetWorldSpace()` (`10639`) before 5 `if (apCell)` guards (`10652,10670,10678,10683,10761`):** Callers such as `Main.cpp:2989` (`GetCellFromWorldCoord(...)` unchecked during cell tests) and `PlayerCharacter.cpp:8225` (`GoToJail` passing `ptel->GetTeleportCell()` unchecked) can pass `apCell == nullptr`, faulting immediately at `10639`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:10636-10718 (PlayerCharacter::PositionPlayer)
void PlayerCharacter::PositionPlayer(NiPoint3 aPos, NiPoint3 aAngle, TESObjectCELL* apCell, bool abResetWeather)
{
    TESWorldSpace* pcurrworld = GetWorldSpace();
    TESWorldSpace* ptargetworld = apCell->GetWorldSpace(); // unchecked despite if (apCell) below
    ...
    if (apCell && apCell->GetInterior())
    {
        ...
    }
    else
    {
        SInt32 iparamcellx = 0x7FFFFFFF;
        SInt32 iparamcelly = 0x7FFFFFFF;
        if (apCell)
        {
            iparamcellx = apCell->GetDataX();
            iparamcelly = apCell->GetDataY();
        }
        if (pcurrworld && pcurrworld != ptargetworld && !pSaveLoadGame->GetLoading())
        {
            if (apCell)
                tes->RemoveCellFromExteriorBuffer(apCell, false);
            tes->ClearAllCells(false, true);
            tes->CleanUpUnusedTextures(false);
        }
        if (apCell)
        {
            ...
            tes->SetWorldSpace(ptargetworld);
        }
        tes->LeaveInterior(&aPos);
        apCell = ptargetworld->GetCellFromCellCoord(iparamcellx, iparamcelly); // nullable!
    }
    ...
    TESObjectREFR::SetParentCell(0);
    apCell->AddReference(this); // CRASH if GetCellFromCellCoord returned nullptr!

// src/TESShared/TESWorldSpace.cpp:1749-1762 (TESWorldSpace::GetCellFromCellCoord)
TESObjectCELL* TESWorldSpace::GetCellFromCellCoord(SInt32 aiX, SInt32 aiY)
{
    if (aiX > 0x7FFF || aiY > 0x7FFF || aiX < -0x8000 || aiY < -0x8000)
    {
        Warning("Trying to get exterior cell for invalid cell coordinate. Values must be between %i and %i.", -0x8000, 0x7FFF);
        return 0;
    }
    TESObjectCELL* pCell = 0;
#ifdef VIBLIVION
    ScopedCellMapLock kCellMapLock;
#endif
    if (pCellMap->GetAt(GetKeyForCellCoord(aiX, aiY), pCell))
        return pCell;
    return 0;
}

// src/TESShared/TESScriptFunctions.cpp:7476-7480 (Script::PositionCellFunction)
    if (apRefObject == pPlayer)
    {
        if (pCell)
            pPlayer->PositionPlayer(position, rotation, pCell, 1);
    }

// src/Oblivion/Misc/Main.cpp:2989 (unchecked GetCellFromWorldCoord caller)
            pPlayer->PositionPlayer(*pPos, *pRot, tes->GetWorldSpace()->GetCellFromWorldCoord(pPlayer->GetLocationOnReference()), 0);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Dropped sub-claim (`paudio` at `10807-10812, 10818`):** Verified `Main::Main` (`Main.cpp:7014`) unconditionally allocates `pAudioManager = new AudioManager(hWnd);` at startup and only deletes it in `Main::~Main` (`Main.cpp:475`) at process exit; even without an audio device, `appMain->GetAudioManager()` is non-null (`FP-004`, dropped).
- **Primary claim verified:** `Script::PositionCellFunction` (`TESScriptFunctions.cpp:7456-7480`) accepts any named `TESObjectCELL*` (including exterior cells) and arbitrary `(fX, fY, fZ)` without checking that `(fX >> 12, fY >> 12)` matches `(pCell->GetDataX(), pCell->GetDataY())`. When changing worldspaces (`ClearAllCells` at `10680`) or moving from interior (`LeaveInterior(&aPos)` at `10701`), `pCell`'s coordinates are absent from `ptargetworld->pCellMap`, so `GetCellFromCellCoord` returns `nullptr` and `apCell->AddReference(this)` at `10716` faults deterministically. None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- Launch `Oblivion64.exe`, load any save (e.g., inside `TestingHall` or `Tamriel` exterior).
- Open console (`~`) and run `PositionCell` targeting a named exterior cell in another worldspace (or far from `(200000, 200000)`), e.g.:
  `player.PositionCell 200000 200000 0 0 AnvilWorld` (or any exterior cell EditorID such as `ICMarketDistrict` / `BravilWorld` whose `(DataX, DataY)` lies outside the grid around `(48, 48)`).
- **Oracle:** Immediate `0xC0000005` null dereference at `PlayerCharacter::PositionPlayer` (`PlayerCharacter.cpp:10716`, `apCell->AddReference(this)`).

---

## EVIDENCE_PACKET: PKT-w71c3b-06

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-06`
- **Source Leads:** `L-w7-1c3b-12`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:10883,10886` (`PlayerCharacter::UpdateCamera`), `:8808-8809` (`PlayerCharacter::UpdateChaseCamera`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | **`HIGH`**
- **PR Relation:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` (PR #115 / fork#16 modifies both `UpdateChaseCamera` and `UpdateCamera` without adding null guards on `p1stPersonCamera` or `pCameraCaster`)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*` (and distinct from `AU-1C-3a:L-w7-1c3a-14` which covers `Load3D:2234`).

### (2) Defect Claim & Violated Invariant
- Two dereference-before-null-check / inconsistent-null-guard defects in player camera updates:
  1. **`UpdateCamera:10883,10886` (`p1stPersonCamera->GetRotate()` before `if (p1stPersonCamera)` at `10889`):** In 1st person outside dialogue (`!b3rdPerson && !bVanityMode && !binDialogue`), lines `10883` and `10886` unconditionally dereference `p1stPersonCamera->GetRotate()` immediately before the explicit `if (p1stPersonCamera)` check at line `10889` (and line `10891-10893` also leaves `pBiped`, `p3rdPersonCamera`, and `Character::Get3D()` unchecked). `p1stPersonCamera` is legitimately `nullptr` both (a) at Main Menu / after Exit-to-Main-Menu (`Main.cpp:5286` -> `PlayerCharacter::Set3D(0)` at `1037`, reachable via console `save` -> `TakeSaveGameScreenShot` -> `Main.cpp:4005` `pPlayer->UpdateCamera(0)`), and (b) after OBSE `SetPlayerSkeletonPath` (`OBSE/Commands_Player.cpp:170`) assigns `p1stPersonCamera = (NiNode*)firstPerson->GetObjectByName("Camera01")` on a custom skeleton missing `Camera01`.
  2. **`UpdateChaseCamera:8808-8809` (`this->pCameraCaster->KeepOutOfCharacter(...)` without `if (pCameraCaster)`):** `PlayerCharacter::PlayerCharacter():4465` and `PlayerCharacter::Resurrect():1595` explicitly assign `this->pCameraCaster = 0;` when `GetCharController() == nullptr`. `Setup3rdPersonCameraCaster:6103`, `UpdateChaseCamera:8762`, and `UpdateCamera:10903` all guard `if (pCameraCaster)`, yet lines `8808-8809` unconditionally dereference `this->pCameraCaster->KeepOutOfCharacter(...)`. Moreover, `CameraCaster::KeepOutOfCharacter` (`CameraCaster.cpp:568-571`) itself unconditionally dereferences `(apController && apController->phkObject ? ...->getShapePhantom() : 0)->getCollidable()` when `pcharController` or `phorse->GetCharController()` is null!

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:10877-10895 (PlayerCharacter::UpdateCamera)
    if (!b3rdPerson && !bVanityMode)
    {
        cameraRot.MakeZRotation(g_fCameraHeading);
        rotMod.MakeXRotation(fLooking);
        cameraRot = cameraRot * rotMod;
        bool binDialogue = IsInDialoguewithPlayer();
        float fLook = binDialogue ? 0.0f : p1stPersonCamera->GetRotate().GetEntry(1, 0);
        rotMod.MakeZRotation(-fLook * 3.1415927410125732 * 0.5);
        cameraRot = cameraRot * rotMod;
        fLook = binDialogue ? 0.0f : p1stPersonCamera->GetRotate().GetEntry(1, 1);
        rotMod.MakeXRotation(fLook * 3.1415927410125732 * 0.5);
        cameraRot = cameraRot * rotMod;
        if (p1stPersonCamera)
            currentPos = p1stPersonCamera->GetWorldTranslate();
        float fblendValue = ((MiddleHighProcess*)pCurrentProcess)->GetAnimation()->GetSmallestHavokBlendValue(pBiped->GetParentBone(BIPED_BONE_HEAD));
        if (fblendValue < 1.0f)
        {
            NiPoint3 posDelta = p3rdPersonCamera->GetWorldTranslate() - currentPos;

// src/Oblivion/AI/PlayerCharacter.cpp:1022-1041 (Set3D(0) sets p1stPersonCamera = 0)
    if (!apObject)
    {
        ...
        p1stPersonCamera = 0;
        p3rdPersonCamera = 0;
        p1stPersonBip = 0;

// src/Oblivion/Misc/Main.cpp:4005 (TakeSaveGameScreenShot calls UpdateCamera(0))
    pPlayer->UpdateCamera(0);

// src/OBSE/Commands_Player.cpp:169-170 (Cmd_SetPlayerSkeletonPath_Execute)
    p3rdPersonCamera = newNode->GetObjectByName("Camera01");
    if (NiAVObject* firstPerson = pc->Get3D(true))
        p1stPersonCamera = (NiNode*)firstPerson->GetObjectByName("Camera01");

// src/Oblivion/AI/PlayerCharacter.cpp:8762, 8794-8814 (UpdateChaseCamera)
    if (pCameraCaster)
    { ... }
    ...
    if (!Tile::GetMenuByClass(Interface::eRaceSexMenu))
    {
        bhkCharacterController* pcharController = GetCharController();
        ...
        if (this->pCameraCaster->KeepOutOfCharacter(pcharController, toPos, fCameraCasterSize.uValue.f, fDrop)
            || (phorse && this->pCameraCaster->KeepOutOfCharacter(phorse->GetCharController(), toPos, 3.0f, 0.0f)))
        {
            if (!bTemp3rdPerson)
                bFadeOut = true;
        }
    }

// src/Oblivion/AI/PlayerCharacter.cpp:1588-1595 (Resurrect can null pCameraCaster)
    bhkCharacterController* pcon = GetCharController();
    if (pcon)
    { ... pCameraCaster = new CameraCaster(8.0f, kFilter.GetGroup()); }
    else
        this->pCameraCaster = 0;

// src/TESShared/Havok/CameraCaster.cpp:568-571 (callee null deref on null apController)
    const hkCdBody* pBodyB = (const hkCdBody*)(apController && apController->phkObject
        ? static_cast<hkCharacterProxy*>(apController->GethkObject())->getShapePhantom() : 0)->getCollidable();
    hkWorld* pWorld = (apController && apController->phkObject
        ? static_cast<hkCharacterProxy*>(apController->GethkObject())->getShapePhantom() : 0)->getWorld();
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- `VideoMenu.cpp:1439-1440` DOES guard MainMenu (`if (InterfaceManager::Instance(false, false)->GetEnterStack(0) != 0x414) pPlayer->UpdateCamera(1);`), so `VideoMenu` at Main Menu does not trigger it.
- However, `Main.cpp:4005` (`TakeSaveGameScreenShot` via console `save` at Main Menu / post-`bResetGame`), `OBSE/Commands_Player.cpp:170` (custom 1st-person skeleton without `Camera01`), and `PlayerCharacter::Resurrect:1595` (`pCameraCaster = 0`) remain genuinely reachable paths, and `UpdateCamera:10889` / `UpdateChaseCamera:8762` explicitly acknowledge nullability of these exact pointers in the same functions. None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-mod repro #1 (`UpdateCamera:10883`):** Launch `Oblivion64.exe` to the Main Menu (or exit to Main Menu so `Set3D(0)` nulls `p1stPersonCamera`), open console (`~`), and run `save mainmenu_test` (triggers `TakeSaveGameScreenShot` -> `Main.cpp:4005` -> `pPlayer->UpdateCamera(0)` with `p1stPersonCamera == nullptr`).
- **OBSE repro #2 (`UpdateCamera:10883`):** In 3rd person, call OBSE `SetPlayerSkeletonPath` with a valid `.nif` lacking a `Camera01` node, then toggle to 1st person.
- **Oracle:** Immediate `0xC0000005` null dereference at `PlayerCharacter::UpdateCamera` (`PlayerCharacter.cpp:10883`, `p1stPersonCamera->GetRotate()`).

---

## EVIDENCE_PACKET: PKT-w71c3b-07

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-07`
- **Source Leads:** `L-w7-1c3b-15` (`AdvanceSkill:8314`, `RecloneInventory3D:7011`), `L-w7-1c3b-06` (`CloneInventory3D:9070,9145` uninitialized `pInventoryAnimation` / unchecked `spInventoryPC`)
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:8306-8315,8354` (`PlayerCharacter::AdvanceSkill`), `:9069-9070,9138-9146` (`PlayerCharacter::CloneInventory3D`), `:7002-7012` (`PlayerCharacter::RecloneInventory3D`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`.

### (2) Defect Claim & Violated Invariant
- Two distinct, deterministically reachable null-pointer dereferences in UI/inventory-3D transitions:
  1. **`AdvanceSkill:8314` (`phudMainMenu->IsLevelUpIconVisible()` when `HUDMainMenu` does not exist):** `AdvanceSkill` initializes `HUDMainMenu* phudMainMenu = 0;`, conditionally populates it only `if (phudMainTile)`, and then unconditionally calls `phudMainMenu->IsLevelUpIconVisible()` (`8314`) whenever a major skill reaches `iSkillAdvanceCount >= iLevelUpSkillCount` (`HUDMainMenu::IsLevelUpIconVisible` at `HUDMainMenu.cpp:493` reads `this->pLevelupIcon`, NOT null-`this`-safe). During a New Game, `PositionPlayer:10804` opens `RaceSexMenu` (`cMenuMode > 1`) **before** `InterfaceManager::Idle:3021-3024` has ever seen `cMenuMode == 1` to call `HUDMainMenu::Create()`, so `Tile::GetMenuByClass(Interface::eHUDMainMenu)` is `nullptr` throughout initial character creation (and at Main Menu, where `p1stPersonAnimation` at `8354` is also `nullptr`). Any major skill advance reaching 10 (via book, script, or `CalculateSkillAdvancementUses` — and exact horizontal sibling `Script::AdvancePCSkill` at `TESScriptFunctions.cpp:9474`) immediately crashes with `0xC0000005`.
  2. **`CloneInventory3D:9070,9145` -> `RecloneInventory3D:7011` (`pSequence->GetOffset()`):**
     - Line `9069-9070`: `spInventoryPC = pobj ? pobj->IsNode() : 0; spInventoryPC->RemoveAllControllers();` dereferences `spInventoryPC` immediately after a null-anticipating ternary.
     - Line `9138-9146`: Allocates `pInventoryAnimation = new Animation;`, then if `TESModel::GetModel(pBase)` has no backslash (`if (!pslash) return 0;`), returns early leaving `spInventoryPC != nullptr`, `g_bForceNonProjectiveShadows == true` leaked permanently, and `pInventoryAnimation` **uninitialized** (`pCurrentSequence[AGS_LOWER_BODY] == nullptr`).
     - In `RecloneInventory3D:7009-7011` (invoked on inventory equip/3D update from `HighProcess.cpp:1884` and `PlayerCharacter.cpp:6957`), `pSequence = pInventoryAnimation->GetCurrentSequence(AGS_LOWER_BODY)` returns `nullptr` (both after `CloneInventory3D:9145` early return AND whenever `Idle.KF` fails to load or no lower-body sequence is active yet), causing `pSequence->GetOffset()` (`7011`) to immediately crash with `0xC0000005`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:8306-8316, 8351-8356 (AdvanceSkill)
        HUDMainMenu* phudMainMenu = 0;
        Tile* phudMainTile = (Tile*)Tile::GetMenuByClass(Interface::eHUDMainMenu);
        if (phudMainTile)
            phudMainMenu = dynamic_cast<HUDMainMenu*>(phudMainTile->GetMenu());
        char pstring[500];
        bool bShowIncreased = false;
        if (bMajor && iSkillAdvanceCount >= iLevelUpSkillCount.uValue.i)
        {
            if (phudMainMenu->IsLevelUpIconVisible()) // CRASH when phudMainMenu == nullptr!
        ...
            Animation* pFirstPerson = p1stPersonAnimation;
            pFirstPerson->FreePowerAttacks(); // unchecked if p1stPersonAnimation == nullptr
            pFirstPerson->LoadPowerAttacks(this, 0);

// src/Oblivion/Interface/Menus/HUDMainMenu.cpp:493-498 (IsLevelUpIconVisible — dereferences this)
bool HUDMainMenu::IsLevelUpIconVisible()
{
    if (pLevelupIcon && pLevelupIcon->GetFloat(Tile::eVisible) == 2.0f)
        return true;
    return false;
}

// src/Oblivion/Interface/InterfaceManager.cpp:3021-3025 (HUDMainMenu only created on cMenuMode == 1)
    if (cMenuMode == 1)
    {
        if (!Tile::GetMenuByClass(Interface::eHUDMainMenu))
            HUDMainMenu::Create();

// src/Oblivion/AI/PlayerCharacter.cpp:9069-9070, 9138-9146 (CloneInventory3D)
            spInventoryPC = pobj ? pobj->IsNode() : 0;
            spInventoryPC->RemoveAllControllers();
            ...
            pInventoryAnimation = new Animation;
            TESForm* pBase = GetObjectReference();
            char defaultAnim[0x104];
            sprintf(defaultAnim, "%s", TESModel::GetModel(pBase));
            char* pslash = strrchr(defaultAnim, '\\');
            if (!pslash)
                return 0; // leaves spInventoryPC != 0, pInventoryAnimation uninit, g_bForceNonProjectiveShadows == true!

// src/Oblivion/AI/PlayerCharacter.cpp:7002-7012 (RecloneInventory3D)
void PlayerCharacter::RecloneInventory3D()
{
    InterfaceManager* pim = InterfaceManager::Instance(false, true);
    if (!spInventoryPC || !pCurrentProcess || !pim || !pim->GetPlayer3D() || pim->GetPlayer3D()->GetAppCulled())
        return;
    UInt16 sanimGroup = pInventoryAnimation->GetGroup(AGS_LOWER_BODY);
    UInt32 eaction = pInventoryAnimation->GetGroupAction(AGS_LOWER_BODY);
    NiControllerSequence* pSequence = (NiControllerSequence*)pInventoryAnimation->GetCurrentSequence(AGS_LOWER_BODY);
    float ftime = pInventoryAnimation->GetTime();
    ftime += pSequence->GetOffset(); // CRASH if pSequence == nullptr!
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Explicitly REFUTED sub-claim from `L-w7-1c3b-15` (`DisplayDebugText:10474` `pAdvance->ItemsInList()`):** Checked `src/BSShared/NiTSimpleList.inl:74-83`:
  ```cpp
  template <class T> inline UInt32 NiTSimpleList<T>::ItemsInList() const
  {
      UInt32 uiCount = 0;
      for (const NiTSimpleList<T>* pNode = this; pNode; pNode = pNode->m_pkNext)
      { if (pNode->m_item) uiCount++; }
      return uiCount;
  }
  ```
  Like `FP-011`, MSVC x64 retains `pNode != nullptr` for `this == nullptr`, returning `0` cleanly without dereferencing `this` (and `PlayerCharacter::PlayerCharacter():4490` calls `ResetAttributeSkillCount()`, which always keeps `pAttributeSkillCounts` non-null in normal play). Excluded from this packet.
- **Surviving claims (`AdvanceSkill:8314` & `CloneInventory3D:9145`/`RecloneInventory3D:7011`):** Both dereference `nullptr` unconditionally via non-null-safe member reads (`this->pLevelupIcon`, `pSequence->GetOffset()`). `HUDMainMenu` is proven absent during New Game `RaceSexMenu` (before `InterfaceManager::Idle` sees `cMenuMode == 1`). None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-mod repro (`AdvanceSkill:8314` / sibling `TESScriptFunctions.cpp:9474`):** Launch `Oblivion64.exe`, click **New Game** so initial `RaceSexMenu` opens (before `HUDMainMenu` is ever created). Open console (`~`) and advance a major skill of the default chargen class (`Acrobat` / `CharacterGen` class) by 10 (e.g., `advskill blade 10` for sibling `TESScriptFunctions.cpp:9474`, or `player.additem <SkillBookID> 1` / read 10 major skill books / `player.useSkill` loop triggering `PlayerCharacter::AdvanceSkill`).
- **Oracle:** Immediate `0xC0000005` null dereference in `HUDMainMenu::IsLevelUpIconVisible()` called with `this == nullptr` from `PlayerCharacter::AdvanceSkill` (`PlayerCharacter.cpp:8314`).

---

## EVIDENCE_PACKET: PKT-w71c3b-08

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-08`
- **Source Leads:** `L-w7-1c3b-14`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:6412-6423` (`PlayerCharacter::LevelUp`), `src/Oblivion/AI/PlayerCharacter.h:1533-1536` (`char iSpecializationCount[3]`)
- **Rule / Invariant Axes / Severity:** `PB-006` | `BUFFER_ARITHMETIC` | **`MEDIUM`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`.

### (2) Defect Claim & Violated Invariant
- `PlayerCharacter::iSpecializationCount` has **3** elements (`char iSpecializationCount[3];` at `PlayerCharacter.h:1533`, indices `0..2`: Combat, Magic, Stealth; validated as `iSpecialization >= 0 && iSpecialization < 3` in `AdvanceSkill:8295`, zeroed as 3 bytes in `CalculateSkillAdvancementUses:6828`, serialized as 3 bytes in `SaveGame:2573` / `LoadGame:3249`, and displayed as `[0..2]` in `DisplayDebugText:10491-10497`).
- In `PlayerCharacter::LevelUp` (`PlayerCharacter.cpp:6412-6423`), the decrement loop wraps with **`if (aiSpecial > 3) aiSpecial = 0;`** (off-by-one — should be `>= 3` or `> 2`):
  - On **every single level-up** (`iLevelUpSkillCount` defaults to `10`), `aiSpecial` visits `0, 1, 2, 3, 0, 1, 2, 3, 0, 1`.
  - On iterations `icount = 3` and `icount = 7`, `iSpecializationCount[3]` performs an **out-of-bounds array read** (strict C++ UB) of uninitialized padding byte `pad5BB` (`PlayerCharacter.h:1535`), and an **out-of-bounds write (`--`)** whenever `(SInt8)pad5BB > 0`.
  - **Observable gameplay skew:** 2 of the 10 decrement iterations per level-up are wasted on OOB slot `[3]`, so `[0..2]` only receive `3, 3, 2` decrements instead of `4, 3, 3` (leaving specialization counts inflated and permanently biased toward Stealth in `sdt 10` and `.ess` saves).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.h:1533-1537
    char iSpecializationCount[3];          // 5B8. Name src: OR PDB
public:
    UInt8 pad5BB;                   // 5BB. Name src: inferred
protected:
    SInt32 iNumberTraining;                  // 5BC. Name src: OR PDB

// src/Oblivion/AI/PlayerCharacter.cpp:6412-6423 (PlayerCharacter::LevelUp)
    SInt32 aiSpecial = 0;
    SInt32 icount = 0;
    while (icount < iLevelUpSkillCount.Int())
    {
        if ((SInt8)iSpecializationCount[aiSpecial] > 0)
            iSpecializationCount[aiSpecial]--;
        ++icount;
        ++aiSpecial;
        if (aiSpecial > 3)
            aiSpecial = 0;
    }

// src/Oblivion/AI/PlayerCharacter.cpp:8294-8296 (AdvanceSkill bounds check proves valid range is 0..2)
    SInt32 iSpecialization = apSkill->GetSpecialization();
    if (iSpecialization >= 0 && iSpecialization < 3)
        iSpecializationCount[iSpecialization]++;

// src/Oblivion/AI/PlayerCharacter.cpp:3249 & 10491-10497 (LoadGame & DisplayDebugText confirm 3 elements)
    LoadGameData(iSpecializationCount, 3);
    ...
    sprintf(acLine, "Combat: %d", pPlayer->iSpecializationCount[0]);
    sprintf(acLine, "Magic: %d", pPlayer->iSpecializationCount[1]);
    sprintf(acLine, "Stealth: %d", pPlayer->iSpecializationCount[2]);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Honest blast-radius assessment:** On MSVC x64, `PlayerCharacter.h:1535` places 1 byte of explicit struct padding (`UInt8 pad5BB`) between `char iSpecializationCount[3]` and `SInt32 iNumberTraining` (aligned to 4 bytes), so `iSpecializationCount[3]` hits uninitialized `pad5BB` rather than corrupting `iNumberTraining` or faulting under `--guard-heap 1`.
- However, it is a 100% deterministic out-of-bounds array read/write on every level-up (caught by ASan/UBSan and standard C++ UB) AND causes a concrete, directly observable gameplay state bug (wasting 2/10 decrements per level-up, skewing `iSpecializationCount[0..2]` displayed in `sdt 10` and serialized to `.ess`). None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- Launch `Oblivion64.exe`, load any save, open console (`~`), run `sdt 10` and `tdt` to display `Specialization Counts` (`Combat`, `Magic`, `Stealth`).
- Advance Stealth major skills 10 times (e.g., `advskill sneak 10` -> `Stealth: 10`), then sleep to trigger `LevelUp`.
- **Oracle:** `Stealth` drops from `10` to `8` (only 2 decrements instead of 3, and total decrements across all 3 specs sum to at most 8 instead of 10 because `aiSpecial == 3` wasted 2 iterations on OOB `pad5BB`). Under ASan/UBSan builds, flags immediate out-of-bounds access on `iSpecializationCount[3]`.
