# Bounce slices for PKT-w81c4hpb-01


=== src/Oblivion/AI/Character.cpp:1606-1705 ===
1606: void Character::EndDialogue()
1607: {
1608:     if (!pCurrentProcess || pSaveLoadGame->GetLoading())
1609:         return;
1610:     TESPackage* package = this->pCurrentProcess->pCurrentPackage;
1611:     if (!package || package->GetPackType() != 0x12)
1612:     {
1613:         TESObjectREFR* pdialogHeadTarget = pCurrentProcess->GetCurrentHeadTrackTarget(BaseProcess::HEAD_TRACK_TYPE_DIALOG);
1614:         pCurrentProcess->ClearDialogHeadTrackTarget();
1615:         pCurrentProcess->SetDefaultHeadTrackTarget(pdialogHeadTarget);
1616:         fUpdateTargetTimer = 1.0f;
1617:         return;
1618:     }
1619:     DialoguePackage* pdpack = dynamic_cast<DialoguePackage*>(package);
1620:     if (!pdpack)
1621:         return;
1622:     if (pdpack->phandle)
1623:         pdpack->DeleteSoundHandle();
1624:     Actor* pconact = pdpack->GetActorStartedConversation();
1625:     Actor* ptaract = pdpack->GetTargetOfConversation();
1626:     g_processManager.LipBackgroundManager.CancelLipFile(pconact);
1627:     g_processManager.LipBackgroundManager.CancelLipFile(ptaract);
1628:     if (pconact)
1629:         pconact->GetCurrentAIProcess()->ClearDialogHeadTrackTarget();
1630:     if (ptaract)
1631:         ptaract->GetCurrentAIProcess()->ClearDialogHeadTrackTarget();
1632:     if (pconact && ptaract)
1633:     {
1634:         pconact->GetCurrentAIProcess()->SetDefaultHeadTrackTarget(ptaract);
1635:         ptaract->GetCurrentAIProcess()->SetDefaultHeadTrackTarget(pconact);
1636:         pconact->fUpdateTargetTimer = 1.0f;
1637:         ptaract->fUpdateTargetTimer = 1.0f;
1638:         pconact->GetCurrentAIProcess()->SetLipFileFailed(0);
1639:         ptaract->GetCurrentAIProcess()->SetLipFileFailed(0);
1640:     }
1641:     Animation* panim = pconact->GetAnimation();
1642:     if (panim)
1643:         panim->SpecialIdleFree(1, 0);
1644:     panim = ptaract->GetAnimation();
1645:     if (panim)
1646:         panim->SpecialIdleFree(1, 0);
1647:     if (pconact->GetCurrentAIProcess())
1648:         pconact->GetCurrentAIProcess()->SetLastSpeakingEmotion(DE_NEUTRAL);
1649:     if (ptaract->GetCurrentAIProcess())
1650:         ptaract->GetCurrentAIProcess()->SetLastSpeakingEmotion(DE_NEUTRAL);
1651:     ptaract->GetCurrentPackage();
1652:     pconact->GetCurrentPackage();
1653:     pconact->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
1654:     if (pconact->GetExtra()->GetPackageExtra())
1655:     {
1656:         pconact->GetCurrentAIProcess()->pCurrentPackage = pconact->GetExtra()->GetPackageExtra();
1657:         AddChangeFlagsForPackage(pconact->GetCurrentAIProcess()->pCurrentPackage);
1658:         pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = pconact->GetExtra()->GetPackageExtraIndex();
1659:         pconact->GetCurrentAIProcess()->SetTarget(this->m_Extra.GetPackageExtraTarget());
1660:         pconact->SetActionComplete(m_Extra.GetPackageExtraComplete());
1661:         pconact->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
1662:         pconact->GetExtra()->RemovePackageExtra();
1663:         if (!pDataHandler->GetClearingData())
1664:             pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
1665:     }
1666:     else
1667:     {
1668:         pconact->GetCurrentAIProcess()->pCurrentPackage = 0;
1669:         pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
1670:         pconact->GetCurrentAIProcess()->SetTarget(0);
1671:         pconact->SetActionComplete(0);
1672:         pconact->GetCurrentAIProcess()->SetTargetActivated(0);
1673:         if (!pDataHandler->GetClearingData())
1674:             pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
1675:     }
1676:     if (ptaract->IsinDialogue())
1677:     {
1678:         ptaract->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
1679:         if (ptaract->GetExtra()->GetPackageExtra())
1680:         {
1681:             ptaract->GetCurrentAIProcess()->pCurrentPackage = ptaract->GetExtra()->GetPackageExtra();
1682:             AddChangeFlagsForPackage(ptaract->GetCurrentAIProcess()->pCurrentPackage);
1683:             ptaract->GetCurrentAIProcess()->iCurrentProcedureIndex = ptaract->GetExtra()->GetPackageExtraIndex();
1684:             ptaract->GetCurrentAIProcess()->SetTarget(ptaract->GetExtra()->GetPackageExtraTarget());
1685:             ptaract->SetActionComplete(m_Extra.GetPackageExtraComplete());
1686:             ptaract->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
1687:             ptaract->GetExtra()->RemovePackageExtra();
1688:         }
1689:         else if (ptaract->GetCurrentAIProcess())
1690:         {
1691:             ptaract->GetCurrentAIProcess()->pCurrentPackage = 0;
1692:             ptaract->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
1693:             ptaract->GetCurrentAIProcess()->SetTarget(0);
1694:             ptaract->SetActionComplete(0);
1695:             ptaract->GetCurrentAIProcess()->SetTargetActivated(0);
1696:         }
1697:         if (ptaract->GetCurrentAIProcess() && !pDataHandler->GetClearingData())
1698:             ptaract->GetCurrentAIProcess()->CheckforNewPackage(ptaract, 1);
1699:     }
1700:     if (pSaveLoadGame->GetLoading())
1701:         pSaveLoadGame->DeleteForm(pdpack);
1702:     else
1703:         delete pdpack;
1704: }
1705: 

