# Bounce slices for PKT-w81c4hpb-09


=== src\Oblivion\AI\Actor.cpp:439 ===
437:             break;
438:         case SIT_SLEEP_IS_SITTING:
439:             if (GetHorse() && !(pCurrentProcess->pCurrentPackage && pCurrentProcess->pCurrentPackage->GetHorseFlag()))
440:             {
441:                 if (!GetHorse()->IsMountPointClear())
442:                     GetHorse()->InitiateClearMountPositionPackage();
443:                 InitiateDisMountHorsePackage();
444:                 break;
445:             }
446:         case SIT_SLEEP_IS_SLEEPING:
447:             InitiateGetUpPackage();
448:             break;
449:         default:
450:         {
451:             if (GetHorse())
452:             {
453:                 Actor* pact = GetHorse();

=== src\Oblivion\AI\Actor.cpp:2554 ===
2552:     {
2553:         MobileObject* phorse = 0;
2554:         if (pCurrentProcess->pCurrentPackage->GetHorseFlag() && m_Extra.GetTravelHorse())
2555:             phorse = (MobileObject*)this->m_Extra.GetTravelHorse();
2556:         TESObjectCELL* pintcell = pCurrentProcess->pCurrentPackage->GetLocationCell(this);
2557:         TESWorldSpace* pworld = pCurrentProcess->pCurrentPackage->GetLocationWorld(this);
2558:         TESObjectREFR::MoveRefToNewSpace(this, pintcell, pworld);
2559:         SetAngleOnReferenceX(3.402823466e+38f);
2560:         PackageLocation* pLocation = pCurrentProcess->pCurrentPackage->GetPackageLocation();
2561:         if (pLocation && pLocation->GetLocType() == PLT_CELL)
2562:         {
2563:             if (pintcell->GetInterior())
2564:             {
2565:                 TESObjectREFR* pref = pintcell->GetFirstRefrType(0x1C, true);
2566:                 if (!pref)
2567:                     pref = pintcell->GetFirstRefr();
2568:                 if (pref)

=== src\Oblivion\AI\Character.cpp:943 ===
941:     {
942:         ppack->SetSkipFalloutBehavior(pTempPack->GetSkipFalloutBehavior());
943:         ppack->SetHorseFlag(pTempPack->GetHorseFlag());
944:         ppack->SetForceUnequipArmor(pTempPack->GetForceUnequipArmor());
945:         ppack->SetAllowsSwim(pTempPack->GetForceUnequipWeapon());
946:     }
947:     ppack->SetPackType(PTYPE_DIALOGUE);
948:     ppack->SetMustReachLocation(true);
949:     ppack->SetMustComplete(true);
950:     PackageLocation* ploc = new PackageLocation;
951:     ploc->SetLocType(PLT_REFERENCE);
952:     ploc->SetLocReference(apTarget);
953:     ppack->SetPackageLocation(ploc);
954:     delete ploc;
955:     PackageTarget* pnew = new PackageTarget;
956:     ppack->SetPackageTarget(pnew);
957:     delete pnew;

=== src\Oblivion\AI\Character.cpp:1875 ===
1873:         if (pTempPack)
1874:         {
1875:             bool bHorse = pTempPack->GetHorseFlag();
1876:             if (bHorse)
1877:                 newPackage->PackData.iPackFlags |= 0x800000;
1878:             else
1879:                 newPackage->PackData.iPackFlags &= ~0x800000;
1880:             bool bArmor = pTempPack->GetForceUnequipArmor();
1881:             if (bArmor)
1882:                 newPackage->PackData.iPackFlags |= 0x100000;
1883:             else
1884:                 newPackage->PackData.iPackFlags &= ~0x100000;
1885:             newPackage->SetForceUnequipWeapon(pTempPack->GetForceUnequipWeapon());
1886:         }
1887:         newPackage->SetMustComplete(true);
1888:         newPackage->SetMustReachLocation(true);
1889:         PackageLocation* ploc = new PackageLocation;

=== src/Oblivion/AI/Actor.cpp:16315 ===
16315: TESPackage* Actor::GetPackage()
16316: {
16317:     return TESAIForm::GetCurrentPackage(this);
16318: }
