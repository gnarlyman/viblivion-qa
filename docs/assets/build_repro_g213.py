"""Generate a standalone Oblivion64.exe @repro script for G-213.

Plays 348 distinct non-looping vanilla SOUN records per batch on the player
(PlaySound3DFunction passes abAllowCopy=0, so distinct EditorIDs are required to
insert distinct entries into pMovingRefrList) and alternates PositionCell between
TestingHall and WarehouseLock to synchronously run AudioManager::PurgeMovingSounds()
-> NiObjectGarbage::Add(player->m_spData3D). 200 batches = 69,600 calls (> 65,535).
"""

from __future__ import annotations

import argparse
from pathlib import Path

CELL_A = "TestingHall"
CELL_B = "WarehouseLock"

SOUNDS = (
    "AMBArenaCrowdBoo", "AMBArenaCrowdCheerWin", "AMBArenaWashBasin", "AMBArrowKeySuccess", "AMBBaenlinDeath", "AMBBaenlinMiss",
    "AMBBellTower", "AMBBellTowerExt", "AMBBenirusLich", "AMBCaracAgialorDestroyed", "AMBCrumbleWall", "AMBDoorPound",
    "AMBEnchantmentBreak", "AMBEnchantmentBreakFinal", "AMBFemaleScream", "AMBFlashGlow01Equip", "AMBFlashGlow01Unequip", "AMBGateWarDestroyed",
    "AMBGateWarForming", "AMBNightMotherStatue", "AMBObGateMini01Equip", "AMBObGateMini01Unequip", "AMBOblivionGateDestroyed", "AMBOblivionGateForming",
    "AMBOblivionGateSpawn", "AMBRBirdsHawk", "AMBRKatydid01", "AMBRendingHallsnoLoop", "AMBSapPumpDestroyed", "AMBSapPumpDestroyed02",
    "AMBSiegeEngineDestroyed", "AMBSiegeEngineStep", "AMBSigilStoneTake", "AMBSkeletonManacles", "AMBSpiddalCloud", "AMBStoneShift01",
    "AMBStoneShift02", "AMBStoneShift03", "AMBTurretSpin", "DASheogorathDogSounds", "DASheogorathDogSounds2", "DRSBaenlinClose",
    "DRSBaenlinOpen", "DRSBambooSlideClose", "DRSBambooSlideOpen", "DRSBarrelClose", "DRSBarrelOpen", "DRSBarrelSecretClose",
    "DRSBarrelSecretOpen", "DRSBenirusClose", "DRSBenirusOpen", "DRSBodyClose", "DRSBodyOpen", "DRSBoxSmallClose",
    "DRSBoxSmallOpen", "DRSCabinetClose", "DRSCabinetOpen", "DRSCaveSecretClose", "DRSCaveSecretOpen", "DRSChestClose",
    "DRSChestLocked", "DRSChestOpen", "DRSClothSackClose", "DRSClothSackOpen", "DRSCoffinWoodClose", "DRSCoffinWoodOpen",
    "DRSCreakyClose01", "DRSCreakyOpen01", "DRSDishClose", "DRSDishOpen", "DRSDisplayCaseClose", "DRSDisplayCaseOpen",
    "DRSDrawerClose", "DRSDrawerOpen", "DRSFarmFenceClose", "DRSFarmFenceOpen", "DRSFleshsackClose", "DRSFleshsackOpen",
    "DRSGateArenaClose", "DRSGateArenaOpen", "DRSHeavyClose01", "DRSHeavyOpen01", "DRSLadder", "DRSLatchedClose01",
    "DRSLatchedClose02", "DRSLatchedOpen01", "DRSLatchedOpen02", "DRSLockOpen", "DRSLockOpenFail", "DRSLocked",
    "DRSManholeClose", "DRSManholeOpen", "DRSMetalClose01", "DRSMetalClose02", "DRSMetalOpen01", "DRSMetalOpen02",
    "DRSMordorGatesClose", "DRSMordorGatesOpen", "DRSOblivionGateClose", "DRSOblivionGateOpen", "DRSPitCornerClose", "DRSPitCornerOpen",
    "DRSPrisonSecretWallClose", "DRSPrisonSecretWallOpen", "DRSRockClose", "DRSRockOpen", "DRSRustyGateClose", "DRSRustyGateOpen",
    "DRSSpikedHallClose", "DRSSpikedHallOpen", "DRSStoneClose", "DRSStoneOpen", "DRSTortureCageDoorClose", "DRSTortureCageDoorOpen",
    "DRSTortureCageHatchOpen", "DRSWellClose", "DRSWellOpen", "DRSWoodenClose01", "DRSWoodenHeavyClose", "DRSWoodenHeavyOpen",
    "DRSWoodenOpen01", "ENDAmuletActivate", "ENDDagonAttackAxe", "ENDDagonAttackHandAxe", "ENDDagonAttackHandBlade", "ENDDagonAttackHandPunch",
    "ENDDagonRoarAttack01", "ENDDagonRoarAttack02", "ENDDagonRoarAttack03", "ENDDagonRoarAware01", "ENDDagonRoarDeath01", "ENDDagonRoarDeath02",
    "ENDDagonRoarIdle01", "ENDDagonRoarIdle02", "ENDDagonRoarInjured01", "ENDDagonRoarInjured02", "ENDDragonAttackBite", "ENDDragonAttackFire",
    "ENDDragonAttackFireFinal", "ENDDragonAttackThrough", "ENDDragonBreathing", "ENDDragonFoot01", "ENDDragonFoot02", "ENDDragonFoot03",
    "ENDDragonScreech01", "ENDDragonScreech02", "ENDDragonScreech03", "ENDDragonScreech04", "ENDDragonWingFlap01", "ENDDragonWingFlap02",
    "ENDDragonWingFlap03", "ENDDragonWingFlap04", "ENDDragonYell", "ENDTempleDagon", "ENDTempleDagonEnter", "ENDTempleTransformation",
    "ENDTransformation", "FSTDodge", "FSTDodgeBackward", "ITMAmmoDown", "ITMAmmoUp", "ITMApparatusDown",
    "ITMApparatusUp", "ITMArmorHeavyDown", "ITMArmorHeavyUp", "ITMArmorLightDown", "ITMArmorLightUp", "ITMBookClose",
    "ITMBookDown", "ITMBookOpen", "ITMBookUp", "ITMBoundDisappear", "ITMClothingDown", "ITMClothingUp",
    "ITMGenericDown", "ITMGenericUp", "ITMGoldDown", "ITMGoldUp", "ITMIngredientDown", "ITMIngredientNothing",
    "ITMIngredientUp", "ITMKeyDown", "ITMKeyUp", "ITMLockpickDown", "ITMLockpickUp", "ITMPickupOrganic",
    "ITMPotionDown", "ITMPotionUp", "ITMScrollClose", "ITMScrollDown", "ITMScrollOpen", "ITMScrollUp",
    "ITMSoulGemDown", "ITMSoulGemUp", "ITMSoulTrap", "ITMTakeAll", "ITMTorchHeldEquip", "ITMTorchHeldExt",
    "ITMTorchHeldUnequip", "ITMWeaponBladeDown", "ITMWeaponBladeUp", "ITMWeaponBluntDown", "ITMWeaponBluntUp", "ITMWeaponBowDown",
    "ITMWeaponBowUp", "ITMWeaponStaffDown", "ITMWeaponStaffUp", "ITMWelkyndStoneUse", "MagicFailureSoundAlteration", "MagicFailureSoundConjuration",
    "MagicFailureSoundDestruction", "MagicFailureSoundIllusion", "MagicFailureSoundMysticism", "MagicFailureSoundRestoration", "NPCAtronachStormEnrage", "NPCDogBark01",
    "NPCDogBark02", "NPCDogBark03", "NPCDogBeg", "NPCDogGrowl06", "NPCHorseIdleBit", "NPCHorseIdleGraze",
    "NPCHorseIdleLook", "NPCHorseIdlePat", "NPCHorseIdlePaw", "NPCHorseIdleScratch", "NPCHorseIdleSwat", "NPCHumanHorseDismount",
    "NPCHumanHorseMount", "NPCHumanVampireFeed", "NPCLichFoot", "NPCLichMiscarcand", "NPCWolfGrowl", "SPLAlterationCast",
    "SPLAlterationFail", "SPLAlterationHit", "SPLConjurationCast", "SPLConjurationFail", "SPLConjurationHit", "SPLDestructionCast",
    "SPLDestructionFail", "SPLDestructionHit", "SPLEquip", "SPLFireballCast", "SPLFireballFail", "SPLFireballHit",
    "SPLFrostCast", "SPLFrostFail", "SPLFrostHit", "SPLIllusionCast", "SPLIllusionFail", "SPLIllusionHit",
    "SPLMysticismCast", "SPLMysticismFail", "SPLMysticismHit", "SPLRestorationCast", "SPLRestorationFail", "SPLRestorationHit",
    "SPLShockCast", "SPLShockFail", "SPLShockHit", "TRPBluntObjectSwish", "TRPBridgeCollapse", "TRPClawTrapBackward",
    "TRPClawTrapForward", "TRPCornerWallDown", "TRPCornerWallUp", "TRPDarts", "TRPDrawbridgeBackward", "TRPDrawbridgeForward",
    "TRPFloorSpikes", "TRPGasRelease", "TRPGearsClaws", "TRPGroundPlateForward", "TRPGroundPlateSpecialIdle", "TRPHallBladeFallBackward",
    "TRPHallBladeFallForward", "TRPHallSpikeForward", "TRPHallSpikeJammed", "TRPImpactIron", "TRPImpactStone", "TRPIronBladeSwish",
    "TRPIronPortcullisDrop", "TRPIronPortcullisRaise", "TRPLavaGeyser", "TRPLogPileFall", "TRPMineForward", "TRPRockAvalanche",
    "TRPRopeStretch", "TRPSpikesChannel", "TRPSpikesChannelE3", "TRPSwitchCandle", "TRPSwitchClaw", "TRPSwitchLever01Backward",
    "TRPSwitchLever01Forward", "TRPSwitchMetallicStart", "TRPSwitchMetallicStartOBV", "TRPSwitchMetallicStop", "TRPSwitchMetallicStopOBV", "TRPSwitchStoneStart",
    "TRPSwitchStoneStop", "TRPSwitchTower", "TRPSwitchTurn01Backward", "TRPSwitchTurn01Forward", "TRPTripwireSnap", "UIArmorWeaponRepair",
    "UIArmorWeaponRepairBreak", "UIItemEnchant", "UILockClickNow", "UILockPickAttempt", "UILockPickBreak", "UILockSuccess",
    "UILockTumblerFall", "UILockTumblerLock", "UILockTumblerNudge", "UIMenuBracket", "UIMenuCancel", "UIMenuOK",
    "UIMenuPrevNext", "UIMessage", "UIMessageFade", "UIPotionCreate", "UIQuestNew", "UIQuestUpdate",
    "UISpeechRollover", "UISpeechRotate", "UIStatsSkillUp", "WPNBlade1HandEquip", "WPNBlade1HandEquipEnchanted", "WPNBlade1HandUnequip",
    "WPNBlade2HandEquip", "WPNBlade2HandEquipEnchanted", "WPNBlade2HandUnequip", "WPNBlunt1HandEquip", "WPNBlunt1HandEquipEnchanted", "WPNBlunt1HandUnequip",
    "WPNBlunt2HandEquip", "WPNBlunt2HandEquipEnchanted", "WPNBlunt2HandUnequip", "WPNBowDraw", "WPNBowEquip", "WPNBowUnequip",
    "WPNStaffEquip", "WPNStaffUnequip", "WeatherRain", "WeatherRainHeavy", "bowPull", "bowShoot",
)


def build_script(batches: int, title: str, screenshot: str = "") -> str:
    lines = [
        f"@repro {title}",
        "@fps 60",
        f"coc {CELL_A}",
        "@view third",
        "@wait 5f",
    ]
    current_cell = CELL_A
    for i in range(batches):
        for sound in SOUNDS:
            lines.append(f"player.PlaySound3D {sound}")
        target_cell = CELL_B if i % 2 == 0 else CELL_A
        lines.append(f"player.PositionCell 0 0 0 0 {target_cell}")
        current_cell = target_cell
    lines.append(f"coc {CELL_A}")
    lines.append("@wait 2s")
    if screenshot:
        lines.append(f"@screenshot {screenshot}")
    lines.append(f"@expect player.GetInCell {CELL_A} == 1")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batches", type=int, default=250)
    parser.add_argument("--title", default="G-213 NiObjectGarbage 65536 moving-sound overflow")
    parser.add_argument("--screenshot", default="g213_after")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    text = build_script(args.batches, args.title, args.screenshot)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"Wrote {args.out} ({len(text.splitlines())} lines, {args.batches * len(SOUNDS)} distinct moving sounds)")


if __name__ == "__main__":
    main()
