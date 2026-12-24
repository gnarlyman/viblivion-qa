## EVIDENCE_PACKET: PKT-w81c5pl-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-04`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L09"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-006` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:2673-2678, 1429-1456, 2206-2211` (`ProcessLists::IsCrimeinGlobalCrimeList`, `GetCrimeinGlobalCrimeList`, `GetNumberofCrimes`)
- **Impact Class:** `UAF_CRASH` *(Out-of-bounds type-confusion crash)*
- **`pr_relation`:** `NONE` *(Not touched by PR `#115` or `fork#16`; not tracked in `G-*`/`S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ProcessLists::GlobalCrimeListArray` has length `6` (`CRIME_TYPE_STEAL=0` .. `CRIME_TYPE_STEAL_HORSE=5`; `CRIME_TYPE_COUNT=6`), immediately followed in class layout by `BSSimpleList<NiPointer<BSTempEffect>> GlobalTempEffectList`. Four crime lookup methods check `<= TESPackage::CRIME_TYPE_COUNT` or `<= 6` instead of `< 6` (and `GetCrimeIndex`/`GetCrimeByIndex` omit bounds checks entirely). The script/console command `GetCrimeKnown` (`Script::GetCrimeKnownFunction`) passes an unchecked `SInt16` crime type directly to `IsCrimeinGlobalCrimeList`. Passing `6` reads `GlobalTempEffectList.m_item` (`BSTempEffect*`) as a `BSSimpleList<Crime*>*`, dereferencing the `BSTempEffect` vtable pointer as `Crime*` and its `m_uiRefCount` (e.g., `0x1`) as `m_pkNext`, causing a deterministic 1-command `0xC0000005` crash.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.h:395-396 & src/TESShared/Package.h:211-221
    BSSimpleList<Crime*>* GlobalCrimeListArray[6]; // 28 one per crime type. Name src: OR PDB
    BSSimpleList<NiPointer<BSTempEffect> > GlobalTempEffectList; // 40. Name src: OR PDB

// Package.h:211-221
    enum CRIME_TYPE
    {
        CRIME_TYPE_NONE = -1,
        CRIME_TYPE_STEAL = 0,
        CRIME_TYPE_PICKPOCKET = 1,
        CRIME_TYPE_TRESPASS = 2,
        CRIME_TYPE_ATTACK = 3,
        CRIME_TYPE_MURDER = 4,
        CRIME_TYPE_STEAL_HORSE = 5,
        CRIME_TYPE_COUNT = 6,
    };
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:2673-2691 (Primary reachable crash site)
bool ProcessLists::IsCrimeinGlobalCrimeList(Actor* apTarget, Actor* apCriminal, Actor* apAwareCrime, TESPackage::CRIME_TYPE aeType, TESForm* apform, SInt32 aiCrimeNumber)
{
    if ((SInt32)aeType > -1 && (SInt32)aeType <= 6)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        while (pGlobalCrimeList)
        {
            if (!pGlobalCrimeList->GetItem())
                break;
            Crime* pcrime = pGlobalCrimeList->m_item;
            pGlobalCrimeList = pGlobalCrimeList->m_pkNext;
            if (pcrime->GetCrimeType() == aeType && pcrime->GetCriminal() == apCriminal
                && (pcrime->GetCrimeTarget() == (TESObjectREFR*)apTarget || !apTarget)
                && (aiCrimeNumber == -1 || aiCrimeNumber == pcrime->GetCrimeNumber())
                && (!apAwareCrime || pcrime->DoesActorKnowaboutCrime(apAwareCrime)))
                return true;
        }
        return false;
    }
    return false;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:1429-1467 & 2206-2227 (Sibling off-by-one sites)
Crime* ProcessLists::GetCrimeinGlobalCrimeList(TESPackage::CRIME_TYPE aeType, SInt32 aiCrime)
{
    if ((SInt32)aeType > TESPackage::CRIME_TYPE_NONE && (SInt32)aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        ...
    }
    return 0;
}

Crime* ProcessLists::GetCrimeinGlobalCrimeList(Actor* apCriminal, TESObjectREFR* apVictim, TESPackage::CRIME_TYPE aeType)
{
    if (aeType > TESPackage::CRIME_TYPE_NONE && aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        ...
    }
    return 0;
}

SInt32 ProcessLists::GetNumberofCrimes(TESPackage::CRIME_TYPE aeType, Actor* apActor)
{
    if (aeType > TESPackage::CRIME_TYPE_NONE && aeType <= TESPackage::CRIME_TYPE_COUNT)
    {
        BSSimpleList<Crime*>* pGlobalCrimeList = GlobalCrimeListArray[aeType];
        ...
    }
    return 0;
}
```

```cpp
// src/TESShared/TESScriptFunctions.cpp:7141-7152, 11422-11426, 11756 & src/TESShared/TESScript.cpp:1778-1785
bool Script::GetCrimeKnownFunction(SCRIPT_FUNCTION_ARGS)
{
    afReturnValue = 0.0;
    SInt32 iCrime = 0;
    Actor* pCriminal = 0;
    Actor* pVictim = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &iCrime, &pCriminal, &pVictim))
        return false;
    if (g_processManager.IsCrimeinGlobalCrimeList(pVictim, pCriminal, dynamic_cast<Actor*>(apRefObject), (TESPackage::CRIME_TYPE)iCrime, 0, -1))
        afReturnValue = 1.0;
    return true;
}

