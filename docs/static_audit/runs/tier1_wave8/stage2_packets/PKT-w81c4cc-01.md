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
