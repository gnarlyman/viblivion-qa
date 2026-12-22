## EVIDENCE_PACKET: PKT-w71c3b-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-03`
- **Source Leads:** `L-w7-1c3b-04`, `L-w7-1c3b-06` (buffer overflow sites), `L-w7-1c3b-07`, `L-w7-1c3b-08`, `L-w7-1c3b-15` (`AdvanceSkill` `pstring[500]` site)
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:6568` (`CheckPoisonWeapon`), `:6585` (`PoisonWeapon`), `:7843,7845` (`GoToExteriorJailMarker`), `:8325,8336` (`AdvanceSkill`), `:9141,9146,9148,9152,9156,9159,9163,9167,9170` (`CloneInventory3D`), `:10137,10221` (`ExportProgressData`), `:10356,10359,10367,10370` (`AddQuestStageItem`)
- **Rule / Invariant Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC` | **`HIGH`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct file/functions from `G-166`/`S-14`, `G-174`/`S-51`, `S-43`, `S-52`, `S-58`, `S-68`, `S-72`, `S-78`, `S-93`, `S-98`, `S-103`. Consolidated by shared root cause in `PlayerCharacter.cpp` (following `S-93`/`S-98` precedent).

### (2) Defect Claim & Violated Invariant
- Seven functions in `PlayerCharacter.cpp` perform unbounded `sprintf`/`strcpy` of mod-controlled strings (weapon/poison/spell `FULL` names, skeleton `MODL` paths, quest `ICON` paths, INI `sTrackLevelUpPath`, and localized GMSTs) into fixed-size stack buffers (`256`, `260`, `500`, `2000` bytes) and `FormHeap_Allocate(MAX_PATH)` heap slabs without length checks:
  1. **`CheckPoisonWeapon:6568` (`char acText[256]`) & `PoisonWeapon:6585` (`char acText[260]`):** Overflows on any mod/OBSE-renamed weapon (`>= ~221` B) or poison (`>= ~245` B) concatenated with `sPoisonConfirmMessage`/`sPoisonBowConfirmMessage`/`sQuickKeyUsedString`.
  2. **`GoToExteriorJailMarker:7843,7845` (`char pstring[2000]`):** Calls `sprintf(pstring, "%s %s %s %s by %d.\n", pstring, ...)` inside a loop over up to 10 modified skills — **both** strict C/C++ undefined behavior (overlapping `src == dst` in `sprintf`) **and** unbounded cumulative overflow of `pstring[2000]` under long localized/modded `sYour`/`sSkillDecreased`/`sSkillIncreased` GMSTs (e.g. `10 * ~210` B > 2000 B).
  3. **`CloneInventory3D:9140-9170` (`char defaultAnim[0x104]`, `char searchName[0x104]`, `FormHeap_Allocate(MAX_PATH)`):** Prepends `"Data\\Meshes\\"` (12 B) and appends `"\\TwoHandTorchIdle.KF"` (20 B) onto `TESModel::GetModel(pBase)`, overflowing `searchName[260]` on valid `< MAX_PATH` skeleton paths (`>= 227` B) and overflowing `defaultAnim[260]` / `FormHeap_Allocate(260)` on longer paths.
  4. **`ExportProgressData:10137,10221` (`char acPath[0x104]`, `char acSpell[MAX_PATH]`):** `bTrackLevelUps` defaults to **`true`** (`PlayerCharacter.cpp:365`); `acPath[260]` overflows on `sTrackLevelUpPath >= 243` B, and `acSpell[260]` overflows on any mod spell `FULL >= 248` B when `sTrackLevelUpPath` is writable (also leaks `new BSFile` + 10 KB buffer on every level-up when `!pFile->m_bGood` at `10139-10140`).
  5. **`AddQuestStageItem:10356,10359,10367,10370` (`char picon[0x104]`, `char pfile[0x104]`):** Copies `TESQuest::GetTextureName()` and prepends `"Icons\\"` (6 B), overflowing `char[260]` on any quest `ICON >= 254` B.
  6. **`AdvanceSkill:8325,8336` (`char pstring[500]`):** Unbounded `sprintf` concatenating `sYour`, `apSkill->GetSkillName()`, `sSkillIncreased`, and `sMeditate`.
