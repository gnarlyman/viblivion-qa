# Bounce slices for PKT-w81c5mh-03


=== src/Oblivion/AI/MiddleHighProcess.cpp:5833 ===
5833: void MiddleHighProcess::StoreBonePointers(NiControllerManager* apManager, NiNode* ap3D)
5834: {
5835:     bool bFirst = false;
5836:     SInt32 ibone = 5;
5837:     SInt32 iType = ((TESObjectWEAP*)pWeapon->pContainerObj)->GetWeaponType();
5838:     if (iType == 1 || (iType > 2 && iType <= 5))
5839:         ibone = 4;
5840:     if (apManager)
5841:     {
5842:         if (pPlayer->GetAnimation(1) && apManager == pPlayer->GetAnimation(1)->GetControllerManager())
5843:         {
5844:             p1stPersonWeaponBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[3]);
5845:             p1stPersonSheathedWeaponBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[ibone]);
5846:             p1stPersonTorchBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[8]);
5847:             p1stPersonShieldBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[7]);
5848:             p1stPersonQuiverBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[6]);
5849:             bFirst = true;
5850:         }
5851:         else
5852:         {
5853:             pWeaponBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[3]);
5854:             pSheathedWeaponBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[ibone]);
5855:             pTorchBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[8]);
5856:             pShieldBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[7]);
5857:             pQuiverBone = (NiNode*)apManager->GetObjectPalette()->GetAVObject(bipedBoneName[6]);
5858:         }
5859:     }
5860:     else if (ap3D)
5861:     {
5862:         if (pPlayer->GetAnimation(1) && ap3D == pPlayer->GetAnimation(1)->pAnimRoot)
5863:         {
5864:             p1stPersonWeaponBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[3]);
5865:             p1stPersonSheathedWeaponBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[ibone]);
5866:             p1stPersonTorchBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[8]);
5867:             p1stPersonShieldBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[7]);
5868:             p1stPersonQuiverBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[6]);
5869:             bFirst = true;
5870:         }
5871:         else
5872:         {
5873:             pWeaponBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[3]);
5874:             pSheathedWeaponBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[ibone]);
5875:             pTorchBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[8]);
5876:             pShieldBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[7]);
5877:             pQuiverBone = (NiNode*)BSUtilities::GetObjectByName(ap3D, bipedBoneName[6]);
5878:         }
5879:     }
5880:     if (bFirst)
5881:     {
5882:         p1stPersonArrowBone = 0;
5883:         RemoveScabard(p1stPersonWeaponBone);
5884:     }
5885:     else
5886:     {
5887:         pArrowBone = 0;
5888:         RemoveScabard(pWeaponBone);
5889:     }
5890: }

=== src\Oblivion\AI\HighProcess.cpp:1860 ===
1858:     BSShaderManager::GetShadowSceneNode(0)->RemoveObject(apActor->Get3D());
1859:     bool bresetUpdate = false;
1860:     if (apActor->GetActorValue(ActorValue::VAMPIRISM) && !bBipedAnimUpdateSkins)
1861:     {
1862:         bBipedAnimUpdateSkins = true;
1863:         bresetUpdate = true;
1864:     }
1865:     apActor->ReplaceModel();
1866:     if (bresetUpdate)
1867:         bBipedAnimUpdateSkins = false;

=== src\Oblivion\AI\HighProcess.cpp:1862 ===
1860:     if (apActor->GetActorValue(ActorValue::VAMPIRISM) && !bBipedAnimUpdateSkins)
1861:     {
1862:         bBipedAnimUpdateSkins = true;
1863:         bresetUpdate = true;
1864:     }
1865:     apActor->ReplaceModel();
1866:     if (bresetUpdate)
1867:         bBipedAnimUpdateSkins = false;
1868:     BSShaderManager::GetShadowSceneNode(0)->AddObject(apActor->Get3D());
1869:     TESNPC* pnpc = 0;

=== src\Oblivion\AI\HighProcess.cpp:1867 ===
1865:     apActor->ReplaceModel();
1866:     if (bresetUpdate)
1867:         bBipedAnimUpdateSkins = false;
1868:     BSShaderManager::GetShadowSceneNode(0)->AddObject(apActor->Get3D());
1869:     TESNPC* pnpc = 0;
1870:     if (apActor->IsNPC())
1871:         pnpc = (TESNPC*)apActor->GetObjectReference();
1872:     BSFaceGenAnimationData* panimdata = apActor->GetFaceAnimationData();
1873:     if (panimdata)
1874:         panimdata->SetDead(apActor->IsDead(false), 1);

