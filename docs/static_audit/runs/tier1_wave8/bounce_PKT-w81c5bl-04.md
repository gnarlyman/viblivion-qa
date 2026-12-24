# Bounce slices for PKT-w81c5bl-04


=== src/Oblivion/AI/LowProcess.cpp:2460-2522 ===
2460:         extraList->RemoveFollower(pNode->GetItem());
2461:         pNode = pNode->m_pkNext;
2462:     }
2463:     pTempList->RemoveAll();
2464:     delete pTempList;
2465:     ptemp->RemoveAll();
2466:     delete ptemp;
2467:     if (pfollow->pActorlist->IsEmpty())
2468:         extraList->RemoveFollowerExtra();
2469: }
2470: 
2471: 
2472: // Places the package item at its location or in a container.
2473: // Name & args src: OR PDB.
2474: // FUNCTION PC1.2.1 0x00644390 XB1.2.1 0x823E7488 PC1.2 0x00643FB0 PC1.1 0x006331A0 PC1.0 0x006333F0 XB1.0 ?.
2475: void LowProcess::ProcessEscort(Actor* apActor)
2476: {
2477:     TESPackage* pPack = GetPackageThatIsRunning();
2478:     if (!pTarget)
2479:         SetTargetForPackage(apActor);
2480:     SInt32 ainumb = 0;
2481:     ItemChange* pitem = apActor->GetItemBeingEscorted();
2482:     if (!pitem)
2483:     {
2484:         if (!(pTarget && (pTarget->IsActor() || apActor->HasObjectId(pTarget->GetFormID()))))
2485:         {
2486:             SetTargetForPackage(apActor);
2487:             if (!pTarget || (!pTarget->IsActor() && !apActor->HasObjectId(pTarget->GetFormID())))
2488:             {
2489:                 AddToProcedureIndexRunning(apActor, 1);
2490:                 return;
2491:             }
2492:         }
2493:         if (pAquireObject && ((ObjectstoAquire*)pAquireObject)->pRef == apActor)
2494:             pitem = apActor->GetInventoryItem((TESBoundObject*)(((ObjectstoAquire*)pAquireObject)->pObject), 0);
2495:     }
2496:     if (this->pCurrentPackage->GetPackageTarget() && this->pCurrentPackage->GetPackageTarget()->GetTargValue())
2497:         ainumb = this->pCurrentPackage->GetPackageTarget()->GetTargValue();
2498:     if (!(pTarget && (pTarget->IsActor() || apActor->HasObjectId(pTarget->GetFormID()))) && !CheckIfHasObject(apActor, ainumb))
2499:     {
2500:         AddToProcedureIndexRunning(apActor, 1);
2501:         if (pitem)
2502:             delete pitem;
2503:         return;
2504:     }
2505:     TESGlobal* ptimescale = (TESGlobal*)TESForm::GetFormByNumericID(0x3A);
2506:     float fhour = appCalendar.GetHour();
2507:     if (apActor->GetLastTimeProcessed() > fhour)
2508: #if OBLIVION_VERSION < OBLIVION_1_2_0214
2509:         fhour += 24.0f;
2510: #else
2511:         fhour += 24.0;
2512: #endif
2513:     float ftimedelta = fhour - apActor->GetLastTimeProcessed();
2514:     float scale = ptimescale->GetValue();
2515: #if OBLIVION_VERSION < OBLIVION_1_2_0214
2516:     ftimedelta = 3600.0f / scale * ftimedelta;
2517: #else
2518:     ftimedelta = 3600.0 / scale * ftimedelta;
2519: #endif
2520:     if (this->pCurrentPackage->IsActorAtLocation(apActor, false, -1.0f))
2521:     {
2522:         Actor* pactor = (pTarget && pTarget->IsActor()) ? (Actor*)pTarget : 0;
