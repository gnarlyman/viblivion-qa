# Bounce slices for PKT-w81c4hpa-04


=== src/Oblivion/AI/Actor.cpp /^bool Actor::ShouldTalkTo\(/ (1 hits) ===
13034: bool Actor::ShouldTalkTo(TESObjectREFR* apRef)
13035: {
13036:     bool bflag = false;
13037:     if (!GetCurrentAIProcess())
13038:         return false;
13039:     if (GetParentCell() && GetParentCell()->GetInterior())
13040:     {
13041:         if (fabs(GetLocationOnReference().z - apRef->GetLocationOnReference().z) > 90.0f)
13042:             return bflag;
13043:     }
13044:     if (pCurrentProcess && pCurrentProcess->pCurrentPackage && ((UInt8)(pCurrentProcess->pCurrentPackage->PackData.iPackFlags >> 12) & 1))
13045:         return false;
13046:     if (!IsDead(false)
13047:         && !IsSleeping()
13048:         && !IsEating()
13049:         && (GetSitSleepState() == SIT_SLEEP_IS_SITTING || GetSitSleepState() == SIT_SLEEP_NORMAL)
13050:         && !(GetCurrentPackage() && GetCurrentPackage()->IsInterruptPackage())
13051:         && pCurrentProcess->GetAwarePlayerTimer() <= 0.0f)
13052:         bflag = true;
13053:     return bflag;
13054: }
---

=== src/Oblivion/AI/Actor.cpp /Actor::SetDisabled\(/ (0 hits) ===

=== src/Oblivion/AI/MobileObject.cpp /MobileObject::SetDisabled\(/ (0 hits) ===

=== src/Oblivion/AI/HighProcess.cpp:9715-9760 ===
9715:                     fsocialdistance = *fAISocialRadiusToTriggerConversationInterior.GetFloatPtr();
9716:                 if (fsocialdistance < foriginaldistance)
9717:                     foriginaldistance = *fAISocialRadiusToTriggerConversation.GetFloatPtr();
9718:                 if (!(ptalkactor->GetDistanceFromPoint(pPackPoint) <= foriginaldistance))
9719:                     continue;
9720:                 if (!ptalkactor->ShouldTalkTo(apActor) && !ptalkactor->IsDead(false))
9721:                     continue;
9722:                 if (TempDetectList.IsEmpty())
9723:                     fDetectListTimer = *fAItalktosameNPCtimer.GetFloatPtr();
9724:                 else
9725:                     this->fDetectListTimer -= appTimer.GetSeconds();
9726:                 if (0.0f >= this->fDetectListTimer)
9727:                     this->TempDetectList.RemoveAll();
9728:                 SInt32 rnone = Random() % 100;
9729:                 if (this->TempDetectList.IsInList(ptalkactor))
9730:                     continue;
9731:                 float threshold = *fAISocialchanceForConversation.GetFloatPtr();
9732:                 if (apActor->GetParentCell()->GetInterior())
9733:                     threshold = *fAISocialchanceForConversationInterior.GetFloatPtr();
9734:                 if (!((float)rnone < threshold))
9735:                     continue;
9736:                 this->TempDetectList.AddHead(ptalkactor);
9737:                 ptalkactor->pCurrentProcess->AddTalkedtoActor(apActor);
9738:                 if (!ptalkactor->IsNpc() || ptalkactor->IsParalyzed() || ptalkactor->IsSleeping() || ptalkactor->GetLifeState() == ACTOR_LIFE_STATE_UNCONSCIOUS
9739:                     || !ptalkactor->ShouldTalkTo(apActor) || !ptalkactor->pCurrentProcess || ptalkactor->pCurrentProcess->GetGreetingFlag() || ptalkactor == pPlayer
9740:                     || ptalkactor->IsDead(false) || !ptalkactor->Get3D() || !ptalkactor->pCurrentProcess
9741:                     || (((LowProcess*)ptalkactor->pCurrentProcess)->pCurrentPackage && ((LowProcess*)ptalkactor->pCurrentProcess)->pCurrentPackage->IsInterruptPackage()))
9742:                     break;
9743:                 if (!apActor->InitiateDialogue(ptalkactor, false, 0))
9744:                     break;
9745:                 fDelayTimer = 0.0f;
9746:                 this->fTalkTimer = *fAItalktoNPCtimer.GetFloatPtr();
9747:                 if (Interface::GetTargetREFR() == apActor)
9748:                 {
9749:                     char string[300];
9750:                     sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName());
9751:                     Interface::PrintLine(string);
9752:                 }
9753:                 if (ptalkactor->GetCurrentPackage() && ptalkactor->GetCurrentPackage()->GetSkipFalloutBehavior())
9754:                 {
9755:                     if (!ptalkactor->IsDead(false))
9756:                     {
9757:                         apActor->pCurrentProcess->AddToProcedureIndexRunning(apActor, 3);
9758:                         this->fDelayTimer = 0.0f;
9759:                         return;
9760:                     }

=== src/Oblivion/AI/Actor.cpp /Actor::Disable\(/ (0 hits) ===

=== src/TESShared/TESObjectREFR.cpp /TESObjectREFR::Disable\(/ (1 hits) ===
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
---

## Additional Disable/SetDisabled Slices


=== src/TESShared/TESForm.cpp:1231 ===
1231: void TESForm::SetDisabled(bool abDisabled)
1232: {
1233:     if (abDisabled)
1234:         iFormFlags |= 0x800;
1235:     else
1236:         this->iFormFlags &= ~0x800;
1237:     AddChange(0x40000001);
1238: }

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

=== src/TESShared/TESObjectREFR.h matches ===
780:     void Disable();