=== src\Oblivion\AI\MiddleHighProcess.cpp:1349 ===
1347: void MiddleHighProcess::ForceBoneScale()
1348: {
1349:     if (bBipedAnimUpdateSkins)
1350:         return;
1351:     float fScale = 1.0f;
1352:     if (pWeaponBone)
1353:         pWeaponBone->SetScale(fScale);
1354:     if (pTorchBone)
1355:         pTorchBone->SetScale(fScale);
1356:     if (pShieldBone)

=== src/Oblivion/AI/Character.cpp:694 ===
694: void Character::Set3D(NiAVObject* apObject)
695: {
696:     if (Get3D() && GetHorse())
697:         GetOffHorseQuick();
698: #if OBLIVION_VERSION < OBLIVION_1_2_0214
699:     g_bCharacterUnloading3D = true;
700: #endif
701:     TESObjectREFR::Set3D(apObject);
702: #if OBLIVION_VERSION < OBLIVION_1_2_0214
703:     g_bCharacterUnloading3D = false;
704: #endif
705: }

=== src/Oblivion/AI/Creature.cpp:129 ===
129: void Creature::Set3D(NiAVObject* apObject)
130: {
131:     if (Get3D() && GetRider())
132:         GetRider()->GetOffHorseQuick();
133:     TESObjectREFR::Set3D(apObject);
134: }

=== src/TESShared/TESObjectREFR.cpp:6799 ===
6799: void TESObjectREFR::RemoveWeapon()
6800: {
6801:     if (!m_spData3D)
6802:         return;
6803:     BipedAnim* pbiped = GetBiped();
6804:     Actor* pactor = 0;
6805:     if (IsActor())
6806:         pactor = (Actor*)this;
6807:     if (this == pPlayer)
6808:     {
6809:         if (pbiped)
6810:             pbiped->RemoveBipedWeapon();
6811:         bool bThirdPerson = pPlayer->Is3rdPerson();
6812:         pbiped = (BipedAnim*)pPlayer->GetBiped(bThirdPerson);
6813:     }
6814:     BaseProcess* pprocess = pactor->GetCurrentAIProcess();
6815:     if (pbiped)
6816:         pbiped->RemoveBipedWeapon();
6817:     else if (pprocess)
6818:     {
6819:         InventoryChanges* pinventoryChanges = m_Extra.GetContainerChanges();
6820:         if (pinventoryChanges)
6821:         {
6822:             ItemChange* pitem = pinventoryChanges->GetWornItem(BO_WEAPON, false);
6823:             if (pitem)
6824:             {
6825:                 // The missing-sheath path may already have released the model.
6826:                 // A remaining scabbard or other sibling does not own that reference.
6827:                 TESObjectWEAP* weapon = dynamic_cast<TESObjectWEAP*>(pitem->GetContainerObject());
6828:                 if (weapon)
6829:                 {
6830:                     NiNode* hand = weapon->GetWeaponType() == WEAPON_MARKSMAN_BOW
6831:                         ? pprocess->GetLeftWeaponBone(0) : pprocess->GetRightWeaponBone(0);
6832:                     if (BipedAnim::FindNamedWeapon(hand, weapon)
6833:                         || BipedAnim::FindNamedWeapon(pprocess->GetSheathedWeaponBone(0), weapon))
6834:                         pModelLoader->ReleaseFile(weapon->GetModel());
6835:                 }
6836:                 delete pitem;
6837:             }
6838:         }
6839:     }
6840:     if (pprocess)
6841:     {
6842:         // The process caches the third-person bones independently of the active camera.
6843:         BipedAnim* processBiped = this == pPlayer ? pPlayer->GetBiped(false) : pbiped;
6844:         NiNode* pTorch = processBiped ? processBiped->GetBipedTorchClone() : 0;
6845:         NiNode* pbone = pprocess->GetRightWeaponBone(0);
6846:         if (pbone)
6847:         {
6848:             SetDeviceThreadMode(3);
6849:             NiPointer<NiAVObject> spTorch = pTorch ? pbone->DetachChild(pTorch) : NiPointer<NiAVObject>(0);
6850:             BSShaderManager::GetShadowSceneNode(0)->RemoveObject(pbone);
6851:             pbone->m_kChildren.RemoveAll();
6852:             if (spTorch)
6853:                 processBiped->RestoreTorch(spTorch, pbone);
6854:             SetDeviceThreadMode(2);
6855:         }
6856:         NiNode* pbone2 = pprocess->GetLeftWeaponBone(0);
6857:         if (NiAVObject* bow = BipedAnim::FindAttachedBow(pbone2))
6858:         {
