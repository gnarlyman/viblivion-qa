## Classification
- **Domain:** Game Issue — AI/Combat/Physics (Vanilla null-pointer dereference in AI spell selection)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `MEDIUM`

## Root Cause
`Actor::FindASpellToUse` (`src/Oblivion/AI/Actor.cpp:10206-10258`) calls `EffectItem* peffectitem = pspell->GetCostliestEffect((MagicSystem::Range)3, false);` and dereferences `peffectitem` without a null check in all 9 non-`POTYPE_SPELL` cases (6 magic schools + `TARGET`/`SELF`/`TOUCH`). `EffectItemList::GetCostliestEffect` (`EffectItemList.cpp:155-156`) returns `nullptr` when a spell's `EffectItem` list is empty (via integrated OBSE `RemoveAllEffectItems`/`RemoveNthEffectItem` or a modded `.esp` 0-effect `SPEL` form), and `Actor::CheckCast` does not filter out 0-effect NPC spells (while `Actor.cpp:11679` also passes `abCheckCast = false`).

## Standalone Reproduction (`Oblivion64.exe`)
From any save near an NPC `<A>`, run in console:
1. `eval RemoveAllEffectItems 00000136`
2. `<A>.addspell 00000136`
3. `<A>.modav health -50`
4. `<A>.startcombat player`
Close console -> `0xC0000005` null dereference in `Actor::FindASpellToUse` (`Actor.cpp:10214-10258`).

## Proposed Fix
In `Actor::FindASpellToUse`, skip non-`POTYPE_SPELL` filtering when `peffectitem == nullptr` (and guard `peffectitem->GetEffectSetting() != nullptr` in the 6 school cases).

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2b-07` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
