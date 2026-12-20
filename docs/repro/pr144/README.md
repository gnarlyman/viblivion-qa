# PR #144 Save Corruption, Cross-Save Reload & Inventory Count Repros

Standalone copy-pasteable in-engine `@repro` scripts and corrupt-ESS fixture tooling covering [`new-coke/viblivion#144`](https://github.com/new-coke/viblivion/pull/144) (`c637fb02` -> `ea1a7177`).

Run any `.txt` script directly inside unshimmed `Oblivion64.exe` (built with `#104`) by copying the file contents and pasting into the console (`~`, `Ctrl+V`), or via `repro <path>`. Scripts intentionally use console `save` / `load` commands rather than `F9` key taps so `Repro::OnWorldReplaced()` treats each world transition as script-owned.

| Script / Tool | Coverage |
|---|---|
| [`1_moved_npc_cross_save_reload.txt`](1_moved_npc_cross_save_reload.txt) | Cross-save outgoing numeric ID table resolution (`outgoingIDs`) for moved nonpersistent Highwayman `000C5362` across `Tamriel (-7, 19)` -> `(-10, 19)` in both `TESSaveLoadGame::LoadGame` (`west -> dest`) and `RevertCurrentChanges` (`west -> here`) |
| [`2_headtrack_and_disposition_reload_churn.txt`](2_headtrack_and_disposition_reload_churn.txt) | `ExtraDataList::SetHeadTrackTargetExtra(nullptr)` `0x4F` set/clear reload churn around live merchant `0001D20A` (`ICMarketDistrictThreeBrothersTradeGoods`), cross-save disposition separation (`+25` alternating reloads), and living checkpoint recovery |
| [`3_dropped_weapon_and_zero_delta_count.txt`](3_dropped_weapon_and_zero_delta_count.txt) | `InventoryChanges::GetObjectCount` (`0x00486A1A`) zero-base + zero-delta `ExtraLeveledItem` (`plevelextra != nullptr`) tombstone count after death-dropping deterministic `LVLI` weapons (`0001466D` -> `000872A9` `DremoraBow1Light` across all player levels; `000C80FE` `Jalbert` -> `00019171` `WeapIronDagger` at level 1) + `save`/`load` round-trip |
| [`4_save_overwrite_backup_and_reject_guards.txt`](4_save_overwrite_backup_and_reject_guards.txt) | Staged `.pending` / `.rollback` save overwrite and multi-generation `.bak` rotation (`iSaveGameBackupCount=3`) across 4 overwrites of `pr144_rot_slot` and mid-series checkpoint rollback |
| [`make_pr144_corrupt_save_fixtures.py`](make_pr144_corrupt_save_fixtures.py) | Deterministic generator for 14 negative/edge-case `.ess` (and optional `.obse`) fixtures covering PR #144 Round-1, `ea1a7177` early-reject guards, and Round-2 `ReadSaveGameData` / `GetSaveGameData` edge cases, verified by `tests/test_pr144_save_fixtures.py` |

## Corrupt & Edge-Case `.ess` Fixtures (`make_pr144_corrupt_save_fixtures.py`)

Generate all 14 deterministic fixtures into your Oblivion `Saves` directory:

```powershell
python docs/repro/pr144/make_pr144_corrupt_save_fixtures.py --out-dir "$env:USERPROFILE\Documents\My Games\Oblivion\Saves"
```

Pass `--with-obse` to also emit matching 16-byte synthetic `.obse` co-save headers next to each `.ess`.

### Standalone `Oblivion64.exe` Verification

1. Load any healthy save (or start a new game) so live session state (position, inventory, HP/quest state) is established.
2. Open the console (`~`) and run `load <fixture_stem>` for each negative fixture below; verify the load is rejected cleanly and the live session remains intact without crashing or corrupting state.
3. For `truncated_player_data.ess` and `tiny_isize_heap_overread.ess`, also open `LoadMenu` / `SaveMenu` and hover the entries to exercise `GetSaveGameData` -> `ReadSaveGameData`.

| Fixture | Mutation | `TESSaveLoadGame` Guard / Round-2 Edge Case | Expected Standalone Behavior |
|---|---|---|---|
| `zero_numeric_offset.ess` | `formIdsOffset = 0` | `LoadGame` early abort before `CleanupMaps()` | `load zero_numeric_offset` rejected; live session preserved |
| `zero_plugin_count.ess` | `pluginsNum = 0` | `LoadPluginList` `!savedCount` rejection | `load zero_plugin_count` rejected; live session preserved |
| `empty_plugin_name.ess` | First plugin length byte `= 0` | `LoadPluginList` `!ilength` rejection | `load empty_plugin_name` rejected; live session preserved |
| `truncated_plugin_name.ess` | Truncated mid-way through first plugin name | `LoadPluginList` short-read rejection | `load truncated_plugin_name` rejected; live session preserved |
| `embedded_null_plugin_name.ess` | Embedded `\x00` inside first plugin name | `LoadPluginList` `memchr(pfileName, 0, ilength)` rejection | `load embedded_null_plugin_name` rejected; live session preserved |
| `missing_plugin_warning.ess` | Appends `MissingQA.esp`, shifts `formIdsOffset` by `+14` | F9 `bDisplayMissingContentDialogue` missing-plugin path (structurally valid save) | Prompts/warns for missing `MissingQA.esp` when dialogue enabled |
| `oob_index_eq_table_size.ess` | `CHANGE_REFR_MOVE` cell index `= formIdsNum` | `index < ids.m_uiSize` off-by-one bounds guard | Out-of-bounds iref rejected/clamped safely without OOB read |
| `truncated_header_10b.ess` | First 10 bytes (`b"TES4SAVEGA"`) | `LoadHeader` `Read(pheaderString, 12) != 12` (`ea1a7177`) | `load truncated_header_10b` rejected; live session preserved |
| `truncated_header_before_isize.ess` | First 34 bytes (stops right before `isize`) | `LoadHeader` `ReadFile(apFile, &isize, 4) != 4` (`ea1a7177`) | `load truncated_header_before_isize` rejected; live session preserved |
| `truncated_player_data.ess` | Valid 38-byte header with original `isize`, truncated at `38 + isize // 2` | `LoadGame` `isize > fileSize - pNewFile->Tell()` & `ReadSaveGameData` `ReadFile(...) != aiSize` (`ea1a7177`); **Round-2:** `GetSaveGameData` leaves stack strings uninitialized on `ReadSaveGameData` early return | `load truncated_player_data` rejected; hover in `LoadMenu`/`SaveMenu` reproduces Round-2 stack-string bug until fixed |
| `tiny_isize_heap_overread.ess` | Full-length save with `isize` at offset 34 patched to `4` | Passes `LoadGame:1591` (`4 <= fileSize - Tell()`); **Round-2:** `ReadSaveGameData` allocates `CreateBuffer(4)` and `LoadGameData`/`AdvanceBuffer` over-reads `36+` bytes past the 4-byte `g_formHeap` buffer | Hover in `LoadMenu`/`SaveMenu` or `load tiny_isize_heap_overread` reproduces Round-2 heap over-read until fixed |
| `overflow_form_count.ess` | `records_num` (`iformCount` at `form_header_offset + 4`) `= 0x20000000` | `LoadGame` 64-bit `tableStart < dataStart + uint64_t(iformCount) * 12` overflow guard (`ea1a7177`) | `load overflow_form_count` rejected; live session preserved |
| `oob_numeric_id_count.ess` | `formIdsNum` patched to `(len(data) - form_ids_offset) // 4 + 16` | `LoadGame` numeric ID table bounds check `tableStart + 8 + uint64_t(ids) * 4 > len(data)` (`ea1a7177`) | `load oob_numeric_id_count` rejected; live session preserved |
| `oob_world_id_count.ess` | `worldSpacesNum` patched to `0x00100000` | `LoadGame` worldspace ID table bounds check `Tell() + uint64_t(worlds) * 4 > len(data)` (`ea1a7177`) | `load oob_world_id_count` rejected; live session preserved |
