# S-154: CombatController::InitLoadGame retains unresolved CombatMagicItem wrappers with null pMagicItem after plugin removal

| Field | Value |
|---|---|
| **ID** | `S-154` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-003` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
When loading a mid-combat save after removing a plugin that supplied a cached spell, potion, scroll, or disease, `CombatMagicItem::InitLoadGame` (`src/Oblivion/AI/CombatController.cpp:707-713`) resolves `pMagicItem` to `nullptr` via `MagicItem::GetMagicItemByNumericID` (`MagicItem.cpp:85`). Unlike `pTargetList` (`:1630-1652`), `CombatController::InitCombatMagicItemList` (`:1605-1612`) and `CombatController::InitLoadGame` (`:1660-1684`) fail to delete and unlink/zero `CombatMagicItem` wrappers whose `pMagicItem == nullptr` across `pRangeMagicItems`, `pMeleeMagicItems`, `pRestoreMagicItems`, `pBackupBuffItems`, `pChosen*`, and `pDiseaseMagic`. Subsequent combat ticks (`MonitorBuff:4519`, `MonitorBuffs:1762`, `ChooseRestorativeSpell:3471`, `ShouldCastHostile:4320`) and saves (`SaveCombatItem:700`, `CombatMagicItem::SaveGame:8448`) dereference null `pMagicItem` (`0xC0000005`).

## Chronological Witness (`T0..Tk`)
- `T0` (`CombatController.cpp:1660-1684`): Save mid-combat while an NPC `CombatController` holds a plugin magic item, then disable that `.esp` and load the save.
- `T1` (`CombatController.cpp:712`): `CombatMagicItem::InitLoadGame` sets `pMagicItem = nullptr`.
- `T2` (`CombatController.cpp:1605-1612,1663-1684`): Wrapper remains live in `pChosen*` / `p*MagicItems`.
- `T3` (`CombatController.cpp:4519,3471,8448`): Next combat update or `save` dereferences `pMagicItem == nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Give an NPC a custom `.esp` buff/restore spell, start combat, `save`, disable the `.esp`, reload in `Oblivion64.exe --guard-heap 1`, let combat tick, and `save`.
- **Confirming Oracle:** Deterministic `0xC0000005` null dereference in `MonitorBuff`, `ChooseRestorativeSpell`, or `CombatMagicItem::SaveGame`.

## Proposed Fix & Ripple Surface
- Prune and `delete` any `CombatMagicItem` whose `pMagicItem == nullptr` (or whose `pEnchantedItem` failed resolution for enchanted items) in `InitCombatMagicItemList` and zero/delete unresolved `pChosen*` and `pDiseaseMagic` slots before `FindCombatMagicItem` runs in `CombatController::InitLoadGame`.

- **Audit Unit / Packet:** `AU-1C-4-1` / `PKT-w81c4cc-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
