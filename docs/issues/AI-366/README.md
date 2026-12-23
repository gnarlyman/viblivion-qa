# AI-366: A custom class hid the level counters from the player

**Domain:** AI Play / save reading (`src/vibqa/play/advancement.py`, `src/vibqa/compare/ess_diff.py`)
**Status:** Fixed in the QA working tree, checked on a real save.

## What was wrong

After Shara made her custom class, `advancement.snapshot` returned no class, no major-gain count, no attribute gains and no skill usage. `readiness.level_plan` said `unknown`, so the +5 plan would have run blind. No earlier run had made a custom class, so nothing showed it before.

## Cause

`PlayerCharacter::SaveGame` writes the class ID after the player's name. For the custom class, `TESClass::SaveGame` then adds 52 bytes of data, the class name and a texture name.

- `_class_id` expected the ID and one zero word at the end of the record.
- `_parse_player_achr_tail` looked for the player's name only in the last 128 bytes.

## Fix

- `_custom_class` reads the class, its majors, specialization and favored attributes from the save. `Training.profile` uses them.
- The name search covers the longest custom class block.

## Evidence

`nat_01_d_t00985`, the first save after class selection:

| Field | Before | After |
|---|---|---|
| Class | none | Adventurer, Combat, Strength and Endurance |
| Majors | none | Blade, Conjuration, Heavy Armor, Illusion, Mysticism, Security, Speechcraft |
| Major gains this level | none | 3 of 10 |
| Level plan | `unknown` | Endurance needs 6 more, Willpower 3, Speed 1 |

The same save confirms race Orc (`000191C0`), female, Endurance 65, Willpower 55 and 130 health, which fits The Lady.

Test: `test_a_custom_class_brings_its_majors_from_the_save`.
