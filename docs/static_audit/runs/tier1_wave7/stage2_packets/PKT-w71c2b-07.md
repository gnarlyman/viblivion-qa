## EVIDENCE_PACKET: PKT-w71c2b-07

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-07`
- **Source Leads:** `L-w7-1c2b-14`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:10166-10265` (`Actor::FindASpellToUse`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `MEDIUM-HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from all `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::FindASpellToUse()` (`Actor.cpp:10166-10265`) calls `EffectItem* peffectitem = pspell->GetCostliestEffect((MagicSystem::Range)3, false);` (`10206`) and unconditionally dereferences `peffectitem` (`peffectitem->GetEffectSetting()->data.iMagicSchool` or `peffectitem->data.iRange`) in all 9 non-`POTYPE_SPELL` switch cases (`10214, 10218, 10222, 10226, 10230, 10234, 10238, 10242, 10258`) with no `if (!peffectitem)` guard.
- **Violated Invariant:** `EffectItemList::GetCostliestEffect()` (`EffectItemList.cpp:152-177`) returns `0` (`nullptr`) whenever a `SpellItem` has zero effect items (`plist->IsEmpty()`) or all of its effects are disabled (`IsDisabled()`). `Actor::CheckCast()` (`Actor.cpp:5035-5115`) returns `true` for a 0-effect `SpellItem` on any NPC (cost `0.0f <= magicka`, `this != pPlayer` skips `GetAssociatedSkill()`, and the empty effect loop does not reject empty spells). Moreover, `Actor.cpp:11679` (`FindASpellToUse(POTYPE_SPELL_SELF, MagicSystem::RESTORE_HEALTH, 0)`) passes `abCheckCast = false`, bypassing `CheckCast` altogether for racial/leveled spells. Any NPC carrying a 0-effect mod spell—or any vanilla spell emptied via integrated x64 OBSE `RemoveAllEffectItems`—crashes immediately with `0xC0000005` when `FindASpellToUse` runs (e.g., combat heal / invisibility / water-breathing / UseMagic package).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:10201-10261
    for (BSSimpleList<SpellItem*>* pAlltemp = pallSpells; pAlltemp && pAlltemp->m_item; pAlltemp = pAlltemp->m_pkNext)
    {
        if (pAlltemp && pAlltemp->m_item)
        {
        SpellItem* pspell = pAlltemp->m_item;
        EffectItem* peffectitem = pspell->GetCostliestEffect((MagicSystem::Range)3, false);
        EffectItemList* plist = pspell;
        switch (eSpellType)
        {
        case POTYPE_SPELL:
            pspells->AddHead(pspell);
            break;
        case POTYPE_SPELL_MYSTICISM:
            if (peffectitem->GetEffectSetting()->data.iMagicSchool == MagicSystem::MYSTICISM)
                pspells->AddHead(pspell);
            break;
        ...
        case POTYPE_SPELL_SELF:
            if (peffectitem->data.iRange != 0)
                break;
            ...
            break;
        case POTYPE_SPELL_TOUCH:
            if (peffectitem->data.iRange == 1)
                pspells->AddHead(pspell);
            break;
        }
        }
    }

// src/TESShared/Magic/EffectItemList.cpp:152-177
EffectItem* EffectItemList::GetCostliestEffect(MagicSystem::Range aeRange, bool abAreaOnly)
{
    EffectItem* pcostliestItem = 0;
    EffectItemList* plist = this;
    if (plist->IsEmpty())
        return 0;
    SInt32 imaxCost = -1;
    for (; plist; plist = static_cast<EffectItemList*>(plist->m_pkNext))
    {
        EffectItem* pitem = plist->m_item;
        SInt32 ithisCost = (SInt32)pitem->GetCost(0);
        if (pitem->GetEffectSetting()->IsDisabled())
            continue;
        ...
    }
    return pcostliestItem;
}

// src/Oblivion/AI/Actor.cpp:5035-5115 (Actor::CheckCast — returns true for 0-effect NPC spell)
    if (this != pPlayer || !pPlayer->IsGodMode())
    {
        bsilenced = GetActorValue(ActorValue::SILENCE) > 0;
        brangedUnderwater = (IsSwimming() && puseSpell) ? puseSpell->HasTargetEffect() : false;
        float cost = GetSpellCost(puseSpell);
        benoughMagicka = cost <= (abUseBaseMagicka ? (double)GetBaseActorValue(ActorValue::MAGICKA) : (double)GetActorValue(ActorValue::MAGICKA));
        if (this == pPlayer && puseSpell->GetSpellType() != MagicSystem::POWER && puseSpell->GetSpellType() != MagicSystem::LESSER_POWER)
            bskillCheck = GetSkillLevel(puseSpell->GetAssociatedSkill()) >= (SInt32)puseSpell->GetLevel();
    }
    ...
    case MagicSystem::SPELL:
    case MagicSystem::POISON:
        return benoughMagicka && bskillCheck && !bsilenced && !bmultipleBoundEffects && !brangedUnderwater;

// src/OBSE/Commands_Magic.cpp:1297, 2453 (native x64 OBSE console command)
static bool Cmd_RemoveAllEffectItems_Execute(COMMAND_ARGS)
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004` / Scope Precision:**
  - Note on drill-down question: `HighProcess::GetLeveledSpells()` (`HighProcess.cpp:687-725`) caches and returns `this->pLeveledSpellList`, so `Actor::FindASpellToUse` (`Actor.cpp:10190`) does **not** leak `pleveledSpells`.
  - Zero-effect `SpellItem` records are trivially reachable both from modded `.esp` placeholder spells and at runtime via native x64 OBSE `RemoveAllEffectItems`, and pass `Actor::CheckCast()` on NPCs (plus `Actor.cpp:11679` passes `abCheckCast = false`). Note `MagicMenu.cpp:1031` and `OBSE/Commands_Player.cpp:204` explicitly guard `GetCostliestEffect(...) != nullptr`, proving empty spells are an expected edge case.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp` — uses integrated OBSE `RemoveAllEffectItems`).
- **Steps:** Select any loaded non-essential NPC (e.g. a guard or bandit) and execute in console:
  ```
  eval RemoveAllEffectItems 00000136
  prid <npc_refid>
  addspell 00000136
  modav health -50
  startcombat player
  ```
  (Alternatively, damage an NPC with a 0-effect spell from a minimal `.esp` so combat healing calls `Actor.cpp:11679` -> `FindASpellToUse(POTYPE_SPELL_SELF, RESTORE_HEALTH, 0)`.)
- **Oracle:** Deterministic `0xC0000005` null dereference at `Actor.cpp:10242` (`peffectitem->data.iRange`) in `Actor::FindASpellToUse`. Fix: `if (!peffectitem || !peffectitem->GetEffectSetting()) continue;` immediately after line `10206` (and check `pList->m_item && pList->m_item->GetEffectSetting()` at line `10253`).
