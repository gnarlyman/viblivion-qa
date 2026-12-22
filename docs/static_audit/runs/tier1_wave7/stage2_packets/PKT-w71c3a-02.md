## EVIDENCE_PACKET: PKT-w71c3a-02

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-02`
- **Source Lead(s):** `L-w7-1c3a-02`
- **Rule / Axes / Severity:** `PB-001` | `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:**
  - Global `Actor* pHorseAlpha` (`PlayerCharacter.h:1949`; `PlayerCharacter.cpp:2164, 8830, 8848, 8853-8864, 10908`; `Actor.cpp:13219`)
  - `PlayerCharacter::pLastRiddenHorse` (`PlayerCharacter.h:1489`; `PlayerCharacter.cpp:1070, 2432-2433, 7907, 7922`; `Actor.cpp:14311, 15543, 15601`; `TESObjectREFR.cpp:6067`; `OBSE/Commands_Player.cpp:332-333`)
  - `PlayerCharacter::pLastDoorActivated` (`PlayerCharacter.h:1509`; `TESObjectDOOR.cpp:918`; `PlayerCharacter.cpp:2475-2476`; `Actor.cpp:4629, 4758, 6332`; `OBSE/Commands_Player.cpp:372-373`)
  - `PlayerCharacter::pForceActivateRef` (`PlayerCharacter.h:1553`; `TESObjectDOOR.cpp:281, 1522`; `PlayerCharacter.cpp:4933-4936`)
- **Open PR / Dedup Status:** `OVERLAPS_OPEN_PR(#115, fork#16)_STILL_PRESENT` (PR `#115` and `fork#16` edit lines `8856-8859` inside `if (!phorse && pHorseAlpha)` in `UpdateChaseCamera` without adding any teardown/revert scrub for `pHorseAlpha`).

### (2) Defect Claim & Violated Invariant
Four live raw actor/reference pointers on `PlayerCharacter` / global state lack destructor and `Revert()` scrubs and survive pointee destruction (`~Actor` / `~TESObjectREFR` / `pcb` cell eviction / world reset):
1. **Global `Actor* pHorseAlpha`:** Written in `UpdateChaseCamera` (`:8830, 8848`) whenever the player rides a horse in 3rd person and camera proximity lowers `fPlayerCameraAlpha < 1.0f`. Never cleared in `~Actor`, `~TESObjectREFR`, `Disable`, `Kill`, `ReferDestructorNullOut`, or `PlayerCharacter::Revert`. If the horse is deleted (`DeleteReference` / `pcb` on a `0xFF` horse) or the game reverts/loads a save while `fHorseAlpha < 1.0f`, the next frame's `UpdateChaseCamera` (`:8853-8862`) calls virtual `pHorseAlpha->UpdateAlpha()` on freed memory (`0xC0000005` UAF).
2. **`Creature* pLastRiddenHorse`:** Cleared only in `Actor::Kill` (`Actor.cpp:14311-14312`) and `TESObjectREFR::Disable` (`TESObjectREFR.cpp:6067-6068`), **never** in `Actor::~Actor`, `TESObjectREFR::~TESObjectREFR`, `ProcessLists::ReferDestructorNullOut`, or `PlayerCharacter::Revert`. Mounting and dismounting a dynamic `0xFFxxxxxx` horse (`PlaceAtMe` / summoned horse), moving away, and running `pcb` (`TESObjectCELL::UnLoadAllTempData` destroys the `0xFF` horse without calling `Kill()` or `Disable()`) leaves `pLastRiddenHorse` dangling; next `SaveGame` (`:2433`), fast-travel (`:7907`), door teleport (`Actor.cpp:15543`), or OBSE `GetLastRiddenHorse` (`Commands_Player.cpp:333`) triggers immediate UAF.
3. **`TESObjectREFR* pLastDoorActivated` & `TESObjectREFR* pForceActivateRef`:** Neither is scrubbed in `~TESObjectREFR`, `Disable`, `ReferDestructorNullOut`, or `Revert()`. Activating a dynamic `0xFF` teleport door followed by deletion/`pcb` leaves `pLastDoorActivated` dangling for `SaveGame:2476`, `Actor.cpp:4629/4758/6332`, and OBSE `GetLastDoorActivated`; a destroyed/reverted door pending in `pForceActivateRef` (`TESObjectDOOR::AutoDoorCallback:281`) triggers virtual `pForceActivateRef->Activate(...)` on freed memory at `PlayerCharacter::Update:4935`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2164 & 8827-8865 (UpdateChaseCamera)
Actor* pHorseAlpha;
...
            if (phorse)
            {
                fHorseAlpha = fPlayerCameraAlpha;
                pHorseAlpha = phorse;
                phorse->UpdateAlpha();
            }
...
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

