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
