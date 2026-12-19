# PR #144 Save Corruption, Cross-Save Reload & Inventory Count Repros

Standalone copy-pasteable in-engine `@repro` scripts and corrupt-ESS fixture tooling covering [`new-coke/viblivion#144`](https://github.com/new-coke/viblivion/pull/144) (`c637fb02`).

Run any `.txt` script directly inside unshimmed `Oblivion64.exe` (built with `#104`) by copying the file contents and pasting into the console (`~`, `Ctrl+V`), or via `repro <path>`. Scripts intentionally use console `save` / `load` commands rather than `F9` key taps so `Repro::OnWorldReplaced()` treats each world transition as script-owned.

| Script / Tool | Coverage |
|---|---|
| [`1_moved_npc_cross_save_reload.txt`](1_moved_npc_cross_save_reload.txt) | Cross-save outgoing numeric ID table resolution (`outgoingIDs`) for moved nonpersistent Highwayman `000C5362` across `Tamriel (-7, 19)` -> `(-10, 19)` in both `TESSaveLoadGame::LoadGame` (`west -> dest`) and `RevertCurrentChanges` (`west -> here`) |
| [`2_headtrack_and_disposition_reload_churn.txt`](2_headtrack_and_disposition_reload_churn.txt) | `ExtraDataList::SetHeadTrackTargetExtra(nullptr)` `0x4F` set/clear reload churn around live merchant `0001D20A` (`ICMarketDistrictThreeBrothersTradeGoods`), cross-save disposition separation (`+25` alternating reloads), and living checkpoint recovery |
| [`3_dropped_weapon_and_zero_delta_count.txt`](3_dropped_weapon_and_zero_delta_count.txt) | `InventoryChanges::GetObjectCount` (`0x00486A1A`) zero-base + zero-delta `ExtraLeveledItem` (`plevelextra != nullptr`) tombstone count after death-dropping deterministic `LVLI` weapons (`0001466D` -> `000872A9` `DremoraBow1Light` across all player levels; `000C80FE` `Jalbert` -> `00019171` `WeapIronDagger` at level 1) + `save`/`load` round-trip |
| [`4_save_overwrite_backup_and_reject_guards.txt`](4_save_overwrite_backup_and_reject_guards.txt) | Staged `.pending` / `.rollback` save overwrite and multi-generation `.bak` rotation (`iSaveGameBackupCount=3`) across 4 overwrites of `pr144_rot_slot` and mid-series checkpoint rollback |
| [`make_pr144_corrupt_save_fixtures.py`](make_pr144_corrupt_save_fixtures.py) | Deterministic generator for negative/edge-case `.ess` (and optional `.obse`) fixtures (`zero_numeric_offset`, `zero_plugin_count`, `empty_plugin_name`, `truncated_plugin_name`, `embedded_null_plugin_name`, `missing_plugin_warning`, `oob_index_eq_table_size`), verified by `tests/test_pr144_save_fixtures.py` |
