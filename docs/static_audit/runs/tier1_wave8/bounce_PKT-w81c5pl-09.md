# Bounce slices for PKT-w81c5pl-09


=== src/Oblivion/AI/ProcessLists.cpp:3310-3355 ===
3310: #if OBLIVION_VERSION >= OBLIVION_1_2_0214  // Shivering Isles (1.2)
3311:     bool bInSEWorld = pPlayer->bInSEWorld;
3312:     if (bInSEWorld)
3313:         return;
3314: #endif
3315:     if (pPlayer->GetHorse() || pPlayer->pLastRiddenHorse)
3316:     {
3317:         if (pInsideprison)
3318:         {
3319:             float fdist = 0.0f;
3320:             NiPoint3 point;
3321:             pPlayer->PlaceHorseAtMarker(pInsideprison, fdist, point);
3322:             if (pPlayer->pLastRiddenHorse)
3323:             {
3324:                 TESPackage* ppack = new TESPackage();
3325:                 ppack->SetPackType(PTYPE_WANDER);
3326:                 ppack->PackData.iPackFlags |= 6;
3327:                 PackageLocation* ploc = new PackageLocation();
3328:                 ploc->SetLocType(PLT_REFERENCE);
3329:                 ploc->SetLocReference(pPlayer->pLastRiddenHorse);
3330:                 ppack->SetPackageLocation(ploc);
3331:                 if (ploc)
3332:                     delete ploc;
3333:                 ppack->CalculateProcedureType();
3334:                 pPlayer->pLastRiddenHorse->PutCreatedPackage(ppack, true, true);
3335:             }
3336:         }
3337:         else if (pPlayer->pLastRiddenHorse)
3338:         {
3339:             pPlayer->pLastRiddenHorse->EndInterruptPackage();
3340:             pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0);
3341:         }
3342:     }
3343:     for (SInt32 i = 0; i < 4; i++)
3344:     {
3345:         BSSimpleList<MobileObject*>* plist;
3346:         if (i == 0)
3347:             plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
3348:         else if (i == 1)
3349:             plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
3350:         else if (i == 2)
3351:             plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
3352:         else
3353:             plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
3354:         BSSimpleList<MobileObject*>* phead = plist;
3355:         while (plist && plist->GetItem())

=== src/Oblivion/AI/Actor.cpp:398 ===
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

=== src/Oblivion/AI/Actor.cpp:3820-3858 ===
3820:     delete ploc;
3821:     PackageTarget* pnew = new PackageTarget;
3822:     ppack->SetPackageTarget(pnew);
3823:     delete pnew;
3824:     ppack->ePROCEDURE_TYPE = PACKAGE_PROCEDURE_TALK_TO_DEAD;
3825:     ppack->GetPackageTarget()->SetTargType(PTT_REFERENCE);
3826:     ppack->GetPackageTarget()->SetTargReference(apTarget);
3827:     ppack->GetPackageTarget()->SetTargValue(100);
3828:     ppack->SetIsCreated(true);
3829:     pCurrentProcess->ComputeLastTimeProcessed();
3830:     if (this->pCurrentProcess->pCurrentPackage)
3831:         GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
3832:             pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
3833:     PutCreatedPackage(ppack, 1, 1);
3834:     if (apTarget->GetCurrentAIProcess())
3835:         apTarget->pCurrentProcess->SetGreetingFlag(1);
3836:     apTarget->fCheckMyDeadBodyTimer = fCheckDeadBodyTimer.uValue.f;
3837: }
3838: 
3839: // Voice volume.
3840: // GLOBAL PC1.2.1 0x00B161E0 XB1.2.1 ? PC1.2 0x00B161E0 PC1.1 0x00AFFEDC PC1.0 0x00AE63F4 XB1.0 ?. Name src: OR PDB
3841: extern SettingT<INISettingCollection> fDBVoiceAttenuationIn2D;
3842: 
3843: // Name & args src: OR PDB.
3844: // FUNCTION PC1.2.1 0x005F70F0 XB1.2.1 0x82386218 PC1.2 0x005F6F30 PC1.1 0x005EB670 PC1.0 0x005EB760 XB1.0 ?.
3845: float Actor::VoiceSoundFunction(TESTopic* apTopic, Actor* apTarget, bool abPlayerhead,
3846:                                 bool abNeverSubtitle, bool abForceCorrectDuration)
3847: {
3848:     char wavFileName[0x200];
3849:     DialogueItem* pVoice = apTopic->CreateDialogueItem(this, apTarget, 0, 0);
3850:     float ftime = 0.0f;
3851:     StopCurrentDialogue();
3852:     if (pVoice)
3853:     {
3854:         TESTopicInfo* ptopicinfo = pVoice->GetInfo();
3855:         if (ptopicinfo)
3856:         {
3857:             ptopicinfo->AddTopicList();
3858:             ptopicinfo->RunResult(this);

=== src/Oblivion/AI/Actor.cpp:5140-5225 ===
5140:         return;
5141:     TESPackage* pbasepack = GetCurrentPackage();
5142:     if (pbasepack && pbasepack->GetPackType() == 0x10)
5143:     {
5144:         ((FleePackage*)pbasepack)->AddPursuingActor(apActor);
5145:         return;
5146:     }
5147:     FleePackage* ppack = new FleePackage(apActor, 0, 0);
5148:     pCurrentProcess->ComputeLastTimeProcessed();
5149:     if (pCurrentProcess->pCurrentPackage && !pCurrentProcess->pCurrentPackage->GetIsCreated())
5150:         GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
5151:             pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
5152:     pCurrentProcess->ComputeLastTimeProcessed();
5153:     if (!pCurrentProcess->GetCurrentPackageSpell())
5154:     {
5155:         FindASpellToUse(POTYPE_SPELL_SELF, (MagicSystem::EffectID)('IVNI'), 1);
5156:         if (!pCurrentProcess->GetCurrentPackageSpell())
5157:             FindASpellToUse(POTYPE_SPELL_SELF, (MagicSystem::EffectID)('LMHC'), 1);
5158:         if (pCurrentProcess->GetCurrentPackageSpell())
5159:             pCurrentProcess->GetCurrentPackageSpell()->Preload(0);
5160:     }
5161:     PackageLocation* ploc = new PackageLocation;
5162:     TESObjectCELL* pcell = GetParentCell();
5163:     TESWorldSpace* pworld = GetWorldSpace();
5164:     NiPoint3 point;
5165:     if (apRef)
5166:     {
5167:         ploc->SetLocType(PLT_REFERENCE);
5168:         ploc->SetLocReference(apRef);
5169:         ppack->bevaluatepoint = 0;
5170:         ppack->SetPackageLocation(ploc);
5171:     }
5172:     else if (apcell)
5173:     {
5174:         ploc->SetLocType(PLT_CELL);
5175:         ploc->SetLocCell(apcell);
5176:         ppack->bevaluatepoint = 0;
5177:         ppack->SetPackageLocation(ploc);
5178:     }
5179:     else
5180:     {
5181:         bool bdoor = false;
5182:         if (GetParentCell() && GetParentCell()->GetInterior())
5183:             bdoor = true;
5184:         if (GetCrimeGold() == 0.0f)
5185:             ppack->FindGuardFriend(this);
5186:         Actor* pactorflee = (Actor*)ppack->pActorRunTo;
5187:         if (!pactorflee)
5188:         {
5189:             bool bflag = false;
5190:             if (pCurrentProcess->GetEssentialDownTimer() <= 0.0f)
5191:             {
5192:                 bflag = true;
5193:                 pCurrentProcess->SetEssentialDownTimer(20.0f);
5194:             }
5195:             if (bdoor)
5196:                 ppack->CalculateFleePointInterior(this, apActor, bflag);
5197:             else
5198:                 ppack->CalculateFleePointExterior(this, apActor, bflag);
5199:             point = ppack->GetFleePoint();
5200:         }
5201:         else
5202:         {
5203:             point = pactorflee->GetLocationOnReference();
5204:             pcell = pactorflee->GetParentCell();
5205:             pworld = pactorflee->GetWorldSpace();
5206:         }
5207:     }
5208:     delete ploc;
5209:     if (pCurrentProcess->pCurrentPackage)
5210:         GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
5211:             pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
5212:     if (GetSitSleepState())
5213:         abrunonce = false;
5214:     PutCreatedPackage(ppack, abrunonce, 1);
5215:     ppack->bknowstarget = abknows;
5216:     ppack->ePROCEDURE_TYPE = PACKAGE_PROCEDURE_FLEE;
5217:     if (pCurrentProcess->SetupPathFinding(this, point, pcell, pworld))
5218:     {
5219:         ppack->bFleeSucceeded = 0;
5220:         ppack->ModFleeTimer(-ppack->GetFleeTimer());
5221:     }
5222: }
5223: 
5224: // Name & args src: OR PDB.
5225: // FUNCTION PC1.2.1 0x006010B0 XB1.2.1 0x82383E40 PC1.2 0x00600EF0 PC1.1 0x005EA280 PC1.0 0x005EA370 XB1.0 ?.

=== src/TESShared/TESScriptFunctions.cpp:2915-2965 ===
2915:     Actor* ptarget = dynamic_cast<Character*>((Actor*)pTargetForm);
2916:     if (!pSpeaker || !ptarget)
2917:         return true;
2918:     bool bSpeakerFlag = pSpeaker->GetDisabled();
2919:     if (bSpeakerFlag)
2920:         return true;
2921:     bool bTargetFlag = ptarget->GetDisabled();
2922:     if (bTargetFlag)
2923:         return true;
2924:     if (pSpeaker->GetSitSleepState() != SIT_SLEEP_IS_SLEEPING
2925:         && pSpeaker->InitiateDialogue((Actor*)pTargetForm, false, ptopic)
2926:         && ptarget != pPlayer && pSpeaker != ptarget)
2927:     {
2928:         if (ptarget->GetCurrentAIProcess()->pCurrentPackage && !ptarget->GetCurrentAIProcess()->pCurrentPackage->GetIsCreated())
2929:         {
2930:             BaseProcess* pProcess = ptarget->GetCurrentAIProcess();
2931:             ptarget->GetExtra()->SetPackageExtra(pProcess->pCurrentPackage, pProcess->iCurrentProcedureIndex, pProcess->GetTarget(),
2932:                 pProcess->GetCurrentActionComplete(), pProcess->IsTargetActivated());
2933:         }
2934:         ptarget->PutCreatedPackage(pSpeaker->GetCurrentPackage(), false, true);
2935:         ptarget->GetCurrentAIProcess()->AddToProcedureIndexRunning((Actor*)pTargetForm, 1);
2936:     }
2937:     return true;
2938: }
2939: 
2940: // Console print callback.
2941: // GLOBAL PC1.2.1 0x00B42E8C XB1.2.1 ? PC1.2 0x00B9E9CC PC1.1 0x00B68E28 PC1.0 0x00B4F170 XB1.0 ?. Name src: inferred
2942: extern void (*g_pfnShaderLog)(const char*, ...);
2943: 
2944: // Message box callback.
2945: // Name src: OR PDB.
2946: // FUNCTION PC1.2.1 0x005003E0 XB1.2.1 0x82248048 PC1.2 0x00500530 PC1.1 0x004F6520 PC1.0 0x004F6A10 XB1.0 ?.
2947: void Script::HandleMessageMenu()
2948: {
2949:     Script::m_cButtonValue = Interface::GetMessageMenuResult();
2950: }
2951: 
2952: // Prints a line to the console.
2953: // Name src: OR PDB.
2954: // FUNCTION PC1.2.1 0x0050AA10 XB1.2.1 ? PC1.2 0x0050AB60 PC1.1 0x004FB2A0 PC1.0 0x004FB790 XB1.0 ?.
2955: void Interface::Print(const char* apText, SInt32 aiLevel)
2956: {
2957:     Interface::PrintLine(apText);
2958: }
2959: 
2960: // Name src: OR PDB.
2961: // FUNCTION PC1.2.1 0x005087A0 XB1.2.1 ? PC1.2 0x005088F0 PC1.1 0x004F8B70 PC1.0 0x004F9060 XB1.0 ?.
2962: bool Script::ToggleShadowVolumesFunction(SCRIPT_FUNCTION_ARGS)
2963: {
2964:     BSShaderManager::bVisibleShadowVolumes = BSShaderManager::bVisibleShadowVolumes != true;
2965:     return true;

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

=== SetPackageExtra call sites ===
src\Oblivion\AI\Actor.cpp:2109: GetExtra()->SetPackageExtra(this->pCurrentProcess->pCurrentPackage, this->pCurrentProcess->iCurrentProcedureIndex, this->pCurrentProcess->GetTarget(),
src\Oblivion\AI\Actor.cpp:3059: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Actor.cpp:3831: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Actor.cpp:5150: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Actor.cpp:5210: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Actor.cpp:5335: ffudge->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(), pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
src\Oblivion\AI\Actor.cpp:12053: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Character.cpp:457: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Character.cpp:760: GetExtra()->SetPackageExtra(this->pCurrentProcess->pCurrentPackage, this->pCurrentProcess->iCurrentProcedureIndex, this->pCurrentProcess->GetTarget(),
src\Oblivion\AI\Character.cpp:895: m_Extra.SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Character.cpp:932: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\Character.cpp:1908: this->m_Extra.SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(), pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
src\Oblivion\AI\HighProcess.cpp:5412: ptalkactor->GetExtra()->SetPackageExtra(process->pCurrentPackage, process->iCurrentProcedureIndex, process->GetTarget(),
src\Oblivion\AI\HighProcess.cpp:9766: ptalkactor->GetExtra()->SetPackageExtra(process->pCurrentPackage, process->iCurrentProcedureIndex, process->GetTarget(),
src\Oblivion\AI\LowProcess.cpp:1620: actor->GetExtra()->SetPackageExtra(actor->GetCurrentPackage(), process->GetProcedureIndexPackingRunning(), process->GetTarget(), process->GetCurrentActionComplete(), process->IsTargetActivated());
src\Oblivion\AI\LowProcess.cpp:1855: pactor->GetExtra()->SetPackageExtra(pactor->GetCurrentPackage(), ptargetAIProc->GetProcedureIndexPackingRunning(), ptargetAIProc->GetTarget(), ptargetAIProc->GetCurrentActionComplete(), ptargetAIProc->IsTargetActivated());
src\Oblivion\AI\PlayerCharacter.cpp:1683: GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
src\Oblivion\AI\ProcessLists.cpp:844: pactor->GetExtra()->SetPackageExtra(0, 0, 0, 0, 0);
src\TESShared\ExtraDataList.cpp:1391: SetPackageExtra((TESPackage*)((ExtraPackage*)apCopy)->pPack, ((ExtraPackage*)apCopy)->iindex, (TESObjectREFR*)((ExtraPackage*)apCopy)->pTarg,
src\TESShared\ExtraDataList.cpp:3166: void ExtraDataList::SetPackageExtra(TESPackage* apPack, SInt32 aiIndex, TESObjectREFR* apRef, bool abcomplete, bool abactivated)
src\TESShared\ExtraDataList.cpp:4391: SetPackageExtra(ppackage, iindex, (TESObjectREFR*)(uintptr_t)itargetID, bactioncomplete, bactivated);
src\TESShared\TESNPC.cpp:1336: pactor->GetExtra()->SetPackageExtra(pprocess->pCurrentPackage, pprocess->iCurrentProcedureIndex, pprocess->GetTarget(),
src\TESShared\TESScriptFunctions.cpp:2931: ptarget->GetExtra()->SetPackageExtra(pProcess->pCurrentPackage, pProcess->iCurrentProcedureIndex, pProcess->GetTarget(),

=== delete .*pack/Pack in src/Oblivion/AI/ (first 35) ===
src\Oblivion\AI\Actor.cpp:1556: delete pPack;
src\Oblivion\AI\Actor.cpp:1595: delete pPack;
src\Oblivion\AI\Actor.cpp:8007: delete ppack;
src\Oblivion\AI\Actor.cpp:8259: delete pPlayer->pCurrentProcess->pCurrentPackage;
src\Oblivion\AI\Actor.cpp:14500: delete pCurrentProcess->pCurrentPackage;
src\Oblivion\AI\Character.cpp:1703: delete pdpack;
src\Oblivion\AI\HighProcess.cpp:2992: delete pPack;
src\Oblivion\AI\HighProcess.cpp:5933: delete pPack;
src\Oblivion\AI\HighProcess.cpp:6338: delete this->pRunOncePackage;
src\Oblivion\AI\HighProcess.cpp:6634: delete pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
src\Oblivion\AI\HighProcess.cpp:7760: delete ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
src\Oblivion\AI\HighProcess.cpp:8465: delete this->pRunOncePackage;
src\Oblivion\AI\LowProcess.cpp:2687: delete ppack;
src\Oblivion\AI\LowProcess.cpp:3709: delete pCurrentPackage;
src\Oblivion\AI\MiddleHighProcess.cpp:1115: delete this->pRunOncePackage;
src\Oblivion\AI\MiddleHighProcess.cpp:2394: delete pact->GetCurrentAIProcess()->GetPackageThatIsRunning();
src\Oblivion\AI\MiddleHighProcess.cpp:3735: delete pPack;
src\Oblivion\AI\MiddleHighProcess.cpp:3787: delete pCurrentPackage;
src\Oblivion\AI\MiddleHighProcess.cpp:5073: delete this->pRunOncePackage;
src\Oblivion\AI\MiddleHighProcess.cpp:5346: delete this->pRunOncePackage;
src\Oblivion\AI\MiddleHighProcess.cpp:5353: delete pCurrentPackage;
src\Oblivion\AI\MiddleHighProcess.cpp:5415: delete this->pRunOncePackage;
src\Oblivion\AI\PlayerCharacter.cpp:5206: delete pPlayer->pCurrentProcess->pCurrentPackage;
src\Oblivion\AI\SpectatorPackage.cpp:621: delete this->pSpecPackage;

=== OBSE package delete/clone grep ===
