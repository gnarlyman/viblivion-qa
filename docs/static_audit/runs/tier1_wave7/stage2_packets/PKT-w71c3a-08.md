## EVIDENCE_PACKET: PKT-w71c3a-08

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-08`
- **Source Lead(s):** `L-w7-1c3a-09`
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::SetSelectedSpell` (`src/Oblivion/AI/PlayerCharacter.cpp:3378-3400`), `PlayerCharacter::Preload1stPersonAnimsFileList` (`src/Oblivion/AI/PlayerCharacter.cpp:595-603`), `EffectItemList::GetCostliestEffect` (`src/TESShared/Magic/EffectItemList.cpp:152-177`)
- **Line Shifts vs Stage-1:** `595-603, 3378-3400` (Stage-1 `586-594, 3369-3391`).
- **Open PR / Dedup Status:** `NONE` (distinct from `G-166` `MagicShaderHitEffect` and `S-93` `InventoryChanges`).

### (2) Defect Claim & Violated Invariant
Two fixed-buffer stack overflows plus a deterministic null dereference in `PlayerCharacter`:
1. **`PlayerCharacter::SetSelectedSpell` (`:3386-3393`) — Null Deref + `/GS` Stack Buffer Overflow:**
   - Calls `pSelectedSpell->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName()` without checking `GetCostliestEffect(...) != nullptr`. `EffectItemList::GetCostliestEffect` (`EffectItemList.cpp:152-177`) returns `0` whenever a spell/scroll has an empty `EffectItemList` or all-disabled effects. Callers `TESScriptFunctions.cpp:761,8927`, `QuickKeysMenu.cpp:1111,1283`, `SetSelectedScroll:3416`, and `InitLoadGame:2689` do NOT pre-check `GetCostliestEffect()` -> deterministic null read AV (`0xC0000005`).
   - Formats `"%s\\%s"` with `"Icons"` + `GetTextureName()` via unbounded `sprintf` into `char picon[MAX_PATH]` (260 bytes). Any modded `MGEF` `ICON` path > 253 bytes overflows `picon[260]` and triggers `/GS` stack smash (`0xC0000409`).
2. **`PlayerCharacter::Preload1stPersonAnimsFileList` (`:595-603`) — `/GS` Stack Buffer Overflow:**
   - Copies `sFirstPersonSkeleton.uValue.str` via unbounded `strcpy` into `char p1stPersonAnimsDirectory[0x104]` (260 bytes) and then `strcpy(pslash + 1, "IdleAnims")` (10 bytes). Any `Oblivion.ini` `sFirstPersonSkeleton` >= 260 bytes (or with final `\` at offset >= 250) overflows the stack buffer at startup (`Main.cpp:5045`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:3378-3400 (PlayerCharacter::SetSelectedSpell)
void PlayerCharacter::SetSelectedSpell(MagicItem* apSelectedSpell)
{
    MagicItem* pOld = pSelectedSpell;
    if (pOld == apSelectedSpell)
        return;
    if (pOld)
        pOld->Unload(1);
    pSelectedSpell = apSelectedSpell;
    char picon[MAX_PATH];
    if (pSelectedSpell)
        sprintf(picon, "%s\\%s", "Icons", pSelectedSpell->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName());
    else if (MagicSystem::GetDefaultPlayerSpell())
        sprintf(picon, "%s\\%s", "Icons",
            MagicSystem::GetDefaultPlayerSpell()->GetCostliestEffect((MagicSystem::Range)3, false)->GetEffectSetting()->GetTextureName());
    else
        sprintf(picon, "%s\\icon_hud_default_magic.dds", "Icons");
    Interface::SetHUDMagicIcon(picon);
    if (pSelectedSpell)
        pSelectedSpell->Preload(0);
    ReviseTelekinesisSelected();
    ResetMagicCastSound();
}

// src/TESShared/Magic/EffectItemList.cpp:152-177 (EffectItemList::GetCostliestEffect)
EffectItem* EffectItemList::GetCostliestEffect(MagicSystem::Range aeRange, bool abAreaOnly)
{
    EffectItem* pcostliestItem = 0;
    EffectItemList* plist = this;
    if (plist->IsEmpty())
        return 0;
    ...
    return pcostliestItem;
}

// src/Oblivion/AI/PlayerCharacter.cpp:595-603 (PlayerCharacter::Preload1stPersonAnimsFileList)
void PlayerCharacter::Preload1stPersonAnimsFileList()
{
    char p1stPersonAnimsDirectory[0x104];
    strcpy(p1stPersonAnimsDirectory, sFirstPersonSkeleton.uValue.str);
    char* pslash = strrchr(p1stPersonAnimsDirectory, '\\');
    if (pslash)
        strcpy(pslash + 1, "IdleAnims");
    pIdleManager->AddRootIdleArray(p1stPersonAnimsDirectory);
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-004`:** Checked all 27 callers of `SetSelectedSpell`: while `MagicMenu.cpp:1031` and `OBSE/Commands_Player.cpp:204` guard `GetCostliestEffect`, `TESScriptFunctions.cpp:761,8927`, `QuickKeysMenu.cpp:1111,1283`, `SetSelectedScroll:3416`, and `InitLoadGame:2689` do NOT. Neither `SetSelectedSpell` nor `Preload1stPersonAnimsFileList` bounds-checks string length.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. **Repro A (Null Deref):** Load a minimal `.esp` containing a `SPEL` record with 0 `EFIT` subrecords; run `player.addspell <spellID>` then open QuickKeys/script `SelectSpell` (or `player.addspell` on a spell with empty effect list and invoke `SetSelectedSpell` via `TESScriptFunctions`). Expect immediate `0xC0000005` null read AV at `PlayerCharacter.cpp:3388`.
2. **Repro B (`/GS` Stack Overflow):** Set `sFirstPersonSkeleton` in `Oblivion.ini` to a 280-char path (or load a `.esp` overriding an `MGEF` `ICON` path to 260 chars and select a spell with that effect). Expect immediate `0xC0000409` `/GS` security cookie abort.

---