=== src/Oblivion/AI/Actor.cpp /Actor::EndInterruptPackage\(/ (25 hits) ===
398:         Actor::EndInterruptPackage();
399:         TESPackage* pcurrentPack = pCurrentProcess->pCurrentPackage;
400:         if (pcurrentPack && !this->pCurrentProcess->pCurrentPackage->IsScriptPackage())
401:             pCurrentProcess->pCurrentPackage = 0;
402:         pCurrentProcess->ClearCurrentDataforProcess(this);
403:         pCurrentProcess->SetTargetActivated(0);
404:         pCurrentProcess->CheckforNewPackage(this, true);
405:         if (pCurrentProcess->pCurrentPackage != pPack)
406:             Script::SetActionFlag(pPack, &this->m_Extra, 0x800);
407:         if (pcurrentPack && (pcurrentPack->GetPackType() == 4 || pcurrentPack->GetForceUnequipArmor() || pcurrentPack->GetForceUnequipWeapon()))
408:         {
409:             TESBoundObject*pbase = GetObjectReference();
410:             TESNPC* pnpc = 0;
411:             TESCreature* pcreature = 0;
412:             switch (pbase->GetFormType())
413:             {
414:             case NPC__ID:
415:                 pnpc = (TESNPC*)pbase;
416:                 break;
417:             case CREA_ID:
418:                 pcreature = (TESCreature*)pbase;
419:                 break;
420:             }
421:             bool abweararmor = true;
422:             bool abwearweapon = true;
423:             pcurrentPack = pCurrentProcess->pCurrentPackage;
424:             if (!pcurrentPack || pcurrentPack->GetForceUnequipArmor())
425:                 abweararmor = false;
426:             if (!pcurrentPack || pcurrentPack->GetForceUnequipWeapon())
427:                 abwearweapon = false;
428:             if (pnpc)
429:                 pnpc->InitDefaultWorn(this, abweararmor, abwearweapon, 0, 1);
430:             else if (pcreature)
431:                 pcreature->InitDefaultWorn(this, abweararmor, abwearweapon, 1);
432:         }
---
1544:         Actor::EndInterruptPackage();
1545:     if (!pCurrentProcess)
1546:         return;
1547:     pCurrentProcess->EndMoveMessage(this);
1548:     if (!GetHorse() && pPack->GetPackType() != PTYPE_DO_NOTHING && pPack->GetPackType() != PTYPE_GET_UP && GetSitSleepState())
1549:     {
1550:         if ((pPack->GetPackType() != PTYPE_ALARM && pPack->GetPackType() != PTYPE_DIALOGUE) || GetSitSleepState() != SIT_SLEEP_IS_SITTING)
1551:             InitiateGetUpPackage();
1552:         if (abTempPack)
1553:         {
1554:             if (abIsaCreatedPackage && pPack->GetPackType() != PTYPE_SPECTATOR && pPack->GetPackType() != PTYPE_DIALOGUE && pPack->GetPackType() != PTYPE_TRESPASS
1555:                 && pPack != m_Extra.GetPackageExtra())
1556:                 delete pPack;
1557:             return;
1558:         }
1559:     }
---
3176:             Actor::EndInterruptPackage();
3177:         }
3178:     }
3179:     if (GetCurrentAIProcess())
3180:     {
---

=== src/Oblivion/AI/Actor.cpp /Actor::IsinDialogue\(/ (1 hits) ===
354: CPP_INLINE bool Actor::IsinDialogue()
355: {
356:     TESPackage* pbasepack = GetCurrentPackage();
357:     if (pbasepack && pbasepack->GetPackType() == 0x12)
358:         return true;
359:     return false;
360: }
---

=== src/Oblivion/AI/Character.cpp /Character::IsinDialogue\(/ (0 hits) ===

=== src/Oblivion/AI/Actor.cpp /Actor::Moveto(MiddleHigh|Low|None)\(/ (2 hits) ===
4532: bool Actor::MovetoLow()
4533: {
4534:     if (pCurrentProcess && pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_LOW)
4535:         return true;
4536:     if (pCurrentProcess && !pCurrentProcess->GetProcessLevel())
4537:     {
4538:         BSShaderAccumulator* result = BSShaderManager::GetAccumulator();
4539:         if (result)
4540:             result->RemoveBoundVolume(GetFormID());
4541:     }
4542:     TESPackage* pPack;
4543:     if (pCurrentProcess && (pPack = pCurrentProcess->GetPackageThatIsRunning()) && pPack->GetPackType() == 0x12 && pCurrentProcess->GetTalkingtoPC())
4544:         Actor::EndInterruptPackage();
4545:     g_processManager.RemoveActorCloseToPlayer(this);
4546:     if (eLifeState == ACTOR_LIFE_STATE_ESSENTIAL_DOWN)
4547:     {
4548:         SetLifeState(ACTOR_LIFE_STATE_ALIVE);
4549:         pCurrentProcess->SetEssentialDownTimer(0.0f);
4550:     }
4551:     if (pCurrentProcess && pCurrentProcess->pCurrentPackage && pCurrentProcess->pCurrentPackage->GetPackType() == 0x12 && pCurrentProcess->GetTarget() != pPlayer)
4552:         Actor::EndInterruptPackage();
4553:     if (IsAlarmed()
4554:         && !IsActoraGuard()
4555:         && (!pPlayer->GetParentCell() || !pPlayer->GetParentCell()->GetInterior()))
4556:         Actor::EndInterruptPackage();
4557:     UInt32 aeCurrentList = pCurrentProcess->GetProcessLevel();
4558:     Actor::DispelPermanentMagic();
4559:     if (aeCurrentList == 1 || aeCurrentList == 0)
4560:         UnloadPermanentMagic();
4561:     MagicTarget::Dispel();
4562:     if (!pDataHandler->GetClearingData() && !pSaveLoadGame->GetLoading())
4563:         g_processManager.RemoveActorInDetectionLists(this);
4564:     if (IsDying())
4565:     {
4566:         DoDeathStuff();
4567:         pCurrentProcess->FinishDying(this);
4568:         RunScript();
4569:     }
4570:     else if (IsDead(false) && !pCurrentProcess->GetProcessLevel())
4571:         SetHavokDeath(true);
4572:     g_processManager.RemoveReference(this, (PROCESS_TYPE)aeCurrentList);
4573:     bool baddcombat = false;
4574:     TESForm* ptarget = 0;
4575:     UInt8 bevalflag;
4576:     bevalflag = IsContinuingPackageforPC();
4577:     bool startCombat = false;
4578:     if (pCurrentProcess->pCurrentPackage && pCurrentProcess->pCurrentPackage->IsInterruptPackage())
4579:     {
4580:         if (IsFleeing(0))
4581:         {
4582:             baddcombat = true;
4583:             startCombat = baddcombat;
4584:             ptarget = GetCombatTarget();
4585:         }
4586:         if ((!pCurrentProcess->pCurrentPackage || pCurrentProcess->pCurrentPackage->GetPackType() != 0xF) && !GetCombatController())
4587:             Actor::EndInterruptPackage();
4588:     }
4589:     LowProcess* pNewProcess = new LowProcess;
4590:     pNewProcess->Copy(pCurrentProcess);
4591:     delete pCurrentProcess;
4592:     pCurrentProcess = pNewProcess;
4593:     pNewProcess->ClearPathSystem(this);
4594:     g_processManager.AddReference(this, PROCESS_TYPE_LOW, 1, 0, 0);
4595:     if (baddcombat)
4596:         pCurrentProcess->EnterCombat(this, (Actor*)ptarget, 0, startCombat, 0, pCurrentProcess->GetIsAggressor(), 0, 0, 0, 1);
4597:     else if (bevalflag)
4598:         pCurrentProcess->CheckforNewPackage(this, 0);
4599:     if (!pDataHandler || pDataHandler->GetClearingData())
4600:         return true;
4601:     if (bevalflag)
4602:         pCurrentProcess->CheckforNewPackage(this, 0);
4603:     if (IsInCombat(true))
4604:     {
4605:         if (pCurrentProcess->GetCommandingActor()->IsPc())
4606:             pCurrentProcess->SetLastTimeProcessed(appCalendar.GetHour() - 0.5f);
4607:         else if (IsFleeing(0) || (UInt8)IsYielding() || !GetCombatTarget())
4608:         {
4609:             if (!GetCombatController())
4610:                 Actor::EndInterruptPackage();
4611:             else
---
6223: bool Actor::MovetoMiddleHigh()
6224: {
6225:     g_processManager.RemoveActorCloseToPlayer(this);
6226:     if (GetCurrentAIProcess() && pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_MIDDLE_HIGH)
6227:         return true;
6228:     if (GetCurrentAIProcess() && !pCurrentProcess->GetProcessLevel())
6229:     {
6230:         BSShaderAccumulator* result = BSShaderManager::GetAccumulator();
6231:         if (result)
6232:             result->RemoveBoundVolume(GetFormID());
6233:     }
6234:     TESPackage* pPack;
6235:     if (GetCurrentAIProcess() && (pPack = pCurrentProcess->pCurrentPackage))
6236:     {
6237: #if OBLIVION_VERSION < OBLIVION_1_2_0214
6238:         if (pPack->GetPackType() == 0x12 && pCurrentProcess->GetTarget() != pPlayer)
6239:             Actor::EndInterruptPackage();
6240: #else
6241:         if ((Procedure_Action[pPack->GetProcedureType()][pCurrentProcess->GetProcedureIndexPackingRunning()] == 0x2B && pCurrentProcess->GetTarget() == pPlayer)
6242:             || (pPack->GetPackType() == 0x12 && pCurrentProcess->GetTarget() != pPlayer))
6243:             Actor::EndInterruptPackage();
6244: #endif
6245:     }
6246:     if (GetCurrentAIProcess() && (pPack = pCurrentProcess->GetPackageThatIsRunning()) && pPack->GetPackType() == 0x12 && pCurrentProcess->GetTalkingtoPC())
6247:         Actor::EndInterruptPackage();
6248:     TESPackage* prun = (TESPackage*)pCurrentProcess->GetRunOncePackage();
6249:     if (prun && prun->GetIsCreated() && (pPack = pCurrentProcess->pCurrentPackage) && pPack->GetPackType() != 0xF
6250:         && pPack->GetPCContinue() && pPack->GetServicesEnabled()
6251:         && GetParentCell() && GetParentCell()->IsActorCellOwner(this))
6252:         Actor::EndInterruptPackage();
6253:     PROCESS_TYPE aeCurrentList = pCurrentProcess->GetProcessLevel();
6254:     if (IsDying())
6255:     {
6256:         DoDeathStuff();
6257:         pCurrentProcess->FinishDying(this);
6258:         RunScript();
6259:     }
6260:     else if (IsDead(false) && !pCurrentProcess->GetProcessLevel())
6261:         SetHavokDeath(true);
6262:     while (!GetHorse() && GetSitSleepState() && GetSitSleepState() != SIT_SLEEP_IS_SITTING && GetSitSleepState() != SIT_SLEEP_IS_SLEEPING
6263:         && pCurrentProcess->GetCurrentFurniture())
6264:         pCurrentProcess->ProcessGetUpOneHour(this);
6265:     if (!GetHorse() && GetSitSleepState() && GetSitSleepState() != SIT_SLEEP_IS_SITTING && GetSitSleepState() != SIT_SLEEP_IS_SLEEPING
6266:         && !pCurrentProcess->GetCurrentFurniture())
6267:         pCurrentProcess->SetSitSleepState(this, SIT_SLEEP_NORMAL, 0, 0x7F);
6268:     if (!pDataHandler->GetClearingData() && !pSaveLoadGame->GetLoading())
6269:         g_processManager.RemoveActorInDetectionLists(this);
6270:     g_processManager.RemoveReference(this, aeCurrentList);
6271:     if (eLifeState == ACTOR_LIFE_STATE_ESSENTIAL_DOWN)
6272:     {
6273:         SetLifeState(ACTOR_LIFE_STATE_ALIVE);
6274:         pCurrentProcess->SetEssentialDownTimer(0.0f);
6275:     }
6276:     bool bevalflag;
6277:     if (GetCurrentAIProcess())
6278:         bevalflag = pCurrentProcess->ContinuingPackageforPC();
6279:     else
6280:         bevalflag = false;
6281:     MiddleHighProcess* pNewProcess = new MiddleHighProcess;
6282:     pNewProcess->Copy(GetCurrentAIProcess());
6283:     delete pCurrentProcess;
6284:     pCurrentProcess = pNewProcess;
6285:     if (pNewProcess->GetAlert() && GetCurrentAIProcess())
6286:         pCurrentProcess->SetWantWeaponDrawn(1);
6287: #if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 addition
6288:     NiNode* node = (NiNode*)Get3D();
6289:     if (node && aeCurrentList == 1 && pCurrentProcess->GetSitSleepState() && !GetHorse())
6290:         bhkWorld::AdjustForceAddCount(node, 0, aeCurrentList, 0);
6291: #endif
6292:     g_processManager.AddReference(this, PROCESS_TYPE_MIDDLE_HIGH, 1, 0, 0);
6293:     InventoryChanges* pinventory = m_Extra.GetContainerChanges();
6294:     if (pinventory && aeCurrentList)
6295:     {
6296:         pCurrentProcess->SetCurrentWeapon(pinventory->GetWornItem(BO_WEAPON, false), 0);
6297:         pCurrentProcess->SetCurrentAmmo(pinventory->GetWornItem(BO_QUIVER, false));
6298:         pCurrentProcess->SetCurrentShield(pinventory->GetWornItem(BO_SHIELD, false));
6299:         pCurrentProcess->SetCurrentTorch(pinventory->GetWornItem(BO_TORCH, false));
6300:         ItemChange* pchange = pinventory->GetWornItem(BO_WEAPON, false);
6301:         float fRefVal = CombatController::CalcWeaponScore(this, pchange);
6302:         pCurrentProcess->SetWeaponScore(fRefVal);
---

=== src/Oblivion/AI/Actor.cpp /Actor::~Actor\(/ (1 hits) ===
11041: Actor::~Actor()
11042: {
11043:     if (!GetTemporary())
11044:     {
11045:         pPlayer->RemoveActorFromPlayercombatList(this);
11046:         if (GetCurrentAIProcess())
11047:         {
11048:             WadingWaterData* pwaterdat = pCurrentProcess->GetWadingWaterData();
11049:             if (pwaterdat)
11050:                 pwaterdat->bRemoveMe = true;
11051:         }
11052:         BSSimpleList<DispositionModifier*>* plist = &DispModifierList;
11053:         while (plist)
11054:         {
11055:             if (!plist->GetItem())
11056:                 break;
11057:             operator delete(plist->m_item);
11058:                     plist = plist->m_pkNext;
11059:         }
11060:         this->DispModifierList.RemoveAll();
11061:         g_processManager.LipBackgroundManager.CancelLipFile(this);
11062:         Actor::EndInterruptPackage();
11063:         bool unloading = pDataHandler->GetClearingData();
11064:         if (!unloading)
11065:         {
11066:             if (pPathBuilder)
11067:                 pPathBuilder->RemovePathForActor(this);
11068:             CleanUpOtherMobileObjects(true);
11069:             g_processManager.ReferDestructorNullOut(this);
11070:             SpectatorEventsRunning.RemoveActor(this);
11071:             g_processManager.NullOutActorInCrimeList(this);
11072:             if (GetCurrentAIProcess())
11073:             {
11074:                 if (pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_MIDDLE_HIGH || !pCurrentProcess->GetProcessLevel())
11075:                 {
11076:                     BSShaderAccumulator* result = BSShaderManager::GetAccumulator();
11077:                     if (result)
11078:                         result->RemoveBoundVolume(GetFormID());
11079:                     UnloadPermanentMagic();
11080:                 }
11081:                 CheckSummonedActor();
11082:             }
11083:         }
11084:         g_processManager.RemoveActorFromTempChangeList(this);
11085:         DeleteCastPowers();
11086:         pScriptModifiers.DeleteAllModifiers();
11087:         Set3D(0);
11088:     }
11089: }
---

=== src/Oblivion/AI/HighProcess.cpp /HighProcess::ProcessDialogue\(/ (1 hits) ===
2778: void HighProcess::ProcessDialogue(Actor* apActor)
2779: {
2780:     DialoguePackage* pdpack = (DialoguePackage*)GetPackageThatIsRunning();
2781:     Actor* ptargetcon = pdpack->GetTargetOfConversation();
2782:     Actor* pconact = pdpack->GetActorStartedConversation();
2783:     if (!ptargetcon || !pconact)
2784:     {
2785:         apActor->GetCurrentAIProcess()->pCurrentPackage = 0;
2786:         apActor->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
2787:         return;
2788:     }
2789:     if (!ptargetcon->GetSitSleepState() && ptargetcon != apActor)
2790:     {
2791:         NiPoint3* pos = (NiPoint3*)&ptargetcon->GetLocationOnReference();
2792:         NiPoint3* otherPos = (NiPoint3*)&pconact->GetLocationOnReference();
2793:         float dy = otherPos->y - pos->y;
2794:         float dz = otherPos->z - pos->z;
2795:         NiPoint3 movedir(otherPos->x - pos->x, dy, dz);
2796:         float ftargetangle = PathHigh::GetZAngleFromVector(movedir);
2797:         float fignore = 0.0f;
2798:         float fangledif = PathHigh::GetActorAngleDelta(pconact, ftargetangle, fignore);
2799: #if OBLIVION_VERSION < OBLIVION_1_2_0214
2800:         float limit = (float)(iActorTurnDegree.uValue.i * 0.01745329238474369f);
2801: #else
2802:         float limit = (float)(iActorTurnDegree.uValue.i * 0.01745329238474369);
2803: #endif
2804:         if (pconact->IsTurning())
2805: #if OBLIVION_VERSION < OBLIVION_1_2_0214
2806:             limit = (float)(iActorKeepTurnDegree.uValue.i * 0.01745329238474369f);
2807: #else
2808:             limit = (float)(iActorKeepTurnDegree.uValue.i * 0.01745329238474369);
2809: #endif
2810:         fangledif = (float)fabs(fangledif);
2811:         if (fangledif > limit)
2812:             PathHigh::RotateActor(ptargetcon, ftargetangle, 1);
2813:         else
2814:             ptargetcon->ClearMoveMode(0x30);
2815:     }
2816:     if (!pconact->GetSitSleepState() && pconact != ptargetcon)
2817:     {
2818:         NiPoint3* pos = (NiPoint3*)&pconact->GetLocationOnReference();
2819:         NiPoint3* otherPos = (NiPoint3*)&ptargetcon->GetLocationOnReference();
2820:         float dy = otherPos->y - pos->y;
2821:         float dz = otherPos->z - pos->z;
2822:         NiPoint3 movedir(otherPos->x - pos->x, dy, dz);
2823:         float ftargetangle = PathHigh::GetZAngleFromVector(movedir);
2824:         float fignore = 0.0f;
2825:         float fangledif = PathHigh::GetActorAngleDelta(ptargetcon, ftargetangle, fignore);
2826: #if OBLIVION_VERSION < OBLIVION_1_2_0214
2827:         float limit = (float)(iActorTurnDegree.uValue.i * 0.01745329238474369f);
2828: #else
2829:         float limit = (float)(iActorTurnDegree.uValue.i * 0.01745329238474369);
2830: #endif
2831:         if (ptargetcon->IsTurning())
2832: #if OBLIVION_VERSION < OBLIVION_1_2_0214
2833:             limit = (float)(iActorKeepTurnDegree.uValue.i * 0.01745329238474369f);
2834: #else
2835:             limit = (float)(iActorKeepTurnDegree.uValue.i * 0.01745329238474369);
2836: #endif
2837:         fangledif = (float)fabs(fangledif);
2838:         if (fangledif > limit)
2839:             PathHigh::RotateActor(pconact, ftargetangle, 1);
2840:         else
2841:             pconact->ClearMoveMode(0x30);
2842:     }
2843:     if (pdpack->flistentimer > 0.0f)
2844:     {
2845:         pdpack->flistentimer -= appTimer.GetSeconds();
2846:         return;
2847:     }
2848:     if (GetCurrentActionComplete() && !(pdpack->phandle && ((TESGameSoundHandle*)pdpack->phandle)->IsPlaying()))
2849:     {
2850:         bool bother = false;
2851:         TESPackage* starterPackage = pconact->GetCurrentPackage();
2852:         if (ptargetcon->GetCurrentPackage() == starterPackage)
2853:             bother = true;
2854:         apActor->EndDialogue();
2855:         ptargetcon->ClearMoveMode(0x30);
2856:         if (bother)
2857:         {
2858:             Actor* ptem = ptargetcon;
2859:             if (pconact != apActor)
2860:                 ptem = pconact;
2861:             if (ptem->GetCurrentAIProcess() && !ptem->GetCurrentAIProcess()->GetProcessLevel())
2862:             {
2863:                 HighProcess* ppro = (HighProcess*)ptem->GetCurrentAIProcess();
2864:                 if (ppro)
2865:                     ppro->fPackageEvalTimer = 0.0f;
2866:             }
2867:         }
2868:         this->fPackageEvalTimer = 0.0f;
2869:         return;
2870:     }
2871:     if (pdpack->phandle && ((TESGameSoundHandle*)pdpack->phandle)->IsPlaying())
2872:         return;
2873:     pdpack->Speak(1);
2874: }
---

=== src/Oblivion/AI/HighProcess.cpp:8445-8505 ===
8445:                         apActor->GetExtra()->SetRunOnceExtraPackage(current, appCalendar.GetDay());
8446:                     if (current->ePROCEDURE_TYPE == PACKAGE_PROCEDURE_EXPLORE_AQUIRE_GENERIC)
8447:                     {
8448:                         if (GetCurrentActionComplete())
8449:                             return;
8450:                         AddToProcedureIndexRunning(apActor, -1);
8451:                         return;
8452:                     }
8453:                     if (Interface::GetTargetREFR() == apActor)
8454:                     {
8455:                         sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
8456:                         if (!pText || _mbsicmp((unsigned char*)string, (unsigned char*)pText))
8457:                             Interface::PrintLine(string);
8458:                     }
8459:                     if (current->packSched.GetDuration())
8460:                         break;
8461:                     pTarget = 0;
8462:                     if (this->pRunOncePackage && !ContinuingPackageforPC())
8463:                     {
8464:                         if (this->pRunOncePackage)
8465:                             delete this->pRunOncePackage;
8466:                         this->pRunOncePackage = 0;
8467:                     }
8468:                     else if (pCurrentPackage->GetIsCreated())
8469:                     {
8470:                         TESPackage* old = pCurrentPackage;
8471:                         if (old->IsInterruptPackage())
8472:                         {
8473:                             apActor->RemoveChange(0x30000);
8474:                             if (apActor->GetExtra()->GetPackageExtra())
8475:                             {
8476:                                 apActor->GetCurrentAIProcess()->pCurrentPackage = apActor->GetExtra()->GetPackageExtra();
8477:                                 apActor->AddChangeFlagsForPackage(apActor->pCurrentProcess->pCurrentPackage);
8478:                                 apActor->GetCurrentAIProcess()->iCurrentProcedureIndex = apActor->GetExtra()->GetPackageExtraIndex();
8479:                                 apActor->GetCurrentAIProcess()->SetTarget(apActor->GetExtra()->GetPackageExtraTarget());
8480:                                 apActor->SetActionComplete(apActor->GetExtra()->GetPackageExtraComplete());
8481:                                 apActor->GetCurrentAIProcess()->SetTargetActivated(apActor->GetExtra()->GetPackageExtraActivate());
8482:                                 apActor->GetExtra()->RemovePackageExtra();
8483:                             }
8484:                             else
8485:                             {
8486:                                 apActor->pCurrentProcess->pCurrentPackage = 0;
8487:                                 apActor->pCurrentProcess->iCurrentProcedureIndex = 0;
8488:                                 apActor->pCurrentProcess->SetTarget(0);
8489:                                 apActor->SetActionComplete(0);
8490:                                 apActor->pCurrentProcess->SetTargetActivated(0);
8491:                                 apActor->pCurrentProcess->CheckforNewPackage(apActor, false);
8492:                             }
8493:                         }
8494:                         else
8495:                             pCurrentPackage = 0;
8496:                         if (old)
8497:                             delete old;
8498:                         if (!this->bCompleteMovement)
8499:                             EndMoveMessage(apActor);
8500:                     }
8501:                     if (pCurrentPackage
8502:                         && (pCurrentPackage->GetOncePerDay() || ((pCurrentPackage->PackData.iPackFlags & 2) ? true : false)
8503:                             || ((pCurrentPackage->PackData.iPackFlags & 4) ? true : false)))
8504:                         this->fPackageEvalTimer = 0.0f;
8505:                     if (pAquireObject)

=== grep: delete .*pCurrentProcess in src/Oblivion/AI/ ===
Actor.cpp:4591:     delete pCurrentProcess;
Actor.cpp:4731:     delete pCurrentProcess;
Actor.cpp:5925:     delete pCurrentProcess;
Actor.cpp:6283:     delete pCurrentProcess;
Actor.cpp:8259:                 delete pPlayer->pCurrentProcess->pCurrentPackage;
Actor.cpp:10560:         delete pCurrentProcess;
Actor.cpp:14500:                 delete pCurrentProcess->pCurrentPackage;
ArrowProjectile.cpp:722:         delete this->pCurrentProcess;
ArrowProjectile.cpp:741:         delete this->pCurrentProcess;
MobileObject.cpp:137:     delete pCurrentProcess;
MobileObject.cpp:256:         delete pCurrentProcess;
MobileObject.cpp:276:             delete pCurrentProcess;
MobileObject.cpp:277:             pCurrentProcess = 0;
MobileObject.cpp:398:         delete pCurrentProcess;
MobileObject.cpp:399:         pCurrentProcess = 0;
MobileObject.cpp:790:         delete pCurrentProcess;
MobileObject.cpp:791:         pCurrentProcess = 0;
MobileObject.cpp:1181:         delete this->pCurrentProcess;
MobileObject.cpp:1182:     pCurrentProcess = 0;
PlayerCharacter.cpp:1578:     delete pCurrentProcess;
PlayerCharacter.cpp:1583:     delete pCurrentProcess;
PlayerCharacter.cpp:4447:     delete this->pCurrentProcess;
PlayerCharacter.cpp:4599:     delete (NiRefObject*)(void*)pCurrentProcess;
PlayerCharacter.cpp:4600:     this->pCurrentProcess = 0;
PlayerCharacter.cpp:5206:                 delete pPlayer->pCurrentProcess->pCurrentPackage;