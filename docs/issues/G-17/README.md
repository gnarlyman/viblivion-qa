# ~~G-17 (`P2`): `EffectItemList` / `MagicItem` `ENIT` 3-Byte Uninitialized Struct Tail Padding Written to `.ess` `created_forms`~~

| Field | Value |
|---|---|
| **ID** | `G-17` |
| **Domain** | Game Issue |
| **Category / Title** | Save Determinism / Uninitialized Tail Padding (`ENIT`/`SPIT`) |
| **Status** | ~~**MERGED ON `main` (PR #52 (`1bebe6c`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Zero-initialized magic data structs (`AlchemyItem`/`IngredientItem`/`EnchantmentItem`/`SpellItem`/`EffectItem`) plus `ExtraDataList` `XLOC`/`XESP`; `00 00 00` tails verified (`V#848`/`V#852`/b28 `V#995`)

## Evidence & References

[PR #52](https://github.com/new-coke/viblivion/pull/52) (`fix/save-struct-padding-zero-init`) / `V#848`, `V#852`, `V#995`

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-17 (`P2`): `EffectItemList` / `MagicItem` `ENIT` 3-Byte Uninitialized Struct Tail Padding Written to `.ess` `created_forms`
- **Domain & Classification:** **Game Issue** (`viblivion`) — *64-bit / Save Serialization Determinism (`TESShared/Magic`)*
- **Status:** **OPEN UPSTREAM — [PR #52](https://github.com/new-coke/viblivion/pull/52) (`fix/save-struct-padding-zero-init`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - [AlchemyItem.h:14-18, 79-83](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/AlchemyItem.h#L14-L18) (`AlchemyItemData` / `IngredientItemData`: `SInt32 iCostOverride; UInt8 iFlags;` -> `GetDataSize() == 8` at [AlchemyItem.cpp:129](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/AlchemyItem.cpp#L129)), [EnchantmentItem.h:19-25](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/EnchantmentItem.h#L19-L25) (`GetDataSize() == 0x10` at [EnchantmentItem.cpp:123](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/EnchantmentItem.cpp#L123)), [SpellItem.h:12-18](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/SpellItem.h#L12-L18) (`GetDataSize() == 0x10` at [SpellItem.cpp:120](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/SpellItem.cpp#L120)), and [EffectItem.h:30-36](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/EffectItem.h#L30-L36) / [EffectItem.cpp:146-151](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/EffectItem.cpp#L146-L151) (`ScriptEffectSaveData` via `_alloca`) each end with `UInt8 iFlags` / `bool bHostile` followed by **3 bytes of uninitialized struct tail padding**. While ESM/save loading runs `memset(GetData(), 0, GetDataSize())` ([MagicItemObject.cpp:82](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/MagicItemObject.cpp#L82), [MagicItemForm.cpp:92](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/MagicItemForm.cpp#L92)), player-created potions (`new AlchemyItem()` in [AlchemyMenu.cpp:53, 903](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Menus/AlchemyMenu.cpp#L903)), enchantments, and custom spells only initialize named fields without zeroing `data`, so [MagicItemObject::Save](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/MagicItemObject.cpp#L44) / [MagicItemForm::Save](https://github.com/new-coke/viblivion/blob/main/src/TESShared/Magic/MagicItemForm.cpp#L54) -> [TESSaveLoadGame::SaveCreatedBaseObjects](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TESSaveLoadGame.cpp#L2209-L2286) writes 3 uninitialized heap bytes in `ENIT`/`SPIT` into `.ess` `created_forms`.
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`v0.0.3` / `origin/main` `a290bba`), craft a custom potion via Alchemy (or custom enchantment/spell), and run `save test_enit`.
  2. Inspect the `ALCH` / `ENCH` record's `ENIT` subrecord inside `.ess` `created_forms` -> the 3 tail padding bytes (`+5..+7` in 8-byte `ALCH` `ENIT`, or `+13..+15` in 16-byte `ENCH`/`SPEL` `ENIT`/`SPIT`) contain non-deterministic uninitialized heap garbage instead of `0x000000`.
- **Local Fix & Verification (`be7e74e`, No PR Opened):** Zero-initialized data structs in `AlchemyItem.cpp`, `IngredientItem.cpp`, `EnchantmentItem.cpp`, `SpellItem.cpp`, and `ScriptEffectSaveData` in `EffectItem.cpp`. Verified on `V#848`, `--guard-heap 2` `V#852`, and `b28` `s_crafting_spellmaking_enchant_sigil` (`V#995`): all `ALCH`/`ENCH`/`SPEL` `ENIT`/`SPIT` 3-byte tails in `.ess` `created_forms` are **`00 00 00`** (vs `b16` `V#752` heap garbage `00 4F 00` / `01 00 00`, [08_g09_g12_g17_g18_g25_memory_x64.png](<artifacts_root>/artifacts/resolution_evidence/08_g09_g12_g17_g18_g25_memory_x64.png)).
