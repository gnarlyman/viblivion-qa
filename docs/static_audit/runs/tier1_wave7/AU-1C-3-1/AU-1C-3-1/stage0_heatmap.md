# Stage-0 Heatmap: `AU-1C-3-1`

- **Title:** PlayerCharacter state & save/load (part 1/2)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (1):** `src/Oblivion/AI/PlayerCharacter.cpp`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 52

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `new-coke/viblivion#105`: Distant detail: far full-detail cell ring, far grass, longer fades
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:598` — Stream/string write into buffer (p1stPersonAnimsDirectory); verify length clamp. | `strcpy(p1stPersonAnimsDirectory, sFirstPersonSkeleton.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:601` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash + 1, "IdleAnims");`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/PlayerCharacter.cpp:1582` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, GetCurrentProccesType());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:3388` — Stream/string write into buffer (picon); verify length clamp. | `sprintf(picon, "%s\\%s", "Icons", pSelectedSpell->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:3390` — Stream/string write into buffer (picon); verify length clamp. | `sprintf(picon, "%s\\%s", "Icons",`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:3393` — Stream/string write into buffer (picon); verify length clamp. | `sprintf(picon, "%s\\icon_hud_default_magic.dds", "Icons");`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/PlayerCharacter.cpp:4446` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, GetCurrentProccesType());`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:6547` — Fixed 255/256-slot array; check mod/slot index bounds. | `char acText[256];`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:6568` — Stream/string write into buffer (acText); verify length clamp. | `sprintf(acText, "%s%s?", (UInt8)pweapon->GetWeaponType() == WEAPON_MARKSMAN_BOW ? sPoisonBowConfirmMessage.uValue.str : `
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:6585` — Stream/string write into buffer (acText); verify length clamp. | `sprintf(acText, "%s %s", pName ? pName->GetFullName() : "", pSuffix);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:7755` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, "\n");`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:7844` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, "%s %s %s %s by %d.\n", pstring, sYour.String(), pskill->GetSkillName(), sSkillDecreased.String(), -iam`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:7846` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, "%s %s %s %s by %d.\n", pstring, sYour.String(), pskill->GetSkillName(), sSkillIncreased.String(), iamo`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:8325` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, "%s %s %s.  %s", sYour.String(), apSkill->GetSkillName(), sSkillIncreased.String(), sMeditate.String())`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:8336` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, "%s %s %s.", sYour.String(), apSkill->GetSkillName(), sSkillIncreased.String());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9142` — Stream/string write into buffer (defaultAnim); verify length clamp. | `sprintf(defaultAnim, "%s", TESModel::GetModel(pBase));`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9146` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash, "\\Idle.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9148` — Stream/string write into buffer (defaultAnim); verify length clamp. | `sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s", "Meshes", defaultAnim);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9153` — Stream/string write into buffer (defaultAnim); verify length clamp. | `sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s\\%sIdle.KF", "Meshes", defaultAnim, animWeaponInfo[n]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9157` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pPath, TESModel::GetModel(pBase));`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9161` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(pfound + 1, "%sIdle.KF", animWeaponInfo[n]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9165` — Stream/string write into buffer (defaultAnim); verify length clamp. | `sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s\\%sTorchIdle.KF", "Meshes", defaultAnim, animWeaponInfo[n]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9169` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pPath, TESModel::GetModel(pBase));`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9173` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(pfound + 1, "%sTorchIdle.KF", animWeaponInfo[n]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9594` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, sNoFastTravelCombat.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9601` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, sNoFastTravelAlarm.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9618` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, sFastTravelNoTravelHealthDamage.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9627` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, sNoFastTravelScriptBlock.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:9648` — Stream/string write into buffer (pstring); verify length clamp. | `sprintf(pstring, sNoFastTravelCell.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10137` — Stream/string write into buffer (acPath); verify length clamp. | `sprintf(acPath, "%sLevelUpData_1.txt", sTrackLevelUpPath.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10220` — Stream/string write into buffer (acSpell); verify length clamp. | `sprintf(acSpell, "%s (%08X),", pSpell->TESFullName::GetFullName(), pSpell->GetFormID());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10367` — Stream/string write into buffer (picon); verify length clamp. | `sprintf(picon, "%s", apNewItem->GetOwner()->GetTextureName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10370` — Stream/string write into buffer (picon); verify length clamp. | `sprintf(pfile, "%s\\%s", "Icons", picon);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10380` — Stream/string write into buffer (pfile); verify length clamp. | `sprintf(pfile, "%s", apNewItem->GetOwner()->GetTextureName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10383` — Stream/string write into buffer (picon); verify length clamp. | `sprintf(picon, "%s\\%s", "Icons", pfile);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10452` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "%s (%s%d): advances: %d, usage %.2f/%.2f", ActorValue::GetActorValueName((ActorValue::Index)uiSkill), p`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10457` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "Major Skills Advanced: %d/%d", pPlayer->iSkillAdvanceCount, iLevelUpSkillCount.uValue.i);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10478` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "Advancement #%d", iAdvancements - i);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10483` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "%s: %d", ActorValue::GetActorValueName((ActorValue::Index)uiAttribute),`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10491` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "Combat: %d", pPlayer->iSpecializationCount[0]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10494` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "Magic: %d", pPlayer->iSpecializationCount[1]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/PlayerCharacter.cpp:10497` — Stream/string write into buffer (acLine); verify length clamp. | `sprintf(acLine, "Stealth: %d", pPlayer->iSpecializationCount[2]);`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11192` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapEnglish[0x100] = { 0, 27, 49, 50, 51, 52, 53, 54, 55, 56, 57, 48, 45, 61, 8, 9, 113, 119, 101, 114, 116`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11194` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapEnglishShift[0x100] = { 0, 27, 33, 64, 35, 36, 37, 94, 38, 42, 40, 41, 95, 43, 8, 9, 81, 87, 69, 82, 84`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11196` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapGerman[0x100] = { 0, 27, 49, 50, 51, 52, 53, 54, 55, 56, 57, 48, 223, 180, 8, 9, 113, 119, 101, 114, 11`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11198` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapGermanShift[0x100] = { 0, 27, 33, 34, 167, 36, 37, 38, 47, 40, 41, 61, 63, 96, 8, 9, 81, 87, 69, 82, 84`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11200` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapFrench[0x100] = { 0, 27, 38, 233, 34, 39, 40, 45, 232, 95, 231, 224, 41, 61, 8, 9, 97, 122, 101, 114, 1`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11202` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapFrenchShift[0x100] = { 0, 27, 49, 50, 51, 52, 53, 54, 55, 56, 57, 48, 176, 43, 8, 9, 65, 90, 69, 82, 84`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11204` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapSpanish[0x100] = { 0, 27, 49, 50, 51, 52, 53, 54, 55, 56, 57, 48, 39, 161, 8, 9, 113, 119, 101, 114, 11`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11206` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapSpanishShift[0x100] = { 0, 27, 33, 34, 183, 36, 37, 38, 47, 40, 41, 61, 63, 191, 8, 9, 81, 87, 69, 82, `
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11208` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapItalian[0x100] = { 0, 27, 49, 50, 51, 52, 53, 54, 55, 56, 57, 48, 39, 236, 8, 9, 113, 119, 101, 114, 11`
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.cpp:11210` — Fixed 255/256-slot array; check mod/slot index bounds. | `UInt8 g_aucKeyMapItalianShift[0x100] = { 0, 27, 33, 34, 163, 36, 37, 38, 47, 40, 41, 61, 63, 94, 8, 9, 81, 87, 69, 82, 8`

