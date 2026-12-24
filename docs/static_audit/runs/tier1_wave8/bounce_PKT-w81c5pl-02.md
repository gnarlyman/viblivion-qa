# Bounce slices for PKT-w81c5pl-02


=== src/Oblivion/AI/MobileObject.cpp:1178 ===
1178: void MobileObject::DeleteCurrentProcess()
1179: {
1180:     if (pCurrentProcess)
1181:         delete this->pCurrentProcess;
1182:     pCurrentProcess = 0;
1183: }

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

=== src/TESShared/TESObjectREFR.cpp:1915 ===
1915: void TESObjectREFR::SetDelete(bool abDeleted)
1916: {
1917:     TESForm::SetDelete(abDeleted);
1918: }

=== src/Oblivion/AI/ProcessLists.cpp:520-566 ===
520:                             if (Script::GetProcessScripts())
521:                                 pActor->RunScript();
522:                             if (pActor->IsActor() && pActor->GetLifeState() == ACTOR_LIFE_STATE_DYING)
523: #else
524:                             if (pRealActor && !pRealActor->GetCharController() && pRealActor->Get3D())
525:                                 pRealActor->InitHavok();
526:                             pActor->Process(afDelta);
527:                             if (Script::GetProcessScripts())
528:                                 pActor->RunScript();
529:                             if (pRealActor && pRealActor->GetLifeState() == ACTOR_LIFE_STATE_DYING)
530: #endif
531:                             {
532:                                 pList->RemoveReference(pActor, 0);
533:                                 pList->AddReference(pActor, true, false, 0);
534:                                 pNode = 0;
535:                                 bContinue = false;
536:                             }
537:                             if (pActor->GetCurrentProccesType() != PROCESS_TYPE_MIDDLE_HIGH)
538:                                 pNode = 0;
539:                         }
540:                     }
541:                 }
542:             }
543:             if (bContinue)
544:             {
545:                 if (pList->GetHead() && (pList->GetHead()->IsEmpty() || pList->GetHead()->m_item != pActor || pList->GetHead()->m_pkNext != pNode))
546:                     pNode = pList->GetHead();
547:                 else
548:                     bContinue = false;
549:             }
550:         } while (pNode);
551:         pList->GetHead();
552:         BSSimpleList<Actor*>* pIter = pRemove;
553:         while (pIter && pIter->GetItem())
554:         {
555:             Actor* pItem = pIter->m_item;
556:             pList->RemoveReference(pItem, 0);
557:             if (pItem->IsTransient())
558:                 delete pItem;
559:                     pIter = pIter->m_pkNext;
560:         }
561:         pRemove->RemoveAll();
562:         delete pRemove;
563:     }
564: }
565: 
566: // Name src: OR PDB.

=== src/Oblivion/AI/ProcessLists.cpp:1915-1948 ===
1915:             {
1916:                 TESPackage* ppack = pCPLRef->GetCurrentAIProcess()->pCurrentPackage;
1917:                 if (ppack && (ppack->GetPackType() == 1 || ppack->GetPackType() == 2))
1918:                 {
1919:                     node = pHead;
1920:                     continue;
1921:                 }
1922:                 pCPLRef->GetCurrentAIProcess()->SetFollower(0);
1923:                 g_processManager.AddReference(pCPLRef, (PROCESS_TYPE)pCPLRef->GetCurrentAIProcess()->GetProcessLevel(), 0, 0, 0);
1924:             }
1925:             else
1926:             {
1927:                 pCPLRef->ChangeProcessLevel();
1928:                 if (pCPLRef && (pCPLRef->GetFormFlags() & 0x20000))
1929:                     pCPLRef->SetNeedToChangeProcess(false);
1930:             }
1931:         }
1932:         else if (pCPLRef->GetCurrentAIProcess())
1933:         {
1934:             g_processManager.RemoveReference(pCPLRef, pCPLRef->GetCurrentProccesType());
1935:             pCPLRef->DeleteCurrentProcess();
1936:         }
1937:         node = pHead;
1938:     }
1939:     for (BSSimpleList<TESObjectREFR*>* pNode = pHead; pNode && pNode->GetItem(); pNode = pNode->m_pkNext)
1940:     {
1941:         TESObjectREFR* pref = pNode->GetItem();
1942:         pref->SetNeedToChangeProcess(true);
1943:     }
1944: }
1945: 
1946: // Deletes the crimes against a reference.
1947: // Name & args src: OR PDB.
1948: // FUNCTION PC1.2.1 0x00674F70 XB1.2.1 ? PC1.2 0x00674A30 PC1.1 - PC1.0 - XB1.0 ?.
