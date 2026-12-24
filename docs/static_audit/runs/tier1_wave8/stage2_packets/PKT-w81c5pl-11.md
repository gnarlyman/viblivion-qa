## EVIDENCE_PACKET: PKT-w81c5pl-11

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-11`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L15"]` *(narrowed strictly to `SendActorsYellAlarm` after refuting `SendCrimetoHighList:3055` via `FP-011` and `SendResistArresttoGuards:1974-1975` via `FP-004`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3145-3150` (`ProcessLists::SendActorsYellAlarm`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::SendActorsYellAlarm` explicitly anticipates a nullable `apCrime->GetCriminal()` by guarding its entire body with `if (apCriminal)` at line 3150, yet unconditionally dereferences `apCriminal->GetParentCell()` and `apCriminal->GetWorldSpace()` four lines earlier (lines 3146-3147). Because `Crime::InitLoadGame()` resolves `pcriminal` via `TESForm::GetFormByNumericID(icriminalID)` and leaves `Crime` objects live in `GlobalCrimeListArray` and `AlarmPackage::pCrimeList` when the criminal's plugin/form is missing (`pcriminal == nullptr`), `HighProcess::CallforHelp` reaches `SendActorsYellAlarm` with `apCriminal == nullptr` and immediately crashes (`0xC0000005`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3142-3155
BSSimpleList<TESObjectREFR*>* ProcessLists::SendActorsYellAlarm(Crime* apCrime, BSSimpleList<TESObjectREFR*>* apDoorList)
{
    BSSimpleList<TESObjectREFR*>* preflist = new BSSimpleList<TESObjectREFR*>;
    Actor* apCriminal = apCrime->GetCriminal();
    TESObjectCELL* pcrimcell = apCriminal->GetParentCell();
    TESWorldSpace* pcrimworld = apCriminal->GetWorldSpace();
    apCrime->breported = true;
    float fdistance;
    if (apCriminal)
    {
        for (SInt32 i = 0; i < 4; i++)
```

```cpp
// src/Oblivion/AI/AlarmPackage.cpp:419-426 (Crime::InitLoadGame leaves pcriminal == nullptr on unresolved FormID)
void Crime::InitLoadGame()
{
    UInt32 icrimetargetID = (UInt32)(uintptr_t)pcrimetarget;
    if (icrimetargetID)
        this->pcrimetarget = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(icrimetargetID));
    UInt32 icriminalID = (UInt32)(uintptr_t)pcriminal;
    if (icriminalID)
        this->pcriminal = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(icriminalID));
```

```cpp
// src/Oblivion/AI/HighProcess.cpp:4020-4035 & 3924-3939 (Caller passes pcrime with null pcriminal into SendActorsYellAlarm)
    BSSimpleList<Crime*>* plist = ppack->GetCrimeList();
    bool bflee = true;
    for (; plist; plist = plist->m_pkNext)
    {
        Crime* pcrime = plist->m_item;
        if (!pcrime)
            break;
        TESObjectREFR* pcrimeRef = pcrime->GetCrimeTarget();
        Actor* pcrimeAct = 0;
        if (pcrimeRef && pcrimeRef->IsActor())
            pcrimeAct = (Actor*)pcrimeRef;
        if (!pcrime->GetGuardResponding())
            CallforHelp(apActor, pCriminal, pcrime);

// HighProcess.cpp:3924-3939
void HighProcess::CallforHelp(Actor* apActor, Actor* pCriminal, Crime* pcrime)
{
    ...
    BSSimpleList<TESObjectREFR*>* pRefList = g_processManager.SendActorsYellAlarm(pcrime, &DoorRefListCrime);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Null Producer | `Crime::InitLoadGame` (`AlarmPackage.cpp:423-425`) | `NO` | Leaves `Crime::pcriminal = nullptr` (without deleting the `Crime` or removing it from `AlarmPackage::pCrimeList`) when `GetFormByNumericID` fails (removed `.esp` NPC). |
| Caller | `HighProcess.cpp:4032` -> `HighProcess::CallforHelp` (`:3937`) | `NO` | Passes `pcrime` directly to `SendActorsYellAlarm(pcrime, &DoorRefListCrime)` without checking `pcrime->GetCriminal()`. |
| Crash Sink | `ProcessLists::SendActorsYellAlarm` (`ProcessLists.cpp:3146-3147`) | `NO` | Dereferences `apCriminal->GetParentCell()` and `apCriminal->GetWorldSpace()` before `if (apCriminal)` at line 3150. |
| Refuted Sibling 1 | `ProcessLists::SendCrimetoHighList` (`ProcessLists.cpp:3055`) | `YES (FP-011)` | `BSSimpleList::ItemsInList()` (`BSSimpleList.inl:132-141`) checks `for (const BSSimpleList<T>* node = this; node; ...)`; safe on MSVC x64 (only leaks non-null returned list). |
| Refuted Sibling 2 | `ProcessLists::SendResistArresttoGuards` (`ProcessLists.cpp:1974-1975`) | `YES (FP-004)` | Sole caller `HighProcess::GuardCallforHelp` (`HighProcess.cpp:1826`) <- `Script::StartCombatFunction` (`TESScriptFunctions.cpp:9152`) checks `!pTarget` before calling. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mod-added NPC `M` commits a crime witnessed by a non-guard NPC `W`, creating a `Crime` (`pcriminal = M`) stored in `GlobalCrimeListArray` and `W`'s `AlarmPackage::pCrimeList` (`bguardrespond == false`). Player saves while `W` is actively alarmed.
- **T1:** Player removes the `.esp` defining `M` and loads the save.
- **T2:** `Crime::InitLoadGame()` (`AlarmPackage.cpp:423-425`) fails to resolve `M`'s FormID, setting `pcrime->pcriminal = nullptr` while keeping `pcrime` attached to `W`'s `AlarmPackage`.
- **T3:** On the first AI tick after load, `W`'s `HighProcess` runs its `AlarmPackage` (`HighProcess.cpp:4031-4032`), sees `!pcrime->GetGuardResponding()`, and calls `CallforHelp(W, ..., pcrime)` -> `g_processManager.SendActorsYellAlarm(pcrime, &DoorRefListCrime)`.
- **T4:** `ProcessLists.cpp:3145-3146` loads `apCriminal = nullptr` and immediately calls `apCriminal->GetParentCell()` -> `0xC0000005` null-deref crash 4 lines before `if (apCriminal)` (line 3150).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::SendResistArresttoGuards` (`ProcessLists.cpp:1974-1977`) has the exact same inverted null-check anti-pattern (`pref->GetParentCell()` before `if (!pref)`), currently dormant by callers (`FP-004` via `StartCombatFunction:9152`).
  - Both `SendResistArresttoGuards` (`:2022`) and `SendActorsYellAlarm` (`:3186`) also dereference `pTel->GetLinkedDoor()->GetParentCell()` without null-checking `GetLinkedDoor()`.
- **Sink Call-Site Siblings:** `Character.cpp:1821` also calls `pCurrentProcess->CallforHelp(this, apCrime->GetCriminal(), apCrime)` without checking `apCrime->GetCriminal()` when `apCrime->bgoldadded` is already `true` (or NPC responsibility `< 100`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires a `Crime` with `pcriminal == nullptr` (achievable by saving mid-alarm when a mod-added NPC is the criminal, then loading with that `.esp` removed).
- Note that `SendCrimetoHighList:3055` (`IsActorTargetingREFinPackage(...)->ItemsInList()`) is explicitly **refuted** as a crash under `FP-011` (and only exhibits a minor heap leak when non-null), and `SendResistArresttoGuards:1974-1975` is explicitly **dormant** under `FP-004` (`StartCombatFunction:9152` enforces `pTarget != nullptr`). Only `SendActorsYellAlarm:3146-3147` has a proven live null-deref path.
