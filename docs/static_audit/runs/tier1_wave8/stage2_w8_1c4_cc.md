```json
{
  "cluster_id": "w81c4cc",
  "killed_leads": [
    {
      "lead_id": "w8_1c4_cc-L06",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/BSSimpleList.cpp:57-88 (Insert rejects !item), src/Oblivion/AI/ModifierList.cpp:854-877 (Remove unlinks non-head nodes and calls RemoveHead on head), and src/TESShared/BSSimpleList.inl:115-127 (RemoveHead pulls m_pkNext->m_item forward and only zeroes m_item when m_pkNext == 0). Thus BSSimpleList<CombatMagicItem*> can never hold an interior null m_item node; SaveCombatMagicItemList (CombatController.cpp:1038-1046) cannot desync on null items. The UInt16 GetSaveSize() return ceiling is the shared TESForm::GetSaveSize interface limit already tracked in S-1/S-59/S-85/S-138."
    },
    {
      "lead_id": "w8_1c4_cc-L08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "kill_proof": "CombatController::HandleDismount (CombatController.cpp:1967-1982) is called solely from CombatController::Update (CombatController.cpp:1199), whose sole caller Actor::UpdateCombat (Actor.cpp:4455,4489) requires GetCombatController() != nullptr. Actor::GetCombatController (Actor.cpp:1351-1357) requires pCurrentProcess && pCurrentProcess->pCurrentPackage == this (non-null). Every StopCombat path in Update before line 1199 returns immediately (lines 1121,1135,1150,1156). MiddleHighProcess::GetPackageThatIsRunning (MiddleHighProcess.cpp:567-572, inherited by HighProcess) returns pRunOncePackage ? pRunOncePackage : pCurrentPackage (BaseProcess.h:524 returns pCurrentPackage), which is guaranteed non-null at line 1972."
    },
    {
      "lead_id": "w8_1c4_cc-L10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "CombatController::Copy (CombatController.cpp:792-796) has a real local bug (evaluates apCopy->GetFormType() != CSTY_ID before !apCopy, and checks CSTY_ID instead of PACK_ID), but has zero reachable callers in Oblivion64.exe: CombatController inherits form type PACK_ID from TESPackage, and all virtual Copy callers (OBSE Commands_Inventory.cpp:384-386 CloneForm; TESForm.cpp:1517-1523 CreateDuplicateForm) instantiate via TESDataHandler::CreateFormOfType(PACK_ID) which constructs base TESPackage (dispatching TESPackage::Copy), never CombatController."
    },
    {
      "lead_id": "w8_1c4_cc-L11",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-011",
      "dormant_shunt": false,
      "kill_proof": "1) BSSimpleList<T>::CountItems() (src/TESShared/TESRace.cpp:1544-1553) is a non-virtual single-inheritance member whose loop 'for (const BSSimpleList<T>* node = this; node; node = node->m_pkNext)' explicitly guards this != nullptr and safely returns 0 on Windows MSVC x64 when pOnStationCoordinates is nullptr at CombatController.cpp:6316 (FP-011). 2) CombatController::ClearOnStationCoordinateList (CombatController.cpp:3288-3303) has only a single caller in the entire tree: CombatController::~CombatController (CombatController.cpp:3339), so pRepositionCoordinate is never read after it."
    },
    {
      "lead_id": "w8_1c4_cc-L12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "CombatController::ChooseStrategy (CombatController.cpp:378-383) omits a null check on apAttacker->GetCurrentAIProcess() at line 383 after guarding it at lines 379-380, but 100% of its 6 callers guarantee non-null pCurrentProcess: CombatController.cpp:1801,6179,6205,6599,6632 run only on an active CombatController (requiring pCurrentProcess != nullptr via Actor::GetCombatController at Actor.cpp:1353 and Update at CombatController.cpp:1115), and MiddleHighProcess.cpp:2173 runs inside apActor->GetCurrentAIProcess()->EnterCombat (this == apActor->pCurrentProcess != nullptr)."
    }
  ],
  "survived_packets": [
    "PKT-w81c4cc-01",
    "PKT-w81c4cc-02",
    "PKT-w81c4cc-03",
    "PKT-w81c4cc-04",
    "PKT-w81c4cc-05",
    "PKT-w81c4cc-06"
  ]
}
```

---

