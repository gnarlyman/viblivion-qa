## EVIDENCE_PACKET: PKT-au1c1d-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-au1c1d-03`
- **Merged Stage-1 Leads:** `["AU-1C-1d-L07"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-011` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`)
- **Primary Location & Symbol:** `src/TESShared/ExtraDataObjects.h:1331-1342` (`ExtraTravelHorse::pHorse`), `src/OBSE/Commands_MiscReference.cpp:83-119` (`Cmd_GetTravelHorse_Execute` / `Cmd_SetTravelHorse_Execute`), & `src/Oblivion/AI/ProcessLists.cpp:3604-3605` (`ProcessLists::ReferDestructorNullOut`)
- **Impact Class:** `UAF_CRASH` (plus `NULL_DEREF_CRASH` on `SetTravelHorse 0`)
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` *(PR `#71` touches `OBSE/Commands_MiscReference.cpp` for expanded plugin limits, not `SetTravelHorse`/`GetTravelHorse` or `ReferDestructorNullOut`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`ExtraTravelHorse::pHorse` stores a raw non-refcounted `TESObjectREFR*` pointing to an NPC's travel horse, yet **no teardown sink anywhere in `Oblivion64.exe` scrubs `EXTRA_TRAVELHORSE`** (`ProcessLists::ReferDestructorNullOut` only calls `pactor->SetHorse(0)`, which clears `Character::pHorseRider` and never touches `ExtraTravelHorse`). Native x64 OBSE `SetTravelHorse` (built into `Oblivion64.exe`) allows assigning any `0xFFxxxxxx` spawned/summoned/leveled horse reference (or `NULL`!) directly to `ExtraTravelHorse::pHorse`. Purging the `0xFFxxxxxx` horse via `pcb` / cell unload frees the `TESObjectREFR*`, arming an immediate `0xC0000005` UAF crash in AI horse checks (`LowProcess`, `FleePackage`, `Actor`) and `GetTravelHorse`/`SetTravelHorse`; additionally, passing `0` to `SetTravelHorse` leaves `pHorse == NULL`, crashing `GetTravelHorse`/`SetTravelHorse` on unchecked `xHorse->pHorse->GetFormID()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/ExtraDataObjects.h:1331-1342
// CLASS ExtraTravelHorse. Name src: EXE
class ExtraTravelHorse : public BSExtraData
{
public:
    ExtraTravelHorse();
    virtual bool Compare(BSExtraData* other);

    TESObjectREFR* pHorse; // 0C. Name src: OR PDB
};
```

```cpp
// src/OBSE/Commands_MiscReference.cpp:83-119
static bool Cmd_GetTravelHorse_Execute(COMMAND_ARGS)
{
	result = 0;
	UInt32* refResult = (UInt32*)&result;
	if (!thisObj) return true;

	ExtraTravelHorse* xHorse = GetXData<ExtraTravelHorse>(thisObj->GetExtra(), EXTRA_TRAVELHORSE);
	if (xHorse)
		*refResult = xHorse->pHorse->GetFormID();
	return true;
}

static bool Cmd_SetTravelHorse_Execute(COMMAND_ARGS)
{
	UInt32* refResult = (UInt32*)&result;
	*refResult = 0;

	if (!thisObj) return true;
	TESObjectREFR* objectRef = NULL;
	if (!ExtractArgs(PASS_EXTRACT_ARGS, &objectRef))
		return true;
	if (!thisObj || thisObj->GetFormType() != kFormType_ACHR) return true;	//only NPCs may have travel horses

	ExtraTravelHorse* xHorse = GetXData<ExtraTravelHorse>(thisObj->GetExtra(), EXTRA_TRAVELHORSE);
	if (xHorse) {
		*refResult = xHorse->pHorse->GetFormID();
		xHorse->pHorse = objectRef;
	}
	else
	{
		xHorse = new ExtraTravelHorse();
		xHorse->pHorse = objectRef;
		thisObj->GetExtra()->AddExtra(xHorse);
	}

	return true;
}
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3604-3605 & src/Oblivion/AI/Character.cpp:624-629
// Inside ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor):
            if (pactor->GetHorse() == apActor)
                pactor->SetHorse(0);
// Character::SetHorse ONLY clears pHorseRider, NEVER ExtraTravelHorse:
void Character::SetHorse(Creature* apHorse)
{
    Actor* phorse = pHorseRider;
    this->pHorseRider = apHorse;
    if (apHorse || !phorse)
        return;
```

```cpp
// src/Oblivion/AI/LowProcess.cpp:2278-2300 (dereference sink on AI update)
    TESPackage* ppack = apActor->GetCurrentPackage();
    TESObjectREFR* ptravelhorse = apActor->GetExtra()->GetTravelHorse();
    Actor* phorse = 0;
    if (ptravelhorse && ptravelhorse->IsActor())
        phorse = (Actor*)ptravelhorse;
...
    if (ppack->GetHorseFlag() || close)
    {
        if (ptravelhorse && phorse && phorse->GetCurrentAIProcess() && !phorse->IsDead(false) && !phorse->GetRider())
        {
            ptravelhorse->GetExtra()->SetOwnership(apActor->GetObjectReference());
```

```cpp
// src/Oblivion/AI/FleePackage.cpp:399-410 (dereference sink on flee)
NiPoint3 FleePackage::CalculateFleePointInterior(Actor* apActor, Actor* aptarget, bool abusedoor)
{
    if (apActor->GetTravelHorse() && !apActor->GetHorse())
    {
        TESObjectREFR* ptravelhorse = apActor->GetTravelHorse();
        Actor* phorse = dynamic_cast<Actor*>(ptravelhorse);
        if (ptravelhorse && phorse && phorse->GetCurrentAIProcess())
        {
            ptravelhorse->GetExtra()->SetOwnership(apActor->GetObjectReference());
            if (ptravelhorse->GetWorldSpace() == apActor->GetWorldSpace() && !ptravelhorse->IsDead(false)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| OBSE Writer | `Cmd_SetTravelHorse_Execute` (`OBSE/Commands_MiscReference.cpp:95-119`) | `NO` | Allows any `0xFFxxxxxx` ref or `NULL`; bypasses `ExtraDataList::SetTravelHorse(0)` removal; unchecked `xHorse->pHorse->GetFormID()` on line 108. |
| Plugin Loader | `ExtraDataList::Load` / `InitItem` (`ExtraDataList.cpp:2146, 2330-2343`) | `YES` | Resolves `.esp` `XHRS` ref and removes extra if missing or `!horse->IsHorse()`. |
| Actor Teardown | `Actor::~Actor` (`Actor.cpp:11069`) -> `ReferDestructorNullOut` (`ProcessLists.cpp:3604-3605`) | `NO` | Only clears `Character::pHorseRider` via `SetHorse(0)`, never `EXTRA_TRAVELHORSE`. |
| Ref Teardown | `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3208-3260`) | `NO` | Does not scrub `EXTRA_TRAVELHORSE` on any actor. |
| AI / OBSE Readers | `LowProcess.cpp:2281`, `FleePackage.cpp:404`, `Actor.cpp:2555`, `Commands_MiscReference.cpp:91,108` | `NO` | Virtual calls (`IsActor()`, `dynamic_cast<Actor*>`, `GetFormID()`) on freed/null `pHorse`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T5`)
- **T0 (UAF path):** Spawn a temporary `0xFFxxxxxx` horse via `player.placeatme <HorseBaseID> 1` (e.g. `00023DE7`) in an interior/exterior cell next to a persistent NPC `N`.
- **T1:** Assign it as `N`'s travel horse via built-in OBSE command `N.SetTravelHorse <horseRefID>` (`OBSE/Commands_MiscReference.cpp:113-115`). `N->m_Extra` now holds `ExtraTravelHorse::pHorse = horseRef`.
- **T2:** Kill the spawned horse (`<horseRefID>.kill`), travel away (`coc TestingHall`), and run `pcb` (or cell reset) so `UnLoadAllTempData` deletes the `0xFFxxxxxx` horse (`Actor::~Actor` -> `ReferDestructorNullOut`).
- **T3:** `ReferDestructorNullOut` skips `N`'s `ExtraTravelHorse::pHorse`. Under `--guard-heap 1`, the page backing `horseRef` is unmapped.
- **T4:** Execute `N.GetTravelHorse` (`OBSE/Commands_MiscReference.cpp:91`) or wait for `N`'s AI tick (`LowProcess.cpp:2281` `ptravelhorse->IsActor()`) / flee (`FleePackage.cpp:404` `dynamic_cast<Actor*>(ptravelhorse)`): immediate `0xC0000005` UAF crash!
- **T0-alt (Null deref path):** Execute `N.SetTravelHorse 0` followed by `N.GetTravelHorse` (or a second `N.SetTravelHorse`) -> immediate `0xC0000005` null read at `Commands_MiscReference.cpp:91` / `:108`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `ExtraXTarget::pTarget` (`AU-1C-1d-L06`): No OBSE/script setter; `.esp`-only (`KILLED_STAGE2`).
  - `ExtraMerchantContainer::pContainer` (`AU-1C-1d-L08`): OBSE `SetMerchantContainer` (`OBSE/Commands_Actor.cpp:359`) is dead (`dynamic_cast<TESNPC*>(thisObj)` always fails); `.esp`-only (`KILLED_STAGE2`).
  - `ExtraRandomTeleportMarker::pMarker` (`AU-1C-1d-L11`): No OBSE/script setter; `.esp`-only.
- **Sink Call-Site Siblings:**
  - `ExtraDataList::SetTravelHorse` (`ExtraDataList.cpp:5671-5687`) correctly calls `RemoveExtra(EXTRA_TRAVELHORSE)` on `apRef == 0`, proving `Cmd_SetTravelHorse_Execute` bypassing it is an OBSE bug (`PB-011`) on top of the missing `ReferDestructorNullOut` scrub (`PB-001`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
1. **Vanilla-only vs OBSE reachability:** Without OBSE `SetTravelHorse`, `ExtraTravelHorse` is only populated from `.esm`/`.esp` `XHRS` subrecords pointing to persistent plugin horses (which live until `TESDataHandler::ClearData()`). However, OBSE is natively integrated into `Oblivion64.exe` and `PB-011` explicitly covers native OBSE command hazards; both the UAF (spawned horse + `pcb`) and the null deref (`SetTravelHorse 0`) are directly triggerable from the console in unmodified `Oblivion64.exe` with zero `.esp` mods!
2. **Whether `ExtractArgs` accepts `0` for `SetTravelHorse`:** Even if `ExtractArgs` rejects literal `0` in console syntax, an uninitialized/zero script `ref` variable passed to `SetTravelHorse refVar` yields `objectRef == NULL` (while the `0xFFxxxxxx` `PlaceAtMe` + `pcb` UAF requires no null argument at all).

---