// TESScript.cpp:1778-1785
            case SCRIPT_PARAM_CRIME_TYPE:
            {
                SInt16 sValue = *(UInt16*)(apCompiledParams + auiOffset);
                auiOffset += 2;
                if (apScript->GetInitialized())
                    *va_arg(args, SInt32*) = sValue;
                break;
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Console/Script Entry | `Script::GetCrimeKnownFunction` (`TESScriptFunctions.cpp:7141-7152`) | `NO` | Passes raw parsed `SInt16 iCrime` directly as `(TESPackage::CRIME_TYPE)iCrime` into `IsCrimeinGlobalCrimeList`. |
| Condition Caller | `Script::GetCrimeConditionFunction` (`TESConditionFunctions.cpp:1510-1515`) | `YES` | Properly checks `if (iType > -1 && iType < 6)` before calling `IsCrimeinGlobalCrimeList`. |
| OOB Read & Crash | `ProcessLists::IsCrimeinGlobalCrimeList` (`ProcessLists.cpp:2675-2687`) | `NO` | Allows `aeType == 6`, reading `GlobalTempEffectList.m_item` (`BSTempEffect*`) as `BSSimpleList<Crime*>*`. |
| Sibling OOBs | `GetCrimeinGlobalCrimeList` (`:1431, 1453`), `GetNumberofCrimes` (`:2208`), `GetCrimeIndex` (`:660`), `GetCrimeByIndex` (`:679`) | `NO` | First three check `<= 6`; `GetCrimeIndex`/`GetCrimeByIndex` perform no bounds check at all (taking `char ccrimeType` from `.ess` in `AlarmPackage::LoadGame`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In any gameplay save or new game, trigger any temporary effect so `g_processManager.GlobalTempEffectList.m_item` holds a non-null `BSTempEffect*` (e.g., swing a weapon at a wall/actor to spawn a decal, or cast any spell).
- **T1:** Execute in console (or any `.esp` script): `player.GetCrimeKnown 6 player player`.
- **T2:** `Script::GetCrimeKnownFunction` parses `iCrime = 6` (`TESScript.cpp:1780`) and calls `g_processManager.IsCrimeinGlobalCrimeList(pPlayer, pPlayer, pPlayer, (TESPackage::CRIME_TYPE)6, 0, -1)`.
- **T3:** `ProcessLists.cpp:2675` evaluates `(SInt32)aeType <= 6` as `true` and reads `GlobalCrimeListArray[6]`, which on x64 is `GlobalTempEffectList.m_item` (the `BSTempEffect*` object pointer).
- **T4:** Iteration 1 loads `pcrime = pGlobalCrimeList->m_item` (offset `+0x00`: the `BSTempEffect` vtable pointer!) and advances `pGlobalCrimeList = pGlobalCrimeList->m_pkNext` (offset `+0x08`: `NiRefObject::m_uiRefCount`, e.g., `1` or `2`).
- **T5:** Iteration 2 evaluates `pGlobalCrimeList->GetItem()` at address `0x0000000000000001` (or `0x2`) -> immediate deterministic `0xC0000005` read AV!

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ProcessLists::AddtoGlobalCrimeList` (`ProcessLists.cpp:2631`): Correctly checks `>= TESPackage::CRIME_TYPE_COUNT`.
  - `ProcessLists::GetCrimeinGlobalCrimeList` (`ProcessLists.cpp:1431, 1453`), `ProcessLists::GetNumberofCrimes` (`ProcessLists.cpp:2208`): All three have the exact same `<= TESPackage::CRIME_TYPE_COUNT` off-by-one.
  - `ProcessLists::GetCrimeIndex` (`ProcessLists.cpp:660`) and `ProcessLists::GetCrimeByIndex` (`ProcessLists.cpp:679`): Zero bounds checking on `aeType` (unchecked `char` from `.ess` in `AlarmPackage`).
- **Sink Call-Site Siblings:** `Script::GetCrimeConditionFunction` (`TESConditionFunctions.cpp:1510`) correctly guards `iType < 6`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify whether `ScriptCompiler::StandardCompile` rejects literal `6` for `SCRIPT_PARAM_CRIME_TYPE` at compile time in console mode (if the console compiler validates `< 6`, a precompiled `.esp` or OBSE script or `SCRIPT_PARAM_CRIME_TYPE` accepting integer literals `0..6` still passes `6` to `ParseParameters`). Even if console rejects `6`, `.esp` bytecode stores an unchecked `SInt16` (`TESScript.cpp:1780`), and `GetCrimeByIndex` takes an unchecked byte from `.ess`.

---
