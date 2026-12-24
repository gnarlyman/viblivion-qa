# Bounce slices for PKT-w81c5bl-05


=== src/Oblivion/AI/LowProcess.cpp:3310-3412 ===
3310: // Applies a number of simulated attacks to the package target.
3311: // Name & args src: OR PDB.
3312: // FUNCTION PC1.2.1 0x006485B0 XB1.2.1 0x823F01E0 PC1.2 0x006481D0 PC1.1 0x006364A0 PC1.0 0x006366F0 XB1.0 ?.
3313: void LowProcess::PerformOneRoundofCombat(Actor* apAttacker, SInt32 iaRounds)
3314: {
3315:     Actor* ptarget = dynamic_cast<Actor*>(apAttacker->GetCurrentPackageTarget());
3316:     if (!ptarget || ptarget->IsDead(false))
3317:     {
3318:         apAttacker->EndInterruptPackage();
3319:         return;
3320:     }
3321:     if (ptarget == pPlayer)
3322:         return;
3323:     double armorSkill = ptarget->GetActorValue(ActorValue::RESIST_NORMAL_WEAPONS);
3324:     float farmorpotential = (float)(ptarget->GetArmorRating() / 100.0f * armorSkill);
3325:     double luck = ptarget->GetActorValue(ActorValue::WILLPOWER) * 0.005;
3326:     float fmagicresistance = (float)(ptarget->GetActorValue(ActorValue::RESIST_MAGIC) + luck);
3327:     float fweapondamage = 0.0f;
3328:     if (!apAttacker->GetCurrentAIProcess()->GetCurrentWeapon(true))
3329:     {
3330:         float ffatiguedamage = 0.0f;
3331:         CombatFormulas::CalcHandToHandDamage(apAttacker->GetActorValue((ActorValue::Index)ActorValue::HANDTOHAND), apAttacker->GetActorValue(ActorValue::LUCK), apAttacker->GetActorValue(ActorValue::STRENGTH),
3332:                                              apAttacker->GetFatiguePercentage(), 1, fweapondamage, ffatiguedamage);
3333:     }
3334:     else
3335:     {
3336:         ItemChange* puseWeapon = apAttacker->GetCurrentAIProcess()->GetCurrentWeapon(true);
3337:         TESObjectWEAP* pweapon = puseWeapon ? dynamic_cast<TESObjectWEAP*>((TESBoundObject*)puseWeapon->GetContainerObject()) : 0;
3338:         if (pweapon)
3339:         {
3340:             fweapondamage = apAttacker->GetCurrentAIProcess()->GetWeaponScore();
3341:             if (fweapondamage <= 0.0f)
3342:             {
3343:                 fweapondamage = CombatController::CalcWeaponScore(apAttacker, apAttacker->GetCurrentAIProcess()->GetCurrentWeapon(true));
3344:                 apAttacker->GetCurrentAIProcess()->SetWeaponScore(fweapondamage);
3345:             }
3346:         }
3347:     }
3348:     float fweaponpotential = fweapondamage / 100.0f;
3349:     BSSimpleList<SpellItem*>* pspellhead = apAttacker->FindSpells(true);
3350:     float fSpellpotential = 0.0f;
3351:     float afScore = 0.0f;
3352:     CombatMagicItem* pMeleeMagic = 0;
3353:     CombatMagicItem* pRangedMagic = 0;
3354:     if (pspellhead)
3355:     {
3356:         BSSimpleList<SpellItem*>* pspelllist = pspellhead;
3357:         while (pspelllist && pspelllist->m_item)
3358:         {
3359:             SpellItem* spell = pspelllist->m_item;
3360:             pspelllist = pspelllist->m_pkNext;
3361:             EffectItem* peffectitem = spell->GetCostliestEffect((MagicSystem::Range)3, false);
3362:             if (peffectitem->GetRange() == MagicSystem::TARGET)
3363:             {
3364:                 if (GetAIMagicSpellScore(apAttacker->GetSpellCost(spell)) > 0.0f)
3365:                 {
3366:                     if (!pRangedMagic)
3367:                         pRangedMagic = new CombatMagicItem(spell, 0);
3368:                     else
3369:                         pRangedMagic->pMagicItem = spell;
3370:                 }
3371:             }
3372:             else if (peffectitem->GetRange() == MagicSystem::TOUCH)
3373:             {
3374:                 if (GetAIMagicSpellScore(apAttacker->GetSpellCost(spell)) > 0.0f)
3375:                 {
3376:                     if (!pMeleeMagic)
3377:                         pMeleeMagic = new CombatMagicItem(spell, 0);
3378:                     else
3379:                         pMeleeMagic->pMagicItem = spell;
3380:                 }
3381:             }
3382:         }
3383:     }
3384:     for (; iaRounds; --iaRounds)
3385:     {
3386:         if (!apAttacker->IsInCombat(true))
3387:             return;
3388:         CombatMagicItem* chosen = pMeleeMagic;
3389:         if (chosen || (chosen = pRangedMagic) != 0)
3390:             fSpellpotential = (float)(apAttacker->GetActorValue(chosen->pMagicItem->GetAssociatedSkill()) * 0.0f / 100.0f);
3391:         ptarget->GameModActorValue(ActorValue::HEALTH, (fweaponpotential -= farmorpotential) > (fSpellpotential -= fmagicresistance) ? (float)(fweapondamage * -1.0) : (float)(afScore
3392:  * -1.0), apAttacker);
3393:         if (ptarget->IsDead(false))
3394:             apAttacker->EndInterruptPackage();
3395:     }
3396:     if (pspellhead)
3397:     {
3398:         pspellhead->RemoveAll();
3399:         delete pspellhead;
3400:     }
3401: }
3402: 
3403: // GLOBAL PC1.2.1 0x00B36AA0 XB1.2.1 ? PC1.2 0x00B36AA0 PC1.1 0x00AF5C98 PC1.0 0x00ADD098 XB1.0 ?. Name src: OR PDB
3404: extern SettingT<GameSettingCollection> fAIEscortWaitDistanceInterior;
3405: // GLOBAL PC1.2.1 0x00B36A98 XB1.2.1 ? PC1.2 0x00B36A98 PC1.1 0x00AF5BE8 PC1.0 0x00ADCDD0 XB1.0 ?. Name src: OR PDB
3406: extern SettingT<GameSettingCollection> fAIEscortWaitDistanceExterior;
3407: 
3408: // Name src: Gamebryo 1.2.2.6. Args src: OR PDB.
3409: // FUNCTION PC1.2.1 0x006497F0 XB1.2.1 0x823E8C38 PC1.2 0x00649410 PC1.1 0x00633B30 PC1.0 0x00633D80 XB1.0 ?.
3410: void LowProcess::Update(MobileObject* apRef)
3411: {
3412:     char string[300];

=== src/TESShared/TESObjectREFR.cpp:6054 ===
6054: void TESObjectREFR::Disable()
6055: {
6056:     if (GetDisabled())
6057:         return;
6058:     CleanUpTraps();
6059:     SetAltered(true);
6060:     AddChange(CHANGE_REFR_DISABLE_STATE);
6061:     SetDisabled(true);
6062:     if (IsMobileObject() && ((MobileObject*)this)->GetCurrentAIProcess())
6063:     {
6064:         if (IsActor())
6065:         {
6066: #if OBLIVION_VERSION >= OBLIVION_1_1_425
6067:             if (this == pPlayer->pLastRiddenHorse)
6068:                 pPlayer->pLastRiddenHorse = 0;
6069: #endif
6070:             ((Actor*)this)->DispelPermanentMagic();
6071:             ((Actor*)this)->MagicTarget::Dispel();
6072:             if (ArrowProjectile::GetArrowCount() > 0)
6073:                 ArrowProjectile::DeleteAttachedArrows(this, true);
6074:         }
6075:         g_processManager.RemoveReference((MobileObject*)this, ((MobileObject*)this)->GetCurrentProccesType());
6076:         BaseProcess* pProcess = ((MobileObject*)this)->GetCurrentAIProcess();
6077:         if (((MobileObject*)this)->GetCurrentAIProcess() && pProcess->pCurrentPackage && pProcess->pCurrentPackage->IsInterruptPackage() && IsActor())
6078:             ((Actor*)this)->EndInterruptPackage();
6079:         pProcess = ((MobileObject*)this)->GetCurrentAIProcess();
6080:         if (((MobileObject*)this)->GetCurrentAIProcess())
6081:         {
6082:             if (pProcess->GetCurrentFurniture())
6083:             {
6084:                 BaseProcess* pFurnitureProcess = ((MobileObject*)this)->GetCurrentAIProcess();
6085:                 ((TESObjectREFR*)pFurnitureProcess->GetCurrentFurniture())->SetMarkerUsed(pFurnitureProcess->GetCurrentFurnitureIndex(), false);
6086:             }
6087:             if (((MobileObject*)this)->GetCurrentAIProcess())
6088:                 delete ((MobileObject*)this)->GetCurrentAIProcess();
6089:             ((MobileObject*)this)->pCurrentProcess = 0;
6090:         }
6091:     }
6092:     Set3D(0);
6093:     pPlayer->CheckForQuestTargetUpdate(this);
6094:     BSSimpleList<TESObjectREFR*>* plist = GetEnableStateChildList();
6095:     while (plist && !plist->IsEmpty())
6096:     {
6097:         TESObjectREFR* pchild = plist->m_item;
6098:         if (pchild->GetEnableStateInverse())
6099:             pchild->Enable();
6100:         else
6101:             pchild->Disable();
6102:         plist = plist->m_pkNext;
6103:     }
6104:     BSSimpleList<TESObjectREFR*>* pdroplist = m_Extra.GetDroppedItemList();
6105:     while (pdroplist && !pdroplist->IsEmpty())
6106:     {
6107:         TESObjectREFR* pdropref = pdroplist->m_item;
6108:         pdropref->m_Extra.SetItemDropper(0);
6109:         pdropref->SetDelete(true);
6110:         pdropref->SetAltered(true);
6111:         pdropref->Set3D(0);
6112:         pdroplist->RemoveHead();
6113:     }
6114:     AttachSound(false);
6115: }

=== src/Oblivion/AI/LowProcess.cpp:1722 ===
1722: void LowProcess::SetTargetForPackage(Actor* apActor)
1723: {
1724:     PackageTarget* ptarget = pCurrentPackage->GetPackageTarget();
1725:     if (!pCurrentPackage->GetPackageTarget())
1726:         return;
1727:     if (!ptarget->GetTargType())
1728:     {
1729:         if (!ptarget->GetTargReference())
1730:         {
1731:             SetTarget(0);
1732:             return;
1733:         }
1734:         if (ptarget->GetTargReference()->IsDead(true))
1735:         {
1736:             this->pCurrentPackage->SetNeverRun(pTarget, true);
1737:             return;
1738:         }
1739:         SInt32 etype = (SInt8)pCurrentPackage->GetPackType();
1740:         if (etype > 0 && (etype <= 2 || etype == 7) && pCurrentPackage->IsTargetAnActor())
1741:             pCurrentPackage->SetEscortTargetForPackage(apActor);
1742:         else
1743:             SetTarget(ptarget->GetTargReference());
1744:         if (pTarget && pTarget->GetDelete() && !pTarget->IsActor())
1745:         {
1746:             if ((pTarget->GetExtra()))
1747:                 SetTarget((pTarget->GetExtra())->GetReferencePointer());
1748:         }
1749:         return;
1750:     }
1751:     if (!pCurrentPackage->GetMustComplete())
1752:         return;
1753:     if (ObjectList.IsEmpty())
1754:     {
1755:         SInt32 etype = (SInt8)pCurrentPackage->GetPackType();
1756:         if (etype > 0 && (etype <= 2 || etype == 7) && pCurrentPackage->IsTargetAnActor())
1757:             pCurrentPackage->SetEscortTargetForPackage(apActor);
1758:         else
1759:         {
1760:             TESObjectCELL* pCell = apActor->GetParentCell();
1761:             NiPoint3 pointB = apActor->GetLocationOnReference();
1762:             PackageTarget* ppackageTarget = pCurrentPackage->GetPackageTarget();
1763:             UInt32 targetType = ppackageTarget->GetTargType();
1764:             if (targetType == 1)
1765:             {
1766:                 pObjecttoAquire = (TESBoundObject*)ppackageTarget->GetTargObject();
1767:                 eFormType = POTYPE_NONE;
1768:             }
1769:             else if (targetType == 2)
1770:             {
1771:                 pObjecttoAquire = 0;
1772:                 eFormType = ppackageTarget->GetTargObjectType();
1773:             }
1774:             pDataHandler->EnumReferencesCloseToPoint(pCell, pointB, fAIAcquireObjectDistance.uValue.f, apActor->GetLocationOnReference(), fAIAcquireObjectDistance.uValue.f, EvaluateReferenceforAquire, (intptr_t)apActor);
1775:             eFormType = POTYPE_NONE;
1776:             pObjecttoAquire = 0;
1777:             EvaluateOrderAquireList(apActor);
1778:             ppackageTarget = pCurrentPackage->GetPackageTarget();
1779:             if (ppackageTarget && ppackageTarget->GetTargType())
1780:                 iNumberItemsActivate = ppackageTarget->GetTargValue();
1781:         }
1782:     }
1783:     BSSimpleList<ObjectstoAquire*>* list = &ObjectList;
1784:     if (!list->IsEmpty())
1785:     {
1786:         ObjectstoAquire* entry = (ObjectstoAquire*)list->m_item;
1787:         pAquireObject = (ObjectstoAquire*)entry;
1788:         if (entry->eType == 2)
1789:         {
1790:             if (entry->pRef->IsActor())
1791:                 SetTarget(((ObjectstoAquire*)pAquireObject)->pRef);
1792:             else
1793:             {
1794:                 TESNPC* pnpc = dynamic_cast<TESNPC*>(((ObjectstoAquire*)pAquireObject)->pRef->GetOwner());
1795:                 if (pnpc)
1796:                     SetTarget(g_processManager.GetActorRefInHigh((TESNPC*)pnpc));
1797:             }
1798:         }
1799:         else
1800:             SetTarget(entry->pRef);
1801:         list->Remove((ObjectstoAquire*)pAquireObject);
