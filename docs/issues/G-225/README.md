**Game Issue** (memory / teardown). Crash while the game closes, not in play. No progress is lost.

**Seen:** `vanilla_new_good`, build 415 (e260a941), 2027-01-01 01:43:31, 10.5 h and several in-process loads after start, right after the game was told to quit. `0xC0000005` at `Oblivion64.exe+0xC2EB8`.
Dump: `F:\ViblivionQA\dumps\kept\vanilla_new_good_051\Oblivion64.exe.3468.dmp`

**Where:** `TES::~TES` (TES.cpp:4999) -> `TESDataHandler::ClearData`, `TESDataHandler.cpp:1951`: `delete item` over `listEnchantmentItems`. The item's first 8 bytes are `0xE`, so the virtual destructor call reads `0x2E`.

**From the dump:** the two newest entries are both stale: their memory was freed and reused by other classes. The other 1,693 are sound `EnchantmentItem`s.

**Likely cause (from reading the source, not yet reproduced):**
1. `SigilStoneMenu.cpp:624-626` and `EnchantmentMenu.cpp:619-629` add the new enchantment to the data handler, but only the new *item* to `m_CreatedBaseObjectsList`.
2. On a load, `DeleteCreatedBaseObjects` calls `pDataHandler->ReleaseForm` only for forms on that list, so the enchantment stays in `listEnchantmentItems`.
3. `LoadCreatedBaseObjects` -> `ClearFormID` -> `DeleteForm` then queues the old enchantment for deletion (same form ID in the save). `RemoveFromDataStructures` only touches the form maps, so the list keeps a dead pointer.

It looks like original behaviour (functions carry PC1.2.1 addresses); to be confirmed. Nothing else in the source reads the enchantment list, so play itself is not affected by this list. I did not find the sigil stone or enchanting step in Brienne's records, so the trigger is unproven.

**To try (game only, not run yet):** use a sigil stone on an item, save, load that save, play until memory is reused, quit to desktop.

**Possible fix:** call `pDataHandler->ReleaseForm(apForm)` in `DeleteForm` before the form ID is cleared, or in `ClearFormID`.

**Update (2027-01-01 — Fixed & Verified, Ready PR on `stack:actor-save`):**
- **Fork PR:** [gnarlyman/viblivion#124](https://github.com/gnarlyman/viblivion/pull/124) (`stack:actor-save`, base `fix/g224-dotrap-null-3d` / `#123`, commit `a90533021f5a07e5e8f283c10dc33b1356863e54`, non-draft, NOT yet integrated into `qa-live-rc15`).
- **Dump confirmation (`Oblivion64.exe.3468.dmp`, Build #415 `e260a941`):** `ClearData` crashed at `Oblivion64.exe+0xC2EB8` (`0xC0000005` reading `0x2E`) on head entry `0x1c18b7b0b70` (`0xE`) of `listEnchantmentItems` (`pDataHandler+0x48`, `pDataHandler` RVA `0x10E81D0`); index 0 (`0x1c18b7a8870`) was reused as `NiRefObject` (`+0x97B850`); the other 1,694 entries were valid `EnchantmentItem`s (`+0x9BB580`). `weye.ess` also contains 5 created `0xFF` `ENCH` records (`0xFF001E9B`, `0xFF0036FB`, `0xFF0036FD`, `0xFF003D55`, `0xFF003E93`).
- **Fix (4 files, +14 lines, `#ifdef VIBLIVION`):**
  - `src/TESShared/TESSaveLoadGame.cpp` (`DeleteForm`): call `pDataHandler->ReleaseForm(apForm)` when `pDataHandler && !pDataHandler->GetClearingData()` before clearing `formID` and queuing deferred deletion.
  - `src/TESShared/TESDataHandler.cpp` (`ReleaseForm`): guard `TESObject*` fallback with `if (!pObjectList || pObject->GetParentList() != pObjectList) return;` so `ReleaseForm` is idempotent (prevents double-decrementing `TESObjectList::lnk_dwCount`).
  - `src/Oblivion/Interface/Menus/SigilStoneMenu.cpp` (`CreateEnchantedItem`) & `src/Oblivion/Interface/Menus/EnchantmentMenu.cpp` (`CreateEnchantment`): register created `EnchantmentItem`s via `AddCreatedBaseObject`.
- **Verification (`s_crafting_spellmaking_enchant_sigil`, `--shim`, headless, 0 console/script errors, `pe-audit ok: true`, `lint.py: 0` problems):**
  - **Before — Build #415 (`qa-live-rc13`), `V#15552`** (`save g225test` / `load g225test`): `listEnchantmentItems` went `1694 -> 1696 -> 1698` (**2 stale freed entries**: `0x2df16dbf9f0`, `0x2df16dc02f0`, reused as `NiBSplineCompTransformInterpolator` `+0xA2A0C0`, then `NiRefObject` `+0x97B850`). Exited `0` in this short run because the reused slots held `NiRefObject` rather than `0xE`.
  - **After — Build #418 (`g225-verify`, `a9053302`), `V#15553`** (`save g225test` / `load g225test`): `1694 -> 1696 -> 1696` (**0 stale entries**, `exit_code=0`, `clean_quit=true`).
  - **After — Build #418 (`g225-verify`, `a9053302`), `V#15554`** (`load weye`): `1694 -> 1696 -> 1694` (**0 stale entries, 0 created `ENCH` retained**, `exit_code=0`, `clean_quit=true`).