## EVIDENCE_PACKET: PKT-w81c4cc-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-01`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L01", "w8_1c4_cc-L02"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:4137-4159,4633-4702,5855-5906,7449-7486` (`CombatController::CastCombatMagic`, `CombatController::SpellCast`, `CombatController::RemoveMagicItem`, `CombatController::HandleBuff`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(No open upstream or fork PR touches `CombatController.{h,cpp}` or `CombatController::SpellCast`/`CastCombatMagic`; distinct from `G-154..G-189` and `S-1..S-151`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`CombatController` owns `CombatMagicItem` heap objects in its magic lists and `pChosen*` slots while aliasing them via raw non-owning pointers (`apMagicItem` stack parameter in `CastCombatMagic`, and member `pBuffMagic`). Two deterministic UAF sinks break this lifetime invariant:
1. **Synchronous potion self-deletion UAF in `CastCombatMagic`:** `CastCombatMagic` calls `pAttacker->DrinkPotion(ppotion, 0, true)` (`:4643`), which synchronously calls `ReleaseCast(0)` -> `Actor::SpellCast` -> `CombatController::SpellCast` -> `RemoveMagicItem(slot)` -> `delete apMagicItem` (`:4158`). Upon returning to `CastCombatMagic`, line `4699` dereferences `apMagicItem->pMagicItem->GetFullName()` from the freed `CombatMagicItem` whenever `bShowVerboseMessages` (`ToggleVerbose` / `tv`) is enabled.
2. **Un-cleared `pBuffMagic` alias UAF in `HandleBuff` and `SaveGame`:** `StartBuff(apItem)` aliases `pBuffMagic = apItem` (`:3881`) to a `pChosen*` slot, and `SetStrategy` (`:2800-2832`) never clears `pBuffMagic` on strategy interruption (`TakeHit`/`CheckWantRestore`/knockout). Neither `CombatController::SpellCast` (`:5855-5906`) nor `RemoveMagicItem` (`:4137-4159`) clears `pBuffMagic` when freeing a consumed potion/scroll `CombatMagicItem`, leaving `pBuffMagic` dangling for `HandleBuff` (`:7469` -> `CastCombatMagic:4636`) and `SaveGame` (`:1007` -> `SaveCombatMagicItemID:1025`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/CombatController.h:867-875
    CombatMagicItem* pMeleeMagic;          // 7C. Name src: OR PDB
    CombatMagicItem* pRangedMagic;         // 80. Name src: OR PDB
    CombatMagicItem* pRestoreMagic;        // 84. Name src: OR PDB
    CombatMagicItem* pCounterEffectMagic;  // 88. Name src: OR PDB
    CombatMagicItem* pBuffMagic;           // 8C. Name src: OR PDB
    CombatMagicItem* pChosenBuffMagic;         // 90. Name src: OR PDB
    CombatMagicItem* pChosenBoundArmorMagic;   // 94. Name src: OR PDB
    CombatMagicItem* pChosenBoundWeaponMagic;  // 98. Name src: OR PDB
    CombatMagicItem* pChosenSummoningMagic;    // 9C. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/CombatController.cpp:4633-4702
bool CombatController::CastCombatMagic(CombatMagicItem* apMagicItem, MagicTarget* apTarget)
{
    bool bcast = false;
    switch (apMagicItem->pMagicItem->GetSpellType())
    {
    case MagicSystem::POTION:
    {
        AlchemyItem* ppotion = dynamic_cast<AlchemyItem*>(apMagicItem->pMagicItem);
        if (ppotion->IsLoaded())
        {
            pAttacker->DrinkPotion(ppotion, 0, true);
            bcast = true;
            break;
        }
        if (!ppotion->IsLoading())
            ppotion->Preload(0);
        return bcast;
    }
    case MagicSystem::ENCHANTMENT:
    {
        if (!apMagicItem->pEnchantedItem)
            return false;
        TESObjectBOOK* pbook = dynamic_cast<TESObjectBOOK*>((TESBoundObject*)apMagicItem->pEnchantedItem->GetContainerObject());
        if (!pbook || !pbook->GetFormEnchanting())
            return false;
        if (!pbook->GetFormEnchanting()->IsLoaded())
        {
            if (!pbook->GetFormEnchanting()->IsLoading())
                pbook->GetFormEnchanting()->Preload(0);
            return bcast;
        }
        if (FireInTheHole(apMagicItem))
            return false;
        pAttacker->CastScroll(pbook, apTarget);
        bcast = true;
        break;
    }
    case MagicSystem::SPELL:
    case MagicSystem::POWER:
    case MagicSystem::LESSER_POWER:
    {
        if (!((MagicItem*)apMagicItem->pMagicItem)->IsLoaded())
        {
            if (!((MagicItem*)apMagicItem->pMagicItem)->IsLoading())
                ((MagicItem*)apMagicItem->pMagicItem)->Preload(0);
            return bcast;
        }
        if (pAttacker->GetCurrentSpell())
            return false;
        if (!ShouldCastHostile(apMagicItem, false, false))
            return false;
        if (FireInTheHole(apMagicItem))
            return false;
        bcast = pAttacker->CastSpell(apMagicItem->pMagicItem, (MagicTarget*)apTarget, 0);
        if (!bcast)
            return false;
        break;
    }
    default:
        return false;
    }
    bLastSpellRestore = apMagicItem == pRestoreMagic;
    if (bShowVerboseMessages)
    {
        Actor* ptargetActor = dynamic_cast<Actor*>(apTarget);
        const char* pTargetName = ptargetActor ? ptargetActor->GetFullName() : "Self";
        Interface::PrintLine("%.20s casts %s at %.20s", pAttacker->GetFullName(), apMagicItem->pMagicItem->GetFullName(), pTargetName);
    }
    return bcast;
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:12815-12840
bool Actor::DrinkPotion(AlchemyItem* apPotion, ExtraDataList* pextra, bool abNow)
{
    if (!apPotion)
        return false;
    bool bconsumed = true;
    if (this == pPlayer && !abNow)
    {
        bconsumed = pPlayer->AddEatDrinkItem(apPotion);
        if (bconsumed)
            RemoveItem(apPotion, pextra, 1, 0, 0, 0, 0, 0, 1, 0);
    }
    else
    {
        SetCurrentSpell(apPotion);
        ReleaseCast(0);
        if (this != pPlayer)
            RemoveItem(apPotion, pextra, 1, 0, 0, 0, 0, 0, 1, 0);
    }
    if (this == pPlayer)
        QuickKeysMenu::CheckForItemsGone();
#ifdef VIBLIVION_OBSE
    if (bconsumed && abNow)
        OBSEHooks::DrinkPotion(this, apPotion);
#endif
    return bconsumed;
}
```

```cpp
// src/Oblivion/Magic/MagicCaster.cpp:843-855
        eState = MagicCaster::ERR_CANNOT_CAST;
        SpellCast(GetCurrentSpell(), false);
        SetCurrentSpell(0);
        SetDesiredTarget(0);
        return;
    }
    this->eState = MagicCaster::RELEASE;
    MagicItem* puseSpell = GetCurrentSpell();
    FindTargets(feffectStrength, apSource, 0);
    SpellCast(puseSpell, true);
    if (pLight)
        pLight->Fade(0, 0.75f);
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:3980-3988
void Actor::SpellCast(MagicItem* apSpellCast, bool abSuccess)
{
    if (!apSpellCast)
        return;
    if (GetActorValue(ActorValue::INVISIBILITY) > 0)
        MagicTarget::Dispel(MagicSystem::INVISIBILITY, apSpellCast);
    if (GetCombatController())
        GetCombatController()->SpellCast(apSpellCast);
```

```cpp
// src/Oblivion/AI/CombatController.cpp:4137-4159
void CombatController::RemoveMagicItem(CombatMagicItem* apMagicItem)
{
    if (!apMagicItem)
        return;
    if (pRangeMagicItems)
        this->pRangeMagicItems->Remove(apMagicItem);
    if (pMeleeMagicItems)
        this->pMeleeMagicItems->Remove(apMagicItem);
    if (pRestoreMagicItems)
        this->pRestoreMagicItems->Remove(apMagicItem);
    if (apMagicItem->pEnchantedItem)
        delete apMagicItem->pEnchantedItem;
    if (apMagicItem == pChosenBoundArmorMagic)
        pChosenBoundArmorMagic = 0;
    else if (apMagicItem == pChosenBoundWeaponMagic)
        pChosenBoundWeaponMagic = 0;
    else if (apMagicItem == pChosenBuffMagic)
        pChosenBuffMagic = 0;
    else if (apMagicItem == pChosenSummoningMagic)
        pChosenSummoningMagic = 0;
    apMagicItem->pMagicItem->Unload(1);
    delete apMagicItem;
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:5855-5906
void CombatController::SpellCast(MagicItem* apMagicItem)
{
    if (!apMagicItem)
        return;
    switch (apMagicItem->GetSpellType())
    {
    case MagicSystem::POTION:
    {
#define DROP_ITEM(slot) \
        if (slot && slot->pMagicItem == apMagicItem) \
        { \
            RemoveMagicItem(slot); \
            slot = 0; \
        }
        DROP_ITEM(pMeleeMagic)
        DROP_ITEM(pRangedMagic)
        CombatMagicItem* psave = pRestoreMagic;
        DROP_ITEM(pRestoreMagic)
        if (pCounterEffectMagic && psave == pCounterEffectMagic && !pRestoreMagic)
            pCounterEffectMagic = 0;
        DROP_ITEM(pCounterEffectMagic)
        DROP_ITEM(pChosenBuffMagic)
        DROP_ITEM(pChosenSummoningMagic)
        DROP_ITEM(pChosenBoundWeaponMagic)
        DROP_ITEM(pChosenBoundArmorMagic)
#undef DROP_ITEM
        return;
    }
    case MagicSystem::ENCHANTMENT:
    {
#define DROP_SCROLL(slot) \
        if (slot && slot->pMagicItem == apMagicItem && slot->pEnchantedItem && dynamic_cast<TESObjectBOOK*>((TESBoundObject*)slot->pEnchantedItem->GetContainerObject())) \
        { \
            RemoveMagicItem(slot); \
            slot = 0; \
        }
        DROP_SCROLL(pMeleeMagic)
        DROP_SCROLL(pRangedMagic)
        CombatMagicItem* psave = pRestoreMagic;
        DROP_SCROLL(pRestoreMagic)
        if (pCounterEffectMagic && psave == pCounterEffectMagic && !pRestoreMagic)
            pCounterEffectMagic = 0;
        DROP_SCROLL(pCounterEffectMagic)
        DROP_SCROLL(pChosenBuffMagic)
        DROP_SCROLL(pChosenSummoningMagic)
        DROP_SCROLL(pChosenBoundWeaponMagic)
        DROP_SCROLL(pChosenBoundArmorMagic)
#undef DROP_SCROLL
        break;
    }
    }
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:3854-3883 (StartBuff) & 7449-7486 (HandleBuff)
void CombatController::StartBuff(CombatMagicItem* apItem)
{
    if (!apItem || eCurrentStrategy == CombatController::BUFF)
        return;
    if (GetTarget() && pAttacker->GetCombatStyle()->GetBuffStandoffDistance() > 0.0f)
    {
        TESCombatStyle* pStyle = pAttacker->GetCombatStyle();
#if OBLIVION_VERSION < OBLIVION_1_2_0214
        float dDistance = GetFacingTargetDistance();
#else
        double dDistance = GetFacingTargetDistance();
#endif
        bool bStandoff = true;
        if (pStyle->GetBuffStandoffDistance() > dDistance)
        {
            if (apItem == pChosenBoundArmorMagic || apItem == pChosenBoundWeaponMagic || apItem == pChosenSummoningMagic)
                bStandoff = false;
            else if (bUnableToBuffStandoff)
                return;
        }
        if (bStandoff)
        {
            TESCombatStyle* pStyle2 = pAttacker->GetCombatStyle();
            float* pTimer = fCombatBuffStandoffTimer.GetFloatPtr();
            StartStandoff(GetTarget(), *pTimer, pStyle2->GetBuffStandoffDistance());
        }
    }
    pBuffMagic = apItem;
    SetStrategy(CombatController::BUFF);
}

void CombatController::HandleBuff()
{
    if (eCurrentStrategy != CombatController::BUFF)
        return;
    float fStandoff = pAttacker->GetCombatStyle()->GetBuffStandoffDistance();
    if (fStandoff > 0 && IsStandingOff())
        return;
    bool bAttacking = TESAnimGroup::IsAttackAction(pAttacker->GetAnimation()->GetGroup(AGS_LEFT_ARM));
    if (pBuffMagic)
    {
        if (!(MagicTimer.Check(fTimer, 0)))
            return;
        if (bAttacking)
            return;
        if (fStandoff > 0 && pBuffMagic != pChosenBoundArmorMagic && pBuffMagic != pChosenBoundWeaponMagic && pBuffMagic != pChosenSummoningMagic && GetFacingTargetDistance() < fStandoff)
        {
            bUnableToBuffStandoff = 1;
        }
        else
        {
            bool bCast = CastCombatMagic(pBuffMagic, 0);
            bUnableToBuffStandoff = 0;
            if (!bCast)
                return;
        }
        CombatTimer* timer = &MonitorBuffsTimer;
        float fTime = fTimer;
        float fDuration = *fCombatMonitorBuffsTimer.GetFloatPtr();
        timer->Reset(fTime, fDuration, -1.0f);
        float fMagicTime = fTimer;
        float fMagicDuration = *fAIMagicTimer.GetFloatPtr();
        MagicTimer.Reset(fMagicTime, fMagicDuration, -1.0f);
        pBuffMagic = 0;
        if (this->eCurrentStrategy != CombatController::NONE)
            fCurrentAttackReach = -1.0f;
        eCurrentStrategy = CombatController::NONE;
        SetManeuverState(ENGAGE);
    }
```

```cpp
// src/Oblivion/AI/CombatController.cpp:1003-1008 & 1021-1030 (SaveGame deref of dangling pBuffMagic)
        SaveCombatMagicItemID(pMeleeMagic);
        SaveCombatMagicItemID(pRangedMagic);
        SaveCombatMagicItemID(pRestoreMagic);
        SaveCombatMagicItemID(pCounterEffectMagic);
        SaveCombatMagicItemID(pBuffMagic);
...
void CombatController::SaveCombatMagicItemID(CombatMagicItem* item)
{
    UInt32 formID;
    if (item && item->pMagicItem)
        formID = item->pMagicItem->GetMagicItemFormID();
    else
        formID = 0;
    pSaveLoadGame->SaveNumericID(&formID, 4);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry / Caller | `TESScriptFunctions.cpp:6203` (`ToggleVerbose` / `tv`) | N/A | Vanilla console command flips `CombatController::bShowVerboseMessages` to `true`. |
| Sink (UAF #1) | `CombatController::CastCombatMagic` (`CombatController.cpp:4643,4699`) | `NO` | Calls `DrinkPotion` (frees `apMagicItem`), then reads `apMagicItem->pMagicItem->GetFullName()` at `:4699`. |
| Synchronous Free Chain | `Actor::DrinkPotion` (`Actor.cpp:12829`) -> `MagicCaster::ReleaseCast` (`MagicCaster.cpp:844,852`) -> `Actor::SpellCast` (`Actor.cpp:3987`) -> `CombatController::SpellCast` (`CombatController.cpp:5862-5879`) -> `RemoveMagicItem` (`CombatController.cpp:4158`) | `NO` | `RemoveMagicItem` unconditionally calls `delete apMagicItem` synchronously inside `DrinkPotion`; never nulls `pBuffMagic`. |
| Alias Writer | `CombatController::StartBuff` (`CombatController.cpp:3881`) | `NO` | Copies raw pointer `pBuffMagic = apItem` aliasing `pChosen*` slot. |
| Strategy Switch | `CombatController::SetStrategy` (`CombatController.cpp:2800-2832`) | `NO` | Overwrites `eCurrentStrategy` (e.g. from `TakeHit:5757` or `CheckWantRestore:4096`) without clearing `pBuffMagic`. |
| Sink (UAF #2) | `CombatController::HandleBuff` (`CombatController.cpp:7457,7469`) & `SaveGame` (`:1007` -> `SaveCombatMagicItemID:1025`) | `NO` | Dereferences dangling `pBuffMagic->pMagicItem` after `SpellCast` deleted the underlying `pChosen*` item. |
| Thread | Main Thread only (`Actor::UpdateCombat`, `TESSaveLoadGame::SaveGame`) | N/A | Pure single-thread lifetime/re-entrancy UAF; no lock involved. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (UAF #1 — `CastCombatMagic:4699`):** Launch `Oblivion64.exe --guard-heap 1`, load any save near an NPC (or spawn a bandit/mage with a Restore Health or Buff potion in inventory), and run console `tv` (`ToggleVerbose`, setting `CombatController::bShowVerboseMessages = true` at `TESScriptFunctions.cpp:6203`).
- **T1:** Engage the NPC in combat and damage them below `iAICombatRestoreHealthPercentage` (or let `MonitorBuffs` pick a buff potion). `CombatController::Update` enters `HandleRestore` or `HandleBuff` -> `CastCombatMagic(apMagicItem, 0)` (`CombatController.cpp:4633`).
- **T2:** `CastCombatMagic` matches `MagicSystem::POTION` (`:4638`), finds `ppotion->IsLoaded() == true`, and invokes `pAttacker->DrinkPotion(ppotion, 0, true)` (`:4643`).
- **T3:** `Actor::DrinkPotion` (`Actor.cpp:12828-12829`) executes `SetCurrentSpell(apPotion); ReleaseCast(0);`. `MagicCaster::ReleaseCast` (`MagicCaster.cpp:852`) calls `Actor::SpellCast(puseSpell, true)` (`Actor.cpp:3987`) -> `CombatController::SpellCast(apSpellCast)` (`CombatController.cpp:5855`).
- **T4:** `CombatController::SpellCast` matches `DROP_ITEM(pRestoreMagic)` or `DROP_ITEM(pChosenBuffMagic)` (`:5871,5875`), invoking `RemoveMagicItem(slot)` (`:4137-4159`), which calls **`delete apMagicItem`** (`:4158`) and unmaps its page under `--guard-heap 1`, then sets `slot = 0`.
- **T5:** `DrinkPotion` returns to `CastCombatMagic:4644`; execution jumps to `:4695`, enters `if (bShowVerboseMessages)`, and line `4699` reads `apMagicItem->pMagicItem->GetFullName()` -> **immediate `0xC0000005` UAF crash**.
- **T0'–T3' (UAF #2 — `pBuffMagic` without `tv`):** NPC with a buff potion/scroll enters `StartBuff(pChosenBuffMagic)` (`:3881`, setting `pBuffMagic = pChosenBuffMagic` and `eCurrentStrategy = BUFF`). Before `HandleBuff` finishes casting (e.g., while standing off or waiting on `MagicTimer`, or after `TakeHit:5757` changes `eCurrentStrategy` without clearing `pBuffMagic`), the actor drinks/casts that same potion/scroll (e.g. via `Actor::DrinkPotion`/`EquipItem`/in-flight scroll `ReleaseCast` -> `CombatController::SpellCast`), freeing `pChosenBuffMagic` while leaving `pBuffMagic` dangling. Saving the game (`SaveGame:1007` -> `SaveCombatMagicItemID:1025`) or re-entering `HandleBuff:7469` -> `CastCombatMagic:4636` dereferences freed `pBuffMagic->pMagicItem` -> **`0xC0000005` UAF**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `CombatController::SpellCast` (`CombatController.cpp:5871-5873,5896-5898`) explicitly guards the `pRestoreMagic`/`pCounterEffectMagic` alias pair (`CombatMagicItem* psave = pRestoreMagic; ... if (pCounterEffectMagic && psave == pCounterEffectMagic && !pRestoreMagic) pCounterEffectMagic = 0;`) but forgot the `pBuffMagic` alias to `pChosen*` slots and forgot `apMagicItem` liveness in `CastCombatMagic:4694,4699`. `pBackupBuffItems` does not alias `pChosenBuffMagic` (`AddMagicItem:6948` moves the displaced `pChosenBuffMagic` into `pBackupBuffItems` and overwrites `pChosenBuffMagic = pmagicItem`; `MonitorBuffs:1760-1764` pops head out of `pBackupBuffItems`).
- **Sink Call-Site Siblings:** `Actor::CastScroll` (`Actor.cpp:1463-1473`) calls `MagicCaster::CastSpell` (`MagicCaster.cpp:291-331`), which starts casting asynchronously (`StartAim`/`StartCast`) rather than calling `ReleaseCast` synchronously, so `CastScroll` does not trigger UAF #1 immediately inside `CastCombatMagic:4699` (only `DrinkPotion` does).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **UAF #1 (`CastCombatMagic:4699`)** requires `CombatController::bShowVerboseMessages == true` (toggled by vanilla console `tv` / `ToggleVerbose`), and only triggers on `case MagicSystem::POTION` (not `CastScroll`, which is async). However, `tv` is a built-in retail console command (same surface as `S-122`), and the synchronous `DrinkPotion` -> `ReleaseCast` -> `SpellCast` -> `delete apMagicItem` -> deref at `:4699` chain is 100% deterministic. Note also that `bLastSpellRestore = apMagicItem == pRestoreMagic;` at `:4694` is silently broken for restore potions even without `tv` (always evaluates `false` because `pRestoreMagic` was just nulled), though `:4694` is a pointer comparison rather than a deref.
- **UAF #2 (`pBuffMagic` alias):** In pure vanilla combat without scripts calling `EquipItem`/`UseItem`, once `StartBuff` sets `pBuffMagic = apItem` (`:3881`), the main path that frees `apItem` is `HandleBuff` -> `CastCombatMagic` (which immediately sets `pBuffMagic = 0` at `:7481` if `bCast` is true). Triggering UAF #2 requires either (a) an already-in-flight scroll cast completing `ReleaseCast` while `pBuffMagic` aliases the same scroll, or (b) `eCurrentStrategy` switching away from `BUFF` (via `TakeHit:5757` / `CheckWantRestore:4096`) leaving `pBuffMagic` stale while the potion/scroll is later consumed by `DrinkPotion`/`CastScroll`/script cast, followed by `SaveGame` (`:1007`) or `HandleBuff`.

---

## EVIDENCE_PACKET: PKT-w81c4cc-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-02`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L03"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-005` (`BUFFER_ARITHMETIC`, `X64_PORT_ABI`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:4614-4629` (`CombatController::CheckDiseaseTransfer`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(No open upstream or fork PR touches `CombatController.cpp`; resolves `RIP-399` GMST/verbose audit for `CombatController.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Stack buffers formatted from plugin-controlled `FULL` names and `GMST` strings must enforce buffer bounds via `snprintf`/`_snprintf_s`. `CombatController::CheckDiseaseTransfer` (`CombatController.cpp:4624-4625`) uses unbounded `sprintf(szBuffer, "%s %s", sContractedDisease.uValue.str, pDiseaseMagic->pMagicItem->GetFullName())` into a fixed 256-byte stack buffer `char szBuffer[0x100]`. Neither `TESFullName::LoadFullNameChunk` nor GMST string loading caps lengths below 256 bytes, so any mod/localization where `strlen(sContractedDisease) + 1 + strlen(diseaseName) + 1 > 256` deterministically smashes the stack (`0xC0000409` `/GS` security cookie fault) during normal melee combat with a diseased creature or NPC.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/MenuGamesettings.cpp:1486
SettingT<GameSettingCollection> sContractedDisease("sContractedDisease", "You have contracted");
```

```cpp
// src/Oblivion/AI/CombatController.cpp:4614-4629
void CombatController::CheckDiseaseTransfer(Actor* apTarget)
{
    if (pDiseaseMagic && apTarget && apTarget->IsPc())
    {
        float ftransferChance = MagicFormulas::CalcDiseaseTransferChance(apTarget->GetActorValue(ActorValue::RESIST_DISEASE));
        int idieRoll = Random() % 100;
        if (!(ftransferChance < idieRoll) && !((MagicTarget*)apTarget)->IsSpellTarget(pDiseaseMagic->pMagicItem)
            && apTarget->AddSpell(dynamic_cast<SpellItem*>(pDiseaseMagic->pMagicItem)) && apTarget->IsPc())
        {
            pPlayer->IncMiscStat(PlayerCharacter::MSL_DISEASES_CONTRACTED, 1);
            char szBuffer[0x100];
            sprintf(szBuffer, "%s %s", sContractedDisease.uValue.str, pDiseaseMagic->pMagicItem->GetFullName());
            Interface::ShowText(szBuffer, 0, 1, 3.0f);
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:6890-6894 (Live melee hit caller)
    if (target->IsDead(false))
        return;
    if (!arrow && GetCombatController())
        GetCombatController()->CheckDiseaseTransfer(target);
```

```cpp
// src/TESShared/TESFullName.cpp:25-44 (Unbounded FULL subrecord load into BSStringT<char>)
void TESFullName::LoadFullNameChunk(TESFullName* apFullName, TESFile* apFile)
{
    CHUNK_ID chunk;
    if (apFile && apFullName && (chunk = apFile->GetTESChunk()) == 'LLUF')
    {
        if (apFile->GetChunkSize())
        {
            char* pMessage = (char*)_alloca(apFile->GetChunkSize());
            apFile->GetChunkData(pMessage, 0);
            apFullName->SetFullName(pMessage);
        }
        else
        {
            delete apFullName->cFullName.m_data;
            apFullName->cFullName.m_data = 0;
            apFullName->cFullName.m_bufLen = 0;
            apFullName->cFullName.m_dataLen = 0;
        }
    }
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Data Source | `TESFullName::LoadFullNameChunk` (`TESFullName.cpp:25-35`) & GMST `sContractedDisease` (`MenuGamesettings.cpp:1486`) | `NO` | Loads `FULL` string up to 64 KB (`UInt16` chunk / `BSStringT<char>`) with no `< 256` byte limit. |
| Caller | `Actor::AttackHandling` (`Actor.cpp:6892-6893`) | `NO` | Calls `GetCombatController()->CheckDiseaseTransfer(target)` on every live melee hit by a combatant. |
| Sink | `CombatController::CheckDiseaseTransfer` (`CombatController.cpp:4624-4625`) | `NO` | Unbounded `sprintf` writes `%s %s` into 256-byte `char szBuffer[0x100]` on stack. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` plugin giving a disease `SpellItem` a 250-byte `FULL` name (or overriding GMST `sContractedDisease` to 250+ bytes) and assigning that disease to a hostile creature (e.g. a rat/wolf/zombie).
- **T1:** Start combat with the diseased creature; `CombatController` constructor calls `BuildMagicLists()` -> `AddMagicItem()` (`CombatController.cpp:6899-6904`), populating `pDiseaseMagic`.
- **T2:** Creature lands a melee hit on the player -> `Actor::AttackHandling` (`Actor.cpp:6893`) invokes `GetCombatController()->CheckDiseaseTransfer(pPlayer)`.
- **T3:** Disease roll succeeds; `CombatController::CheckDiseaseTransfer` (`:4624-4625`) runs `sprintf(szBuffer, "%s %s", ...)` writing `> 256` bytes past `char szBuffer[0x100]`, overwriting the x64 `/GS` stack security cookie and saved return frame -> **`0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash** on function epilogue.

### Block 6: Sibling & Ripple-Surface Inventory
- **RIP-273 / RIP-399 Audit Closure for `CombatController.cpp`:** All 13 `Interface::PrintLine` calls in `CombatController.cpp` (`2004, 2827, 3094, 3212, 4433, 4463, 4699, 5789, 6419, 6799, 6816, 7772, 8433`) were audited verbatim: every one uses only `%s` / `%.20s` with matching `const char*` varargs and zero dropped float varargs or count/type mismatches (line `4699` has the `DrinkPotion` UAF tracked in `PKT-w81c4cc-01`). `Actor.cpp` lines 9001+ remain outside this slice.
- **Horizontal Siblings:** `G-166` (`MagicShaderHitEffect.cpp:290` `char path[260]`), `G-174` (`Main::DisplayDebugText`), `G-188` (`PrintActorInfo`), `S-93` (`InventoryChanges`), and `PKT-w81c4cc-05` (`CombatController::DisplayDebugText` / `DisplayMagicDebugText` `char[200]`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla Oblivion's default `sContractedDisease` ("You have contracted", 19 bytes) plus vanilla disease names (< 30 bytes) stays well under 256 bytes, so triggering requires a mod/localization `.esp` (or OBSE `SetName`) supplying a long disease name or `sContractedDisease` GMST. Consistent with `G-166` (`MagicShaderHitEffect`), `S-93` (`InventoryChanges`), and `S-130`/`G-188`, plugin-controlled `FULL`/GMST strings overflowing fixed stack buffers on normal gameplay paths are confirmed stack-overflow defects.

---

## EVIDENCE_PACKET: PKT-w81c4cc-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-03`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L04"]`
- **Playbook Rule & Axes:** `PB-003`, `PB-012` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:707-713,1605-1688` (`CombatMagicItem::InitLoadGame`, `CombatController::InitCombatMagicItemList`, `CombatController::InitLoadGame`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(No open PR modifies `CombatController.cpp`; exact sibling to `G-168` / `S-3` in `ExtraDataList::InitLoadGame`.)*

### Block 2: Defect Claim & Violated Engine Invariant
During two-phase save-load pointer swizzling (`LoadGame` -> `InitLoadGame`), any container entry or wrapper object whose `FormID` fails to resolve (e.g., after removing a plugin that added a spell, potion, scroll, or disease) must be pruned or nulled so no `CombatMagicItem` with `pMagicItem == nullptr` survives into live combat. `CombatController::InitLoadGame` prunes unresolved `CombatTarget` nodes from `pTargetList` (`:1630-1652`) and guards `pChosenBuffMagic->pMagicItem` at `:1674` and `FindCombatMagicItem` at `:1619`, yet **never prunes** `CombatMagicItem` objects whose `pMagicItem` resolved to `nullptr` inside `pRangeMagicItems`, `pMeleeMagicItems`, `pRestoreMagicItems`, `pBackupBuffItems`, `pChosen*`, or `pDiseaseMagic`. Subsequent combat ticks and saves unconditionally dereference `->pMagicItem->`, causing deterministic `0xC0000005` crashes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/CombatController.cpp:707-713
void CombatMagicItem::InitLoadGame()
{
    if (pEnchantedItem)
        pEnchantedItem->InitLoadGame();
    if (pMagicItem)
        pMagicItem = MagicItem::GetMagicItemByNumericID((UInt32)(uintptr_t)pMagicItem);
}
```

```cpp
// src/TESShared/Magic/MagicItem.cpp:73-86
MagicItem* MagicItem::GetMagicItemByNumericID(UInt32 aiFormID)
{
    TESForm* pform = TESForm::GetFormByNumericID(aiFormID);
    if (pform)
    {
        MagicItemForm* pmagicItemForm = dynamic_cast<MagicItemForm*>(pform);
        MagicItemObject* pmagicItemObject = dynamic_cast<MagicItemObject*>(pform);
        if (pmagicItemForm)
            return pmagicItemForm;
        if (pmagicItemObject)
            return pmagicItemObject;
    }
    return 0;
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:1605-1688
void CombatController::InitCombatMagicItemList(BSSimpleList<CombatMagicItem*>* apList)
{
    for (BSSimpleList<CombatMagicItem*>* node = apList; node && (node->m_pkNext || node->GetItem()); node = node->m_pkNext)
    {
        if (node->GetItem())
            node->m_item->InitLoadGame();
    }
}

CombatMagicItem* CombatController::FindCombatMagicItem(UInt32 formID, BSSimpleList<CombatMagicItem*>* list)
{
    CombatMagicItem* found = 0;
    for (BSSimpleList<CombatMagicItem*>* node = list; node && !node->IsEmpty() && !found; node = node->GetNext())
    {
        CombatMagicItem* item = node->GetItem();
        if (item && node->GetItem()->pMagicItem && node->GetItem()->pMagicItem->GetMagicItemFormID() == formID)
            found = node->GetItem();
    }
    return found;
}

void CombatController::InitLoadGame()
{
    TESPackage::InitLoadGame();
    BSSimpleList<CombatTarget*>* plist = pTargetList;
    BSSimpleList<CombatTarget*>* plastList = 0;
    while (plist && !plist->IsEmpty())
    {
        CombatTarget* ptarget = plist->m_item;
        ptarget->pTargetActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID((UInt32)(uintptr_t)ptarget->pTargetActor));
        if (ptarget->pTargetActor && !ptarget->pTargetActor->GetDisabled() && !ptarget->pTargetActor->GetDelete())
        {
            plastList = plist;
            plist = plist->m_pkNext;
        }
        else
        {
            if (!plastList)
                plist->RemoveHead();
            else
            {
                plastList->Remove(ptarget);
                plist = plastList->m_pkNext;
            }
            delete ptarget;
        }
    }
    if (pTakeCoverTarget)
    {
        UInt32 itakeCoverID = (UInt32)(uintptr_t)pTakeCoverTarget;
        pTakeCoverTarget = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(itakeCoverID));
    }
    eLastCombatState = eCombatState;
    if (pSaveLoadGame->GetCurrentVersion() >= 0x5F)
    {
        InitCombatMagicItemList(pRangeMagicItems);
        InitCombatMagicItemList(pMeleeMagicItems);
        InitCombatMagicItemList(pRestoreMagicItems);
        if (pChosenBuffMagic)
            pChosenBuffMagic->InitLoadGame();
        if (pChosenBoundArmorMagic)
            pChosenBoundArmorMagic->InitLoadGame();
        if (pChosenBoundWeaponMagic)
            pChosenBoundWeaponMagic->InitLoadGame();
        if (pChosenSummoningMagic)
            pChosenSummoningMagic->InitLoadGame();
        if (pDiseaseMagic)
            pDiseaseMagic->InitLoadGame();
        if (pChosenBuffMagic && pChosenBuffMagic->pMagicItem && (UInt32)(uintptr_t)pBuffMagic == pChosenBuffMagic->pMagicItem->GetMagicItemFormID())
            pBuffMagic = pChosenBuffMagic;
        else
            pBuffMagic = 0;
        pMeleeMagic = FindCombatMagicItem((UInt32)(uintptr_t)pMeleeMagic, this->pMeleeMagicItems);
        pRangedMagic = FindCombatMagicItem((UInt32)(uintptr_t)pRangedMagic, this->pRangeMagicItems);
        pRestoreMagic = FindCombatMagicItem((UInt32)(uintptr_t)pRestoreMagic, this->pRestoreMagicItems);
        pCounterEffectMagic = FindCombatMagicItem((UInt32)(uintptr_t)pCounterEffectMagic, this->pRestoreMagicItems);
    }
    if (pSaveLoadGame->GetCurrentVersion() >= 0x66)
        InitCombatMagicItemList(pBackupBuffItems);
    bFirstUpdate = 0;
    bInitializing = 1;
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:1750-1773 & 4515-4533 (Immediate crash sink #1: MonitorBuffs / MonitorBuff)
    if ((SInt32)iCurrentAllyCount <= iAICombatMaxAllySummonCount.uValue.i && !pAttacker->IsSwimming() && MonitorBuff(pChosenSummoningMagic))
        return;
    if (MonitorBuff(pChosenBoundArmorMagic))
        return;
    if (MonitorBuff(pChosenBoundWeaponMagic))
        return;
    if (!pChosenBuffMagic && pBackupBuffItems)
    {
        CombatMagicItem* item = this->pBackupBuffItems->m_item;
        pChosenBuffMagic = item;
        if (item)
            ((MagicItem*)item->pMagicItem)->Preload(0);
        ((BSSimpleList<CombatMagicItem*>*)this->pBackupBuffItems)->RemoveHead();
        BSSimpleList<CombatMagicItem*>* list = (BSSimpleList<CombatMagicItem*>*)this->pBackupBuffItems;
        if (list->IsEmpty())
        {
            delete list;
            this->pBackupBuffItems = 0;
        }
    }
    MonitorBuff(pChosenBuffMagic);
}
...
bool CombatController::MonitorBuff(CombatMagicItem* apCombatMagicItem)
{
    bool bResult = false;
    if (apCombatMagicItem)
    {
        if (((MagicItem*)apCombatMagicItem->pMagicItem)->IsLoaded())
        {
            Actor* pActor = pAttacker;
            if (!pActor->IsSpellTarget(apCombatMagicItem->pMagicItem))
            {
                if (pAttacker->CheckCast((MagicItem*)apCombatMagicItem->pMagicItem, 0, 0, 0))
                {
                    StartBuff(apCombatMagicItem);
                    bResult = true;
                }
            }
        }
    }
    return bResult;
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:3465-3479 (Immediate crash sink #2: ChooseRestorativeSpell)
CombatMagicItem* CombatController::ChooseRestorativeSpell(MagicSystem::EffectID aeEffectID)
{
    CombatMagicItem* presult = 0;
    for (BSSimpleList<CombatMagicItem*>* plist = pRestoreMagicItems; plist && (!plist->IsEmpty()) && !presult;)
    {
        CombatMagicItem* pitem = plist->m_item;
        if (pitem->pMagicItem->HasEffect(aeEffectID, ActorValue::ACTOR_VALUE_COUNT))
            presult = pitem;
        else
            plist = plist->m_pkNext;
    }
    if (presult && presult->pMagicItem && !presult->pMagicItem->IsLoadingOrLoaded())
        presult->pMagicItem->Preload(0);
    return presult;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Load Swizzle | `CombatMagicItem::InitLoadGame` (`CombatController.cpp:707-713`) | `NO` | Sets `pMagicItem = nullptr` when plugin FormID is absent. |
| List/Slot Init | `CombatController::InitCombatMagicItemList` & `InitLoadGame` (`:1605-1612, 1660-1684`) | `NO` | Leaves `CombatMagicItem` nodes with `pMagicItem == nullptr` in all 4 lists and all 5 `pChosen*`/`pDiseaseMagic` slots. |
| Sink #1 | `CombatController::MonitorBuff` (`:4519`) & `MonitorBuffs` (`:1762`) | `NO` | Calls `((MagicItem*)apCombatMagicItem->pMagicItem)->IsLoaded()` / `Preload(0)` on `nullptr`. |
| Sink #2 | `CombatController::ChooseRestorativeSpell` (`:3471`) | `NO` | Calls `pitem->pMagicItem->HasEffect(...)` on `nullptr` (ironically guards `presult->pMagicItem` 5 lines later at `:3476`). |
| Sink #3 | `CombatController::ShouldCastHostile` (`:4320`), `CheckDiseaseTransfer` (`:4621,4625`), `SaveCombatItem` (`:700`), `CombatMagicItem::SaveGame` (`:8448`) | `NO` | Unchecked `->pMagicItem->` virtual/member calls on `nullptr` during combat update or next save. |
| Safe Destructor | `CombatController::~CombatController` (`:3350,3376,3397,3415-3440`) | `YES` | Guards `if (...->pMagicItem)` before `Unload(1)` — does not crash on teardown. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a minimal `.esp` plugin defining a custom buff, restore, offensive, or disease spell/potion and give it to an NPC (e.g., via `addspell` / `additem`).
- **T1:** Initiate combat with that NPC so its `CombatController` populates `pChosenBuffMagic` / `pRestoreMagicItems` / `pRangeMagicItems` / `pDiseaseMagic`, then save the game mid-combat (`save test_missing_esp`).
- **T2:** Deactivate/remove the `.esp` plugin and reload `test_missing_esp`.
- **T3:** `CombatController::InitLoadGame` (`CombatController.cpp:1660-1684`) resolves the removed plugin's FormID via `MagicItem::GetMagicItemByNumericID` -> `nullptr` (`MagicItem.cpp:85`), leaving the `CombatMagicItem` wrapper live with `pMagicItem == nullptr`.
- **T4:** On the next combat frame when `MonitorBuffsTimer` fires (`MonitorBuff:4519`), the NPC checks restore (`ChooseRestorativeSpell:3471`), selects an offensive spell (`ShouldCastHostile:4320`), hits the player (`CheckDiseaseTransfer:4625`), or the player saves again (`SaveCombatItem:700` / `CombatMagicItem::SaveGame:8448`), the null `pMagicItem` is dereferenced -> **deterministic `0xC0000005` crash**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `G-168` (`S-3`, `ExtraDataList::InitLoadGame` omits `RemovePoison()` on unresolved `ExtraPoison`), `S-7` (`MagicProjectile::InitLoadGame` dereferencing null `pSpell`), `S-114` (`TESPackage::IsTargetAnActor` on unresolved `PackageTarget`).
- **Sink Call-Site Siblings:** Within `CombatController.cpp`, `FindCombatMagicItem` (`:1619`), `InitLoadGame:1674`, `~CombatController` (`:3350-3440`), `DisplayMagicDebugText` (`:2089`), and `SaveCombatMagicItemID` (`:1024`) all explicitly check `pMagicItem != nullptr`, whereas `MonitorBuff` (`:4519`), `MonitorBuffs` (`:1762`), `ChooseRestorativeSpell` (`:3471`), `ShouldCastHostile` (`:4320`), `FireInTheHole` (`:4418`), `CheckDiseaseTransfer` (`:4625`), `CastCombatMagic` (`:4636`), `SaveCombatItem` (`:700`), `CombatMagicItem::SaveGame` (`:8448`), and `MagicItemListCompareFn` (`:733-734`) do not.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires saving mid-combat with an actor whose `CombatController` cached a plugin-provided spell/potion/scroll/disease, then removing that plugin and loading the save. `CombatController::InitLoadGame` runs before `CombatController::Update`; `FirstUpdate()` does not rebuild or prune magic lists (`BuildMagicLists()` runs only in the constructor at `:6500`). Thus there is zero intervening cleanup between `InitLoadGame` and the dereference sites.

---

## EVIDENCE_PACKET: PKT-w81c4cc-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-04`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L05"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.h:908`, `src/Oblivion/AI/CombatController.cpp:990,2970-2997,3755`, `src/Oblivion/AI/ProcessLists.cpp:3590-3598` (`CombatController::pTakeCoverTarget` / `CombatController::SaveGame` / `ProcessLists::ReferDestructorNullOut`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(No open PR touches `CombatController.{h,cpp}` or adds `pTakeCoverTarget` scrubbing to `ProcessLists::ReferDestructorNullOut`. Related to `S-108`/`S-126` for the processless-actor `ReferDestructorNullOut` skip, but `pTakeCoverTarget` is never scrubbed even for active `HIGH`-process combatants.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every raw `Actor*` / `TESForm*` pointer stored on an active AI package (`CombatController`) must be scrubbed when the pointee is destroyed (`~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`) or removed from combat (`CombatController::RemoveTarget`). `CombatController::pTakeCoverTarget` (`CombatController.h:908`) stores a raw `Actor*` set by `StartTakeCover` (`:3755`) and is **never scrubbed anywhere** in `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3590-3598`) or `CombatController::RemoveTarget` (`CombatController.cpp:2970-2997`). If the pursuing actor is a dynamic `0xFFxxxxxx` actor (summon / `PlaceAtMe` / leveled spawn) that is destroyed while the combatant is in `TAKE_COVER`, `pTakeCoverTarget` remains a dangling `Actor*` on a live `HIGH`-process combatant and triggers a `0xC0000005` UAF in `CombatController::SaveGame` (`:990`: `pTakeCoverTarget->GetFormID()`). Additionally, `ReferDestructorNullOut` skips `RemoveTarget`/`CheckRemoveAlly` whenever an actor has `!pproc` or `!IsInCombat(true)` (`ProcessLists.cpp:3541,3547,3590`), and dynamic weapon/poison deletions never scrub `pSwitchWeapon` (`:2574,2591`) or `pPoisons` (`:6895,3091`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/CombatController.h:878-880,908,921
    BSSimpleList<MagicItem*>* pPoisons; // A4 owned list of poisons to apply. Name src: OR PDB
    TESObjectWEAP* pSummonableWeapon; // A8. Name src: OR PDB
    TESObjectWEAP* pSwitchWeapon;   // AC. Name src: OR PDB
...
    Actor* pTakeCoverTarget;                  // 12C. Name src: OR PDB
...
    BSSimpleList<Actor*> CurrentAllies;  // 15C allies. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/CombatController.cpp:3750-3760 (Write site: StartTakeCover)
    GetAttacker()->InitiateFlee(GetTarget(), 1, 1, 0, 0);
    FleePackage* pFlee = dynamic_cast<FleePackage*>(pAttacker->GetCurrentPackage());
    if (pFlee)
    {
        pFlee->AddPursuingActor(apPursuer);
        pTakeCoverTarget = apPursuer;
        SetManeuverState(TAKE_COVER);
        CombatTimer* timer = &ManeuverTimer;
        timer->Reset(fTimer, afDuration, -1.0f);
    }
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3590-3598 (Teardown scrub: omits pTakeCoverTarget completely)
            if (pactor->IsInCombat(true))
            {
                CombatController* pcombat = pactor->GetCombatController();
                if (pcombat)
                {
                    pcombat->RemoveTarget((Actor*)apActor);
                    pcombat->CheckRemoveAlly((Actor*)apActor);
                }
            }
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2970-2997 (RemoveTarget: omits pTakeCoverTarget)
void CombatController::RemoveTarget(Actor* apActor)
{
    bool bremoved = false;
    BSSimpleList<CombatTarget*>* plist = pTargetList;
    while (plist && (!plist->IsEmpty()))
    {
        CombatTarget* ptarget = plist->m_item;
        if (ptarget->pTargetActor == apActor)
        {
            plist->Remove(ptarget);
            if (apActor == pPlayer)
                RemovePCTarget();
            delete ptarget;
            bremoved = true;
            break;
        }
        plist = plist->m_pkNext;
    }
    if (this->pPackTarg->GetTargReference() == apActor || pPackLoc->GetLocReference() == apActor)
    {
        PackageTarget* packageTarget = this->pPackTarg;
        TESObjectREFR* ref = GetTarget();
        packageTarget->SetTargReference(ref);
        PackageLocation* packageLocation = this->pPackLoc;
        TESObjectREFR* ref2 = GetTarget();
        packageLocation->SetLocReference(ref2);
    }
    if (bremoved && !pDataHandler->GetClearingData() && !bBeingDeleted)
    {
        LineOfSightTimer.Reset(fTimer, 0.1f, -1.0f);
    }
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2717-2734 (HandleTakeCover: only clears after timer or package end)
void CombatController::HandleTakeCover()
{
    if (eManeuverState != CombatController::TAKE_COVER)
        return;
    BaseProcess* pprocess = pAttacker->GetCurrentAIProcess();
    if (ManeuverTimer.Check(fTimer, 0))
    {
        SetManeuverState(ENGAGE);
        pTakeCoverTarget = 0;
        if (pprocess->GetRunOncePackage() && ((TESPackage*)pprocess->GetRunOncePackage())->GetPackType() != 0xC)
            pprocess->SetRunOncePackage(0);
    }
    else if (pprocess->GetPackageThatIsRunning() == this)
    {
        SetManeuverState(ENGAGE);
        pTakeCoverTarget = 0;
    }
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:988-992 (UAF dereference sink in SaveGame)
    UInt32 itakeCoverID;
    UInt32* pTakeCoverID = &itakeCoverID;
    *pTakeCoverID = pTakeCoverTarget ? pTakeCoverTarget->GetFormID() : 0;
    pSaveLoadGame->SaveNumericID(pTakeCoverID, 4);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer | `CombatController::StartTakeCover` (`CombatController.cpp:3755`) | N/A | Stores raw `pTakeCoverTarget = apPursuer` (also via `ForceTakeCover:3766`) and sets `eManeuverState = TAKE_COVER` with a `FleePackage` run-once package. |
| Teardown Sink | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3590-3598`) | `NO` | Calls `RemoveTarget` and `CheckRemoveAlly` only; never checks or nulls `pcombat->pTakeCoverTarget`. Also skips `!pproc` (`:3541,:3547`) and `!IsInCombat(true)` (`:3590`). |
| Combat Sink | `CombatController::RemoveTarget` (`CombatController.cpp:2970-2997`) | `NO` | Removes `apActor` from `pTargetList` and updates `pPackTarg`/`pPackLoc`, but leaves `pTakeCoverTarget` untouched. |
| Normal Clear | `HandleTakeCover` (`:2725,2732`) & `SetManeuverState` (`:2850`) | `PARTIAL` | Only clears when `ManeuverTimer` expires, `FleePackage` ends, or `SetManeuverState` transitions out of `TAKE_COVER` — does NOT run on pursuer destruction. |
| Deref Sink | `CombatController::SaveGame` (`CombatController.cpp:990`) | `NO` | Reads `pTakeCoverTarget->GetFormID()` from freed `Actor*` during `.ess` serialization. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Launch `Oblivion64.exe --guard-heap 1`. Have an NPC combatant `A` in combat with at least two hostile actors: a persistent target `T` (e.g., the player) and a dynamic `0xFFxxxxxx` summoned creature `S` (e.g., via `Summon Skeleton` or `PlaceAtMe`).
- **T1:** `A` executes `StartTakeCover(S, afDuration, ...)` (`CombatController.cpp:3755`), starting a `FleePackage` run-once package, setting `pTakeCoverTarget = S`, and setting `eManeuverState = TAKE_COVER`.
- **T2:** While `A`'s `FleePackage` is still running (`ManeuverTimer` has not elapsed), `S` expires/is dispelled or purged (`~Actor` -> `~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut(S)`), freeing `S` (page unmapped under `--guard-heap 1`).
- **T3:** `ReferDestructorNullOut` (`ProcessLists.cpp:3595-3596`) removes `S` from `A`'s `pTargetList` and `CurrentAllies` (while `T` keeps `A` in combat and keeps `CombatController` alive), and `FleePackage` clears `S` via `RemoveFleeTarget`, **but neither `ReferDestructorNullOut` nor `RemoveTarget` clears `A->GetCombatController()->pTakeCoverTarget`**.
- **T4:** Save the game (`save test_cover_uaf`) before `ManeuverTimer` expires. `CombatController::SaveGame` (`CombatController.cpp:990`) evaluates `pTakeCoverTarget->GetFormID()` on freed `S` -> **immediate `0xC0000005` UAF crash**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `S-108` (`ExtraPackage::pTarg` / `ExtraFollower`), `S-126` (`Actor::pMyKiller` / `pDialogueItemTarget`), `S-133` (`Actor::pAddMovementBlocked`), `S-135` (`PlayerCharacter::pGrabbedObject`), `S-136` (`pHorseAlpha` / `pLastRiddenHorse`). All reflect missing scrubs in `ProcessLists::ReferDestructorNullOut`.
- **Same-Class Siblings:** `CombatController::pSwitchWeapon` (`CombatController.cpp:2574,2591-2592`) and `CombatController::pPoisons` (`:6895,3091-3095`) hold raw `TESObjectWEAP*` / `MagicItem*` without form-deletion scrubs (reachable if a dynamic `0xFFxxxxxx` cloned form is deleted via `DeleteForm` mid-switch/combat). `pTargetList` and `CurrentAllies` are scrubbed for active `IsInCombat(true)` actors with non-null `pproc`, but share the `S-108`/`S-126` omission when an actor is disabled/processless while holding a `CombatController`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- If `S` was `A`'s *only* target, `RemoveTarget(S)` empties `pTargetList`, and on the next tick `Actor::UpdateCombat` (`Actor.cpp:4458-4459`) calls `StopCombat(0)` which destroys the `CombatController` (provided a tick runs before `save`). Keeping a second target `T` (e.g., the player) in `pTargetList`, or saving on the same frame as `S`'s destruction (or while `FleePackage` is still active), keeps the `CombatController` alive with `pTakeCoverTarget` dangling.
- Also note: `FleePackage` (`ProcessLists.cpp:3588`) removes `S` from the `FleePackage`'s flee target list; if that causes `FleePackage` to finish and return `GetPackageThatIsRunning() == this` on the next AI tick, `HandleTakeCover` (`:2729-2732`) clears `pTakeCoverTarget = 0` on that tick—so the UAF window is either while another flee target keeps `FleePackage` active (`StartTakeCover:3750` passes `GetTarget()`, i.e. `T`, to `InitiateFlee` AND adds `apPursuer` `S`!) or on a save before `HandleTakeCover` runs. Because `StartTakeCover:3750` initiates flee from `GetTarget()` (`T`) and adds `S` as an extra pursuer, destroying `S` does NOT end `FleePackage` while `T` is still alive!

---

## EVIDENCE_PACKET: PKT-w81c4cc-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-05`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L07"]`
- **Playbook Rule & Axes:** `PB-005`, `PB-004` (`X64_PORT_ABI`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:2078-2101,2238-2290,2488-2505` (`CombatController::DisplayDebugText`, `CombatController::DisplayMagicDebugText`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(No open PR touches `CombatController.cpp`; distinct from `G-174`/`S-51` in `Main::DisplayDebugText` and `G-188`/`S-130` in `PrintActorInfo`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Two distinct memory-safety / x64 ABI defects exist in the `sdt 6` + `tdt` combat debug display (`Main.cpp:2311-2313`):
1. **x64 ABI varargs mismatch (`PB-005`) at `CombatController.cpp:2285-2286`:** `MagicItem::GetCannotCastString` returns a 16-byte non-trivial `BSStringT<char>` **by value** (`char* m_data`, `UInt16 m_dataLen`, `UInt16 m_bufLen`, non-trivial `~BSStringT<char>()`). Passing it directly to variadic `sprintf(acText, "Selected Spell: %s Cannot Cast: %s", ..., pPlayer->GetSelectedSpell()->GetCannotCastString(...))` without `.String()` worked by accident on 32-bit x86 (where `m_data` sat at offset 0 on the stack), but on Windows x64 MSVC ABI structs > 8 bytes (and non-trivial structs) are passed via a **hidden pointer to a stack temporary** (`const BSStringT<char>*`). `sprintf` therefore interprets the stack address of the `BSStringT<char>` object itself as `const char*`, printing raw binary address/length bytes from the stack (and scanning past the struct if no NUL byte appears, potentially overflowing `acText[200]`).
2. **Unbounded `sprintf` stack buffer overflows (`PB-004`) into `char acBuffer[200]` and `char acText[200]`:** `DisplayMagicDebugText` (`:2094,:2099`) and `DisplayDebugText` (`:2281,:2285,:2498`) format mod-controlled spell/item/actor names into fixed 200-byte stack buffers without width clamps, deterministically smashing the stack (`0xC0000409`) whenever `sdt 6` + `tdt` is toggled with a `>= 180`-byte spell, item, or target actor name.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/TESShared/BSString.h:88-91,208-211 (Non-trivial 16-byte struct on x64)
    ~BSStringT<char>()
    {
        Set(0, 0);
    }
...
    char* m_data;       // 00. Name src: inferred
    UInt16 m_dataLen;   // 04. Name src: inferred
    UInt16 m_bufLen;    // 06. Name src: inferred
};
```

```cpp
// src/TESShared/Magic/MagicItem.cpp:135-153
BSStringT<char> MagicItem::GetCannotCastString(MagicItem::CannotCastReason aeReason)
{
    switch (aeReason)
    {
    case MagicItem::NOCAST_MAGICKA:
        return BSStringT<char>(sMagicCastInsufficientMagicka.String());
    case MagicItem::NOCAST_SKILLCHECK:
        return BSStringT<char>(sMagicCastInsufficientSkill.String());
    case MagicItem::NOCAST_POWERUSED:
        return BSStringT<char>(sMagicCastPowerUsed.String());
    case MagicItem::NOCAST_SILENCED:
        return BSStringT<char>(sMagicCastSilenced.String());
    case MagicItem::NOCAST_MULTIPLEBOUNDEFFECTS:
        return BSStringT<char>(sMagicCastMultipleBoundEffects.String());
    case MagicItem::NOCAST_RANGEDUNDERWATER:
        return BSStringT<char>(sMagicCastRangedUnderwater.String());
    default:
        return BSStringT<char>(sMagicCastOKText.String());
    }
}
```

```cpp
// src/Oblivion/Misc/Main.cpp:2311-2313 (Live caller via console `sdt 6` + `tdt`)
    case 6:
        CombatController::DisplayDebugText(Main::pDebugTextReference, iLine, &iYLeft, &iYRight);
        break;
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2078-2101
void CombatController::DisplayMagicDebugText(CombatMagicItem* apItem, char* apLabel, bool abLeft, SInt32 aiLineHeight, SInt32* apY)
{
    SInt32 iY = *apY;
    char acBuffer[200];
    SInt32 iX;
    if (abLeft)
        iX = 10;
    else
        iX = 0x500 - iDebugTextLeftRightOffset.uValue.i;
    float fX = (float)iX;
    SInt32 iColor = abLeft ? 1 : 3;
    if (apItem && apItem->pMagicItem)
    {
        if (apItem->pEnchantedItem)
        {
            const char* pcType = MagicSystem::GetMagicTypeName((MagicSystem::SpellType)apItem->pMagicItem->GetSpellType());
            sprintf(acBuffer, "%s Magic: %s (%s)", apLabel, apItem->pEnchantedItem->GetFullName(), pcType);
        }
        else
        {
            const char* pcType = MagicSystem::GetMagicTypeName((MagicSystem::SpellType)apItem->pMagicItem->GetSpellType());
            sprintf(acBuffer, "%s Magic: %s (%s)", apLabel, apItem->pMagicItem->GetFullName(), pcType);
        }
        Interface::Print(acBuffer, fX, (float)iY, iColor, (UInt32)-1);
        iY += aiLineHeight;
    }
    *apY = iY;
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2238-2291 & 2488-2504
void CombatController::DisplayDebugText(TESObjectREFR* apRef, SInt32 aiLineHeight, SInt32* apYLeft, SInt32* apYRight)
{
    SInt32 iY = *apYLeft;
    SInt32 iYRight = *apYRight;
    char acText[200];
...
        MagicItem::CannotCastReason uiReason = MagicItem::NOCAST_OK;
        if (pPlayer->GetSelectedSpell())
        {
            if (pPlayer->CheckCast((MagicItem*)pPlayer->GetSelectedSpell(), 0, &uiReason, false))
            {
                const char* pName = pPlayer->GetSelectedSpell()->GetFullName();
                sprintf(acText, "Selected Spell: %s (can cast)", pName);
            }
            else
            {
                sprintf(acText, "Selected Spell: %s Cannot Cast: %s", pPlayer->GetSelectedSpell()->GetFullName(),
                    pPlayer->GetSelectedSpell()->GetCannotCastString((MagicItem::CannotCastReason)uiReason));
            }
            Interface::Print(acText, (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
            iY += aiLineHeight;
        }
...
        if (pController->pTargetList->CountItems() >= 1)
        {
            Interface::Print("Current Targets", (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
            iY += aiLineHeight;
            for (BSSimpleList<CombatTarget*>* pTarget = pController->pTargetList; pTarget; pTarget = pTarget->m_pkNext)
            {
                if (pTarget->IsEmpty())
                    break;
                if (pTarget->m_item && pTarget->m_item->pTargetActor)
                {
                    sprintf(acText, "%s: %d", pTarget->m_item->pTargetActor->GetFullName(), pTarget->m_item->GetPriority());
                    Interface::Print(acText, (float)iDebugTextLeftRightOffset.uValue.i, (float)iY, 1, -1);
                    iY += aiLineHeight;
                }
            }
        }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Entry | `Main::DisplayDebugText` (`Main.cpp:2311-2313`) | N/A | Dispatched every frame when console `sdt 6` + `tdt` is enabled. |
| Sink #1 (x64 ABI + Overflow) | `CombatController::DisplayDebugText` (`CombatController.cpp:2285-2286`) | `NO` | Passes 16-byte non-trivial `BSStringT<char>` by value to `sprintf("%s")` into `char acText[200]`. |
| Sink #2 (Overflow) | `CombatController::DisplayDebugText` (`:2281,2498`) | `NO` | Unbounded `sprintf` of spell full name / target actor full name into `char acText[200]`. |
| Sink #3 (Overflow) | `CombatController::DisplayMagicDebugText` (`:2094,2099`, called from `DisplayAttackerDebugText:8007-8037`) | `NO` | Unbounded `sprintf` of enchanted item / spell name into `char acBuffer[200]`. |
| Safe Sibling Contrast | `Actor.cpp:4387` & `MagicCaster.cpp:840-842` | `YES` | Properly call `.String()` on the `BSStringT<char>` returned by `GetCannotCastString`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (x64 ABI corruption — zero mods required, any save):** Select any spell the player lacks magicka/skill to cast (or drain magicka via `player.setav magicka 0`), ensure debug reference is player (`prid 14`), then run console `sdt 6` followed by `tdt`.
- **T1:** `Main::DisplayDebugText` (`Main.cpp:2312`) invokes `CombatController::DisplayDebugText(pPlayer, ...)`. `pPlayer->CheckCast(...)` returns `false`, entering `CombatController.cpp:2285-2286`.
- **T2:** MSVC x64 passes `&temp_BSStringT` (pointer to the 16-byte stack object, not `temp.m_data`) as `%s` to `sprintf`, corrupting the printed string with raw stack/pointer bytes (and reading out of `temp_BSStringT` if no NUL byte is encountered).
- **T0'–T2' (Stack smash `0xC0000409` — zero `.esp` needed for actor name via `SetActorFullName`):** Set a combat target's name to 210 characters (via `SetActorFullName` or a modded spell name >= 180 chars), select the combatant in console (`prid <npc>`), and run `sdt 6` + `tdt`. `CombatController.cpp:2498` (or `:2281` / `:2094` / `:2099`) writes `> 200` bytes into `char acText[200]` / `acBuffer[200]` -> **deterministic `0xC0000409` `/GS` stack buffer overrun crash** (identical trigger pattern to confirmed `G-174` and `G-188`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `G-174` (`S-51`, `Main::DisplayDebugText` `char acText[200]` confirmed `0xC0000409` via `sdt 0`+`tdt`), `G-188` (`S-130`, `PrintActorInfo` `char acBuffer[200]` confirmed `0xC0000409` via `sdt 9`+`tdt` + `SetActorFullName`), `S-72` (`TESSaveLoadGame::DisplayDebugText`).
- **Sink Call-Site Siblings:** All other `GetCannotCastString` callers in `var/audit_tree` (`Actor.cpp:4387`, `MagicCaster.cpp:840`, `MagicPopupMenu.cpp:372`) call `.String()` and do NOT have the x64 varargs ABI bug. `CombatController::DisplayDebugText:2528` uses `%.20s` for ally names and is bounded.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires the `sdt 6` + `tdt` console commands, exactly like confirmed `G-174` (`sdt 0`+`tdt`) and `G-188` (`sdt 9`+`tdt`).
- For the `BSStringT<char>` varargs bug at `:2285-2286`, note that on x64 Windows a canonical user-mode pointer has upper zero bytes (`0x00007FF...` or `0x000002...`), so `sprintf` usually stops after 5–6 garbage bytes of `m_data` rather than crashing by itself — making `:2285-2286` a deterministic x64 ABI display/stack-info-leak corruption bug, while `:2281`, `:2285` (long spell name), `:2498` (long target name via `SetActorFullName`), and `:2094,:2099` (`DisplayMagicDebugText`) are deterministic `0xC0000409` stack smash crashes.

---

## EVIDENCE_PACKET: PKT-w81c4cc-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4cc-06`
- **Merged Stage-1 Leads:** `["w8_1c4_cc-L09"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/CombatController.cpp:5059-5152` (`CombatController::RecalculateTargetPriority`) & `src/Oblivion/AI/Actor.cpp:5352-5362` (`Actor::StartCombat`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(No open upstream or fork PR fixes `RecalculateTargetPriority` or `Actor::StartCombat:5359-5360`; distinct from all `G-*` and `S-*`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`CombatController::RecalculateTargetPriority` searches `pTargetList` for `apActor` (`:5061-5069`), leaving `ptarg == nullptr` whenever `apActor` is not present. While the same-process-level branch explicitly guards `if (ptarg && !ptarg->bHighPriority)` (`:5079`), both `else` branches (`:5143` when process levels differ, and `:5148` when `apActor->GetCurrentAIProcess() == nullptr`) unconditionally dereference `ptarg->SetPriority(...)`. Contrary to an `FP-004` assumption, `Actor::StartCombat` (`Actor.cpp:5359-5360`) calls `AddTarget(apTarget, ...)` immediately followed by `RecalculateTargetPriority(apTarget)` without verifying that `AddTarget` actually inserted `apTarget`. Whenever `AddTarget` (`CombatController.cpp:7597-7615`) returns early (e.g., `pAttacker` has `Speed == 0` and `apTarget` is beyond reach, or `apTarget` is commanded by `pAttacker`), and `apTarget` has `pCurrentProcess == nullptr` (disabled) or a different process level (`MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW`), `RecalculateTargetPriority` deterministically crashes with a `0xC0000005` null pointer dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/Actor.cpp:5352-5362 (Reachable caller: StartCombat)
    else if (GetCombatController())
    {
        if (!apTarget)
            return;
        if (GetCombatController()->GetTarget() != apTarget)
        {
            fTargetPriorityTimer = 5.0f;
            GetCombatController()->AddTarget(apTarget, icombatLevel, bhighPriority, 0, 0);
            GetCombatController()->RecalculateTargetPriority(apTarget);
        }
    }
```

```cpp
// src/Oblivion/AI/CombatController.cpp:7597-7616 (AddTarget early returns leaving apTarget absent from pTargetList)
void CombatController::AddTarget(Actor* apTarget, SInt32 iPriority, bool abHighPriority, float afDamageDone, float afDamageTaken)
{
    if (!apTarget)
        return;
    Actor* pActor = pAttacker;
    if (apTarget == pActor)
        return;
    BaseProcess* pProcess = apTarget->GetCurrentAIProcess();
    if (pProcess && pProcess->GetCommandingActor() == pActor)
        return;
    if (!pAttacker->GetActorValue(ActorValue::SPEED))
    {
        float ffudge = pAttacker->GetReach() * 0.25;
        float fdistance = pAttacker->GetDistanceFromReference(apTarget, false);
        if (fdistance > pAttacker->GetReach() + ffudge)
            return;
    }
    if (IsActoraCombatTarget(apTarget))
        return;
```

```cpp
// src/Oblivion/AI/CombatController.cpp:2208-2211 (1-arg wrapper)
void CombatController::RecalculateTargetPriority(Actor* apActor)
{
    RecalculateTargetPriority(apActor, apActor == GetTarget() ? !CanReachTarget() : true, 1);
}
```

```cpp
// src/Oblivion/AI/CombatController.cpp:5059-5152 (Null deref at :5143 and :5148)
void CombatController::RecalculateTargetPriority(Actor* apActor, bool abCantReachTarget, bool abSort)
{
    CombatTarget* ptarg = 0;
    for (BSSimpleList<CombatTarget*>* pNode = pTargetList; pNode; pNode = pNode->m_pkNext)
    {
        if (pNode->IsEmpty())
            break;
        ptarg = pNode->m_item;
        if (ptarg->pTargetActor == apActor)
            break;
        ptarg = 0;
    }
    BaseProcess* pAttackerProcess = 0;
    BaseProcess* pTargetProcess = apActor->GetCurrentAIProcess();
    if (pTargetProcess)
    {
    pAttackerProcess = pAttacker->GetCurrentAIProcess();
    if (pTargetProcess->GetProcessLevel() == pAttackerProcess->GetProcessLevel())
    {
        bool bcanmove = true;
        if (!apActor->GetActorValue(ActorValue::SPEED))
            bcanmove = false;
        float fdistance = 0.0f;
        if (ptarg && !ptarg->bHighPriority)
        {
            switch (eCurrentStrategy)
            {
            case CombatController::HANDTOHAND:
            case CombatController::MELEE_WEAPON:
            case CombatController::MELEE_MAGIC:
                if (apActor == GetTarget())
                    fdistance = 100.0f;
                else
                    fdistance = pAttacker->GetDistanceFromReference(apActor, 0);
                break;
            case CombatController::RANGED_WEAPON:
            case CombatController::RANGED_MAGIC:
                if (pAttacker->LineOfSight(0, apActor, 1, 0, 0))
                    fdistance = pAttacker->GetDistanceFromReference(apActor, 0);
                else
                    fdistance = pAttacker->GetDistanceFromReference(apActor, 0) + 150.0f;
                break;
            }
            if (!bcanmove && fdistance > GetCurrentAttackReach())
            {
                ptarg->SetPriority(-1);
            }
            else
            {
                float fpriority = CombatFormulas::GetInitialTargetValue(apActor->GetBaseActorFloatValue(ActorValue::HEALTH), (float)apActor->GetActorValue(ActorValue::HEALTH),
                    (float)(SInt32)pAttacker->GetActorBase(0)->GetHealth(), ptarg->fDamageDone, fdistance);
                ptarg->iPriority = (SInt32)fpriority;
                if ((UInt8)abCantReachTarget)
                {
                    ptarg->bHighPriority = 0;
                    SInt32 iPriority = ptarg->GetPriority();
                    ptarg->SetPriority((SInt32)(iPriority * *fAICombatTargetUnreachablePriorityMult.GetFloatPtr()));
                }
            }
            if (GetTarget() == apActor)
            {
                BSSimpleList<TESObjectREFR*>* ptestlist = g_processManager.IsActorTargetingREFinPackage(apActor, PTYPE_COMBAT, 1);
                if (ptestlist)
                {
                    SInt32 iCount = ptestlist->CountItems();
                    ptestlist->RemoveAll();
                    delete ptestlist;
                    if (iCount > 2)
                    {
                        BSSimpleList<CombatTarget*>* pTargets = pTargetList;
                        if (((BSSimpleList<CombatTarget*>*)pTargets)->CountItems() > 1)
                        {
                            CombatTarget* pSecond = pTargets->m_pkNext->m_item;
                            SInt32 iSecond = pSecond->GetPriority();
                            if ((float)iSecond != -1.0f)
                                pSecond->iPriority += iCombatCurrentTargetBonus.uValue.i;
                        }
                    }
                }
            }
        }
    }
    else
    {
        ptarg->SetPriority((SInt32)ptarg->GetPriority() / 2);
    }
    }
    else
    {
        ptarg->SetPriority(0);
    }
    if ((UInt8)abSort)
        SortTargetPriorities();
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller #1 (Unsafe) | `Actor::StartCombat` (`Actor.cpp:5359-5360`) | `NO` | Calls `AddTarget` (which can early-return without inserting) then unconditionally calls `RecalculateTargetPriority(apTarget)`. |
| Caller #2 (Safe) | `CombatController::CalculateTargetPriorities` (`CombatController.cpp:3803`) | `YES` | Walks `pTargetList` when `apActor == 0` (note: sole external call `Actor.cpp:4486` passes `(Actor*)iprocess` where `iprocess == 0`). |
| Caller #3 (Safe) | `CombatController::TakeHit` (`CombatController.cpp:5681`) | `YES` | Guarded by `else` of `if (!IsActoraCombatTarget(apAttacker))`. |
| Sink | `CombatController::RecalculateTargetPriority` (`CombatController.cpp:5143,5148`) | `NO` | Unchecked `ptarg->SetPriority(...)` on `nullptr` when `pTargetProcess == nullptr` (`:5148`) or process levels differ (`:5143`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Launch `Oblivion64.exe` from any save with a nearby NPC `A` (in `HIGH` process) and any distant/different-cell or disabled NPC `B` (e.g., an NPC in another cell in `LOW`/`MIDDLE_HIGH` process, or a nearby NPC disabled via `disable` so `pCurrentProcess == nullptr`).
- **T1:** Put `A` into combat with the player (`<A>.startcombat player`) so `A->GetCombatController()` is created with `GetTarget() == pPlayer`.
- **T2:** Reduce `A`'s Speed to `0` (`<A>.setav speed 0`, or via vanilla Damage/Drain Speed spell/poison in gameplay).
- **T3:** Issue `<A>.startcombat <B>` (or trigger AI alarm/script `StartCombat` against distant/disabled actor `B`).
- **T4:** `Actor::StartCombat` (`Actor.cpp:5352-5360`) sees `GetCombatController() != nullptr` and `GetTarget() != B`, calls `AddTarget(B, ...)` (`CombatController.cpp:7607-7613`), which sees `!pAttacker->GetActorValue(ActorValue::SPEED)` and `fdistance > reach + fudge`, returning early WITHOUT inserting `B` into `pTargetList`.
- **T5:** `Actor.cpp:5360` immediately calls `RecalculateTargetPriority(B)` (`CombatController.cpp:5059`). Loop `:5062-5069` leaves `ptarg == nullptr`. Because `B` has `pTargetProcess == nullptr` (`:5148`) or a different process level from `A` (`:5143`), `ptarg->SetPriority(...)` dereferences `nullptr` (`0x0`) -> **deterministic `0xC0000005` crash**.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `CombatController::StartCombat` (`Actor.cpp:5359-5360`) is the only caller of `RecalculateTargetPriority(Actor*)`. A secondary `AddTarget` early-return trigger (`CombatController.cpp:7605`: `pProcess->GetCommandingActor() == pActor`) also hits `:5143` if a combatant's commanded/summoned actor is in `MIDDLE_HIGH`/`LOW` process when `StartCombat` is called against it.
- **Sink Call-Site Siblings:** Notice `CombatController::CalculateTargetPriorities` (`CombatController.cpp:3798`) dereferences `GetCombatTarget(GetTarget())->bHighPriority`, which is safe because `GetTarget()` returns `pTargetList->m_item->pTargetActor` and is checked non-null at `:3795` when `apActor == 0`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Verify in `Actor::StartCombat` (lines prior to `Actor.cpp:5352`, not included above) whether `StartCombat` early-returns on `apTarget->GetDisabled()` or `apTarget->GetCurrentAIProcess() == nullptr` before reaching line `5352`. Even if `StartCombat` rejects disabled actors (blocking `:5148`), a live, enabled actor `B` in `MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW` process (e.g., an exterior/adjacent-cell NPC) passes enabled/alive checks and has `pTargetProcess != nullptr` with `pTargetProcess->GetProcessLevel() != pAttackerProcess->GetProcessLevel()`, hitting **`ptarg->SetPriority((SInt32)ptarg->GetPriority() / 2)` at line `5143`**. Stage-3 should note checking `Actor::StartCombat` prologue guards during Stage-4 repro verification.