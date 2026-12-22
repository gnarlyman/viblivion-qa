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