- **Violated Invariant (`BUFFER_ARITHMETIC`):** Unbounded `sprintf`/`strcpy` into fixed stack/heap buffers triggers deterministic `/GS` stack smash (`0xC0000409`) or heap overwrite (`0xC0000005` under `--guard-heap 1`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:6545-6586 (CheckPoisonWeapon & PoisonWeapon)
void PlayerCharacter::CheckPoisonWeapon(AlchemyItem* apPoison)
{
    char acText[256];
    ...
    pPendingPoison = apPoison;
    sprintf(acText, "%s%s?", (UInt8)pweapon->GetWeaponType() == WEAPON_MARKSMAN_BOW ? sPoisonBowConfirmMessage.uValue.str : sPoisonConfirmMessage.uValue.str, pweapon->GetFullName());
    Interface::CreateMessageMenu(acText, PlayerCharacter::PoisonWeapon, 2, sYes.uValue.str, sNo.uValue.str, 0);
}
void PlayerCharacter::PoisonWeapon()
{
    if (!pPlayer->pPendingPoison)
        return;
    if (Interface::GetMessageMenuResult() == 2)
    {
        char acText[260] = "";
        const char* pSuffix = sQuickKeyUsedString.uValue.str;
        AlchemyItem* pPoison = pPlayer->pPendingPoison;
        TESFullName* pName = dynamic_cast<TESFullName*>((TESForm*)pPoison);
        sprintf(acText, "%s %s", pName ? pName->GetFullName() : "", pSuffix);

// src/Oblivion/AI/PlayerCharacter.cpp:7751,7837-7847 (GoToExteriorJailMarker)
    char pstring[2000];
    ...
    for (SInt32 i = 12; i < 0x21; ++i)
    {
        TESSkill* pskill = pDataHandler->GetSkill(ActorValue::ToArrayIndex(ActorValue::SKILL, (ActorValue::Index)i));
        SInt32 iamount = FloatToInt(fTempUsage[ActorValue::ToArrayIndex(ActorValue::SKILL, (ActorValue::Index)i)]);
        if (iamount > 0 || iamount < 0)
        {
            if (i != 0x1F && i != 0x1E)
                sprintf(pstring, "%s %s %s %s by %d.\n", pstring, sYour.String(), pskill->GetSkillName(), sSkillDecreased.String(), -iamount);
            else
                sprintf(pstring, "%s %s %s %s by %d.\n", pstring, sYour.String(), pskill->GetSkillName(), sSkillIncreased.String(), iamount);
        }
    }

// src/Oblivion/AI/PlayerCharacter.cpp:9138-9170 (CloneInventory3D)
            pInventoryAnimation = new Animation;
            TESForm* pBase = GetObjectReference();
            char defaultAnim[0x104];
            sprintf(defaultAnim, "%s", TESModel::GetModel(pBase));
            char* pslash = strrchr(defaultAnim, '\\');
            if (!pslash)
                return 0;
            strcpy(pslash, "\\Idle.KF");
            char searchName[0x104];
            sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s", "Meshes", defaultAnim);
            BSSimpleList<const char*>* pkfFiles = pModelLoader->BuildFileList(searchName, TESModel::GetModel(pBase), 0);
            *pslash = 0;
            for (SInt32 n = 1; n < 6; n++)
            {
                sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s\\%sIdle.KF", "Meshes", defaultAnim, animWeaponInfo[n]);
                if (FileFinder::pFinder->Exist(searchName, 0, 0, 0xFFFFFFFF))
                {
                    char* pPath = (char*)FormHeap_Allocate(MAX_PATH);
                    strcpy(pPath, TESModel::GetModel(pBase));
                    char* pfound = strrchr(pPath, '\\');
                    if (pfound)
                    {
                        sprintf(pfound + 1, "%sIdle.KF", animWeaponInfo[n]);
                        pkfFiles->Append(pPath);
                    }
                }
                sprintf(searchName, XENON_DATA_ROOT "Data\\%s\\%s\\%sTorchIdle.KF", "Meshes", defaultAnim, animWeaponInfo[n]);
                ...

// src/Oblivion/AI/PlayerCharacter.cpp:365,377,6437-6438,10134-10140,10215-10223 (ExportProgressData)
SettingT<INISettingCollection> bTrackLevelUps("bTrackLevelUps:GamePlay", true);
SettingT<INISettingCollection> sTrackLevelUpPath("sTrackLevelUpPath:GamePlay", "\\\\vault\\TES4\\LevelData\\");
...
    if (bTrackLevelUps.uValue.b)
        ExportProgressData();
...
void PlayerCharacter::ExportProgressData()
{
    char acPath[0x104];
    sprintf(acPath, "%sLevelUpData_1.txt", sTrackLevelUpPath.uValue.str);
    BSFile* pFile = new BSFile(acPath, (BSFile::OpenMode)1, 0x2800, false);
    if (!pFile || !pFile->m_bGood)
        return;
    ...
    for (BSSimpleList<SpellItem*>* pNode = &((TESActorBase*)pBase)->spellList; pNode; pNode = pNode->m_pkNext)
    {
        SpellItem* pSpell = pNode->m_item;
        if (!pSpell)
            continue;
        char acSpell[MAX_PATH];
        sprintf(acSpell, "%s (%08X),", pSpell->TESFullName::GetFullName(), pSpell->GetFormID());
        tempstring.operator+=(acSpell);
    }

// src/Oblivion/AI/PlayerCharacter.cpp:10329-10330,10356-10371 (AddQuestStageItem)
    char picon[0x104];
    char pfile[0x104];
    ...
        sprintf(picon, "%s", apNewItem->GetOwner()->GetTextureName());
        pfile[0] = 0;
        if (picon[0])
            sprintf(pfile, "%s\\%s", "Icons", picon);
    ...
    sprintf(pfile, "%s", apNewItem->GetOwner()->GetTextureName());
    picon[0] = 0;
    if (pfile[0])
        sprintf(picon, "%s\\%s", "Icons", pfile);

// src/Oblivion/AI/PlayerCharacter.cpp:8310,8325,8336 (AdvanceSkill)
        char pstring[500];
        ...
                    sprintf(pstring, "%s %s %s.  %s", sYour.String(), apSkill->GetSkillName(), sSkillIncreased.String(), sMeditate.String());
        ...
            sprintf(pstring, "%s %s %s.", sYour.String(), apSkill->GetSkillName(), sSkillIncreased.String());
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Honesty on `GoToExteriorJailMarker:7843,7845` UCRT behavior:** On Windows x64 MSVC UCRT, `sprintf(pstring, "%s ...", pstring, ...)` reads and rewrites `pstring[0..len-1]` in place before appending, so overlapping `src == dst` alone does not corrupt vanilla short strings under current UCRT (though it remains strict C/C++ UB and trips ASan/fortified CRT); however, the unbounded cumulative write into `pstring[2000]` still deterministically overflows on long GMSTs.
- **Honesty on `pPendingPoison` (`L-w7-1c3b-07` secondary claim):** `PlayerCharacter::Revert` omits clearing `pPendingPoison`, but `TESSaveLoadGame::LoadGame` and `RestoreInitialState` invoke `PlayerCharacter::LoadGame:3139` + `InitLoadGame:2710` which overwrite/resolve `pPendingPoison` before returning to gameplay, and dropping a potion from inventory does not delete its `AlchemyItem` base form — so `pPendingPoison` is NOT claimed as a `PB-001` UAF here.
- **Honesty on `ExportProgressData` `GetRace()`/`GetClass()`:** Player always has race/class by `LevelUp` (`FP-004`, omitted).
- **Primary overflow proof:** `.esp` `FULL`, `MODL`, `ICON`, and `GMST` strings (plus `setini "sTrackLevelUpPath:GamePlay" ...` and OBSE `SetName`) are unconstrained `BSStringT` / `TESModel` / `TESTexture` strings with no length cap at load time; `bTrackLevelUps` is enabled (`true`) by default. None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-ESP repro (`ExportProgressData:10137`):** Launch `Oblivion64.exe`, load any save, open console (`~`), run:
  `setini "sTrackLevelUpPath:GamePlay" "<260-char string>"`
  then `advlevel` (or advance major skills + sleep to trigger `PlayerCharacter::LevelUp`) -> immediate `0xC0000409` `/GS` stack buffer overrun in `PlayerCharacter::ExportProgressData`.
- **Minimal `.esp` repro (`CheckPoisonWeapon:6568` / `AddQuestStageItem:10359`):** Equip a mod weapon with a 240-byte `FULL` name and click any poison in inventory (or run `SetStage` on a mod quest with a 256-byte `ICON` path) -> immediate `0xC0000409` `/GS` crash.

---
