## EVIDENCE_PACKET: PKT-w81c4hpb-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-03`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L04"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:11364-11368` (`HighProcess::FadeUpdate`), `HighProcess.cpp:11283` (`HighProcess::FadeOut`), `HighProcess.cpp:4518-4519` (`HighProcess::SaveGame`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues; sibling to `S-136` `PlayerCharacter::pLastDoorActivated`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`HighProcess::pTeleportFadeRef` stores an unrefcounted raw `TESObjectREFR*` door pointer when `TESObjectDOOR::Activate` initiates a teleport fade via `HighProcess::FadeOut(pActionActor, apItemActivated, 1)`. Across the entire codebase (all 14 references), `pTeleportFadeRef` is never scrubbed by `ProcessLists::ReferDestructorNullOut`, `~TESObjectREFR`, or cell eviction (`pcb`/`UnLoadAllTempData`). If the teleport door reference (e.g., a dynamic `0xFFxxxxxx` door/Oblivion gate or script-deleted reference) is freed during the fade duration (`fPlayerTeleportFadeSeconds` / `fActorTeleportFadeSeconds`), `FadeUpdate:11368` calls virtual `ptempref->Activate(...)` and `SaveGame:4519` reads `pTeleportFadeRef->GetFormID()` on freed memory, crashing with `0xC0000005` under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.h:874-876
    BaseProcess::FADE_STATE eFadeState;                      // 2BC. Name src: OR PDB
    float fFadeAlpha;                       // 2C0 fade timer. Name src: OR PDB
    TESObjectREFR* pTeleportFadeRef;                      // 2C4. Name src: OR PDB
```
```cpp
// src/TESShared/TESObjectDOOR.cpp:901-902
            static_cast<HighProcess*>(pprocess)->FadeOut(pActionActor, apItemActivated, 1);
            return false;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:11277-11286
void HighProcess::FadeOut(Actor* apActor, TESObjectREFR* apRef, bool abTeleport)
{
    if (eFadeState == 6 || eFadeState == 5)
        return;
    eFadeState = (BaseProcess::FADE_STATE)((abTeleport != 0) * 2 + 2);
    if (apRef)
        pTeleportFadeRef = (TESObjectREFR*)apRef;
    if (fFadeAlpha <= 0.0f)
        fFadeAlpha = 1.0f;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:11358-11376
    else if (eFadeState == FADE_TELEPORT_OUT)
    {
        float fAlpha = fFadeAlpha - ffadeDelta;
        fFadeAlpha = fAlpha;
        if (fAlpha < 0.0f)
        {
            fFadeAlpha = 0.0f;
            TESObjectREFR* ptempref = (TESObjectREFR*)pTeleportFadeRef;
            pTeleportFadeRef = 0;
            if (ptempref)
                ptempref->Activate(apActor, 0, 0, 1);
            if (apActor != pPlayer && apActor->GetDesiredProcessLevel())
            {
                eFadeState = BaseProcess::FADE_NORMAL;
                return true;
            }
            FadeIn(apActor, true);
        }
    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:4517-4520 (HighProcess::SaveGame)
    UInt32 iteleportFadeRefID = 0;
    if (pTeleportFadeRef)
        iteleportFadeRefID = ((TESForm*)pTeleportFadeRef)->GetFormID();
    pSaveLoadGame->SaveNumericID(&iteleportFadeRefID, 4);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer | `HighProcess::FadeOut` (`HighProcess.cpp:11283`) via `TESObjectDOOR::Activate` (`TESObjectDOOR.cpp:901`) | `NO` | Stores raw `TESObjectREFR* apItemActivated` into `pTeleportFadeRef`. |
| Teardown Sink 1 | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp`) | `NO` | Zero references to `pTeleportFadeRef` in `ProcessLists.cpp` (entire repo grep: 14 hits, all in `HighProcess.{h,cpp}`). |
| Teardown Sink 2 | `TESObjectREFR::~TESObjectREFR` / cell eviction (`pcb`) | `NO` | Zero references to `pTeleportFadeRef`; relies exclusively on `ReferDestructorNullOut`. |
| Deref Sink 1 | `HighProcess::FadeUpdate` (`HighProcess.cpp:11365-11368`) | `NO` | Calls `ptempref->Activate(apActor, 0, 0, 1)` on freed door pointer when `fAlpha < 0.0f`. |
| Deref Sink 2 | `HighProcess::SaveGame` (`HighProcess.cpp:4518-4519`) | `NO` | Calls `((TESForm*)pTeleportFadeRef)->GetFormID()` on freed door pointer if saved mid-fade. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor in `HighProcess` activates a dynamic `0xFFxxxxxx` teleport door (e.g., mod/script `PlaceAtMe` door or scripted portal) via `TESObjectDOOR::Activate` (`TESObjectDOOR.cpp:901`).
- **T1:** `HighProcess::FadeOut` (`HighProcess.cpp:11281-11283`) sets `eFadeState = FADE_TELEPORT_OUT`, `fFadeAlpha = 1.0f`, `pTeleportFadeRef = apItemActivated`.
- **T2:** During the fade window (`fActorTeleportFadeSeconds` / `fPlayerTeleportFadeSeconds`), a script/console deletes the dynamic door (`SetDelete(true)` -> deferred delete / `pcb`), running `~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`, which never clears `pTeleportFadeRef`.
- **T3:** On a subsequent frame, either `HighProcess::FadeUpdate` (`11368`) completes the fade and executes `ptempref->Activate(apActor, 0, 0, 1)` on freed memory, or `save` runs `HighProcess::SaveGame` (`4519`) reading `GetFormID()` on freed memory -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `PlayerCharacter::pLastDoorActivated` (`TESObjectDOOR.cpp:918`, already tracked in `S-136`); `HighProcess::SaveGame:4510-4516` (`pGreetActor`, `plastDetected` — verify in `ProcessLists.cpp` slice `w8_1c5_pl`).
- **Sink Call-Site Siblings:** `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3500-3610`) needs to scrub `HighProcess::pTeleportFadeRef` (and reset `eFadeState` when `FADE_TELEPORT_OUT`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla static `.esm` teleport doors are persistent (`0x00xxxxxx`) and are not deleted mid-session except on `Revert`/world clear (where actors are also torn down). However, dynamic `0xFFxxxxxx` doors/portals spawned by mods/scripts (`PlaceAtMe` + `DeleteReference` / `SetDelete` / `pcb`) or Oblivion gates destroyed via script while an NPC is mid-teleport-fade are immediately freed while the actor survives, triggering the UAF deterministically.

---
