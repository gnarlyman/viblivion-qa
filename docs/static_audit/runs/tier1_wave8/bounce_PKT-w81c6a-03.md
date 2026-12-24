# Bounce slices for PKT-w81c6a-03


=== src\BSHavok\bhkCharacterController.h:449 ===
447:     // Name & args src: OR PDB.
448:     // FUNCTION PC1.2.1 0x005EA350 XB1.2.1 0x82395770 PC1.2 0x005EA190 PC1.1 0x005D5FE0 PC1.0 0x005D6130 XB1.0 ?.
449:     void SetCollisionGroup(UInt32 aiGroup);
450:     // Called by MobileObject.
451:     // Name & args & locals src: OR PDB.
452:     // FUNCTION PC1.2.1 0x00894BD0 XB1.2.1 0x8279DA98 PC1.2 0x006ED020 PC1.1 0x0071D870 PC1.0 0x0071EB50 XB1.0 ?.
453:     void SetRadius(float afRadius);
454:     // Name & args src: OR PDB.
455:     // FUNCTION PC1.2.1 0x008927E0 XB1.2.1 0x827992A8 PC1.2 0x006EABF0 PC1.1 0x0071B430 PC1.0 0x0071C710 XB1.0 ?.
456:     void SetAvoidBoxEnabled(bool abTF);
457:     // Name & locals src: OR PDB.
458:     // FUNCTION PC1.2.1 0x00893950 XB1.2.1 0x8279C568 PC1.2 0x006EBD60 PC1.1 0x0071C550 PC1.0 0x0071D830 XB1.0 ?.
459:     void KillDisplayGeometry();
460:     // Name & args src: OR PDB.
461:     // FUNCTION PC1.2.1 0x00895060 XB1.2.1 0x8279DEC0 PC1.2 0x006ED4B0 PC1.1 0x0071DCA0 PC1.0 0x0071EF80 XB1.0 ?.
462:     void SetWorld(bhkWorld* apWorld);
463:     // Commits a pending state request into the character state.

=== src\TESShared\TESCreature.cpp:1015-1055 ===
1015:                     && prider->GetCurrentAIProcess()->GetSitSleepState() == SIT_SLEEP_IS_SITTING)
1016:                 {
1017:                     prider->Activate(pPlayer, 0, 0, 1);
1018:                     return true;
1019:                 }
1020:             }
1021:             if (pactor->GetHorse())
1022:             {
1023:                 Actor* horse = pactor->GetHorse();
1024:                 if (!horse->IsMountPointClear())
1025:                     horse->InitiateClearMountPositionPackage();
1026:                 pactor->InitiateDisMountHorsePackage();
1027:                 return true;
1028:             }
1029:             if (!(pactionActor->GetRider() && pactionActor->GetRider()->GetCurrentAIProcess() && pactionActor->GetRider()->GetCurrentAIProcess()->GetSitSleepState())
1030:                 && !pactor->IsOverEncumbered() && !pactor->IsParalyzed() && !pactor->IsKnockedOut())
1031:             {
1032:                 if (pactionActor->GetRider() && pactionActor->GetRider() != pactor)
1033:                     pactionActor->GetRider()->SetHorse(0);
1034:                 if (!pactionActor->IsMountPointClear())
1035:                     pactionActor->InitiateClearMountPositionPackage();
1036:                 else
1037:                     pactionActor->InitiateDoNothingPackage();
1038:                 pactor->InitiateMountHorsePackage(dynamic_cast<Creature*>(pactionActor));
1039:                 return true;
1040:             }
1041:         }
1042:         else if (pactor->GetCurrentPackage() && pactor->GetCurrentPackage()->GetPackType() != 1)
1043:             pactor->GetCurrentAIProcess()->AddToProcedureIndexRunning(pactor, 1);
1044:     }
1045:     return true;
1046: }
1047: 
1048: extern SettingT<GameSettingCollection> fCombatSoundWeaponPct;
1049: extern SettingT<GameSettingCollection> fCombatSoundArmorPct;
1050: extern SettingT<GameSettingCollection> fCombatSoundFleshPct;
1051: 
1052: // INIT PC1.2.1 0x009E3B10 XB1.2.1 0x829E5430 PC1.2 0x009E3830 PC1.1 0x009B03B0 PC1.0 0x009A3910 XB1.0 ?.
1053: // DEST PC1.2.1 0x00A1C150 XB1.2.1 0x82A19708 PC1.2 0x00A1BE70 PC1.1 0x009F2140 PC1.0 0x009E0AC0 XB1.0 ?.
1054: // GLOBAL PC1.2.1 0x00B3629C XB1.2.1 0x82A71274 PC1.2 0x00B3629C PC1.1 0x00AF44E4 PC1.0 0x00ADBBEC XB1.0 ?. Name src: OR PDB
1055: SettingT<GameSettingCollection> fCreatureCalcDamage("fCreatureCalcDamage", 1.0f);
