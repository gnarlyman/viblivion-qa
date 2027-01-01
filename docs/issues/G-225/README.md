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