// src/Oblivion/AI/PlayerCharacter.cpp:1794-1858 (PlayerCharacter::Revert — omits pHorseAlpha, pLastRiddenHorse, pLastDoorActivated, pForceActivateRef)
void PlayerCharacter::Revert(UInt32 aiFlags)
{
    Character::Revert(aiFlags);
    if (!pSaveLoadGame->GetRevertBefore())
        return;
    m_Extra.RemoveCrimeGoldExtra();
    fautoVanityDelay = 0.0f;
    PlayerCharacter::pPrisonContainer = 0;
    fCrimeGoldSE = 0.0f;
    float* data = pchargenskilluses;
    pPrisonMarker = 0;
    iNumberActorsInCombat = -1;
    bAutoVanityMode = 0;
    bVanityMode = 0;
    bInSEWorld = false;
    ...
    DestroyMouseSpring();
    ... // pHorseAlpha, pLastRiddenHorse, pLastDoorActivated, pForceActivateRef never cleared
}

// src/Oblivion/AI/Actor.cpp:11041-11072 (Actor::~Actor — omits pHorseAlpha, pLastRiddenHorse)
Actor::~Actor()
{
    if (!GetTemporary())
    {
        pPlayer->RemoveActorFromPlayercombatList(this);
        ...
        if (!unloading)
        {
            ...
            g_processManager.ReferDestructorNullOut(this);
            ... // neither ~Actor nor ReferDestructorNullOut clears pHorseAlpha or pLastRiddenHorse
        }
    }
}

// src/Oblivion/AI/PlayerCharacter.cpp:2431-2434, 2473-2477, 4933-4937
        UInt32 ilastRiddenHorseID = 0;
        if (pLastRiddenHorse)
            ilastRiddenHorseID = this->pLastRiddenHorse->GetFormID();
        SaveNumericID(&ilastRiddenHorseID, 4);
...
        if (pSaveLoadGame->GetCurrentVersion() >= 0x57)
        {
            UInt32 ilastDoorActivated = 0;
            if (pLastDoorActivated)
                ilastDoorActivated = pLastDoorActivated->GetFormID();
            SaveNumericID(&ilastDoorActivated, 4);
        }
...
    if (pForceActivateRef)
    {
        pForceActivateRef->Activate(this, 0, 0, 1);
        pForceActivateRef = 0;
        return;
    }

// src/TESShared/TESObjectDOOR.cpp:274-283 & 916-921
void TESObjectDOOR::AutoDoorCallback(NiAVObject* apDoor3D)
{
    TESObjectREFR* pdoorref = TESObjectREFR::FindReferenceFor3D(apDoor3D);
    if (pdoorref && pdoorref->GetObjectReference()->GetFormType() == DOOR_ID && !pdoorref->GetDestroyed())
    {
        HighProcess* pprocess = dynamic_cast<HighProcess*>(pPlayer->GetCurrentAIProcess());
        if (pprocess && pprocess->GetFadeState() != BaseProcess::FADE_TELEPORT_OUT)
            pPlayer->SetForceActivateRef(pdoorref);
    }
}
...
        if (pActionActor == pPlayer)
        {
            pPlayer->pLastDoorActivated = apItemActivated;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Fields from Stage-1 `L-w7-1c3a-02` verified SAFE / excluded from claim:**
  - `pGrabbedObject`: cleared in `Revert` via `DestroyMouseSpring()` (`:1848`); deletion UAF tracked in `PKT-w71c3a-01`.
  - `pClosesConversation`: scrubbed in `DialoguePackage::~DialoguePackage` (`DialoguePackage.cpp:101-102`).
  - `pPlayerCombatList`: scrubbed in `Actor::~Actor` (`Actor.cpp:11045`) and `PlayerCharacter::Revert` (`:1831-1835`).
  - `PlayerCharacter::pBarterContainer` (`PlayerCharacter.h:1481`): dead member initialized to `0` at `:4419` and never referenced again (`TESDataHandler::pBarterContainer` is already tracked by `S-90`).
  - `static pContainerOwner` (`:1943`): overwritten at `:1977` immediately before its sole read at `:1980-1981`.
  - `pPrisonMarker` / `pPrisonContainer`: cleared in `Revert` (`:1804, 1809`), `SetEscaped(false)` (`:3458-3459`), `LeaveJail` (`:7834-7835`), and hold persistent ESM jail refs.
- **`FP-010`:** `Actor::~Actor` `if (!GetTemporary())` guards only `FORM_Temporary` (`0x4000`), not `0xFFxxxxxx` `PlaceAtMe` horses purged by `pcb`; regardless, `~Actor` never clears `pHorseAlpha` or `pLastRiddenHorse`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with `--guard-heap 1` from any exterior save.
2. **Repro A (`pLastRiddenHorse` `pcb` UAF):** Run `player.placeatme 00032BF5 1` (Paint Horse), mount it, immediately dismount, run `coc TestingHall`, then `pcb`, then `save test_horse_uaf`. Expect immediate `0xC0000005` UAF in `PlayerCharacter::SaveGame` (`:2433` `pLastRiddenHorse->GetFormID()`).
3. **Repro B (`pHorseAlpha` UAF):** Mount the `0xFF` horse in 3rd person, back camera against a wall so horse fades (`fHorseAlpha < 1.0f`), dismount, and in the same pause/console tick load another save (`load <save>`) or `coc TestingHall` + `pcb`. Expect `0xC0000005` UAF at `PlayerCharacter::UpdateChaseCamera:8862` (`pHorseAlpha->UpdateAlpha()`).

---
