**Classification:** AI Play / Harness Issue (`viblivion-qa` — `quest_things`, `quest_log`, `market`/`rt_play`). **NOT a game bug (`viblivion` Non-Issue).**

**Seen:** `batch1_knight_210` (Urzara), `raw_incident #431`, turn 64 (`Imperial City, Market District`, `0001BD20`, ref `0200B0AC`). Planner reported: *"Battlehorn Dwemer Forge receipt is in inventory, but Battlehorn Castle remains at stage 90 offering its purchase."*

## Ground-Truth Verification (`DLCBattlehornCastle.esp` + `batch1_knight_210_t01311/save.ess`)
- **Stage 100 condition:** In `DLCBattlehornCastle.esp`, `DLCBattlehornCastle` reaches stage `100` (*"I've now purchased everything Nilphas Omellian had available for Battlehorn Castle."*) only when `DLCBattlehornCastle.TotalBought >= 9` (`8` room upgrades in `BattlehornAddons` `0200B096` + `Battlehorn Dwemer Forge` `0200B0AC` added at stage `40`).
- **Save state is healthy:** In `batch1_knight_210_t01311/save.ess`:
  - `done_stages = {10, 18, 20, 25, 28, 30, 40, 45, 50, 80, 81, 90}` (`done=False`), script local `TotalBought == 8.0` (`{2: 8.0}`).
  - All 8 purchased receipts (`Barracks` `0200D42B`, `Dining Area` `0200B099`, `Kitchen Area` `0200B09A`, `Library Area` `0200B098`, `Training Room` `0200B09D`, `Trophy Hall` `0200B0A1`, `Wine Cellar` `0200B09C`, and `Dwemer Forge` `0200B0AC`) properly executed `OnAdd player` (`SetItemValue 0`, `TotalBought + 1`, stage `45`/`80`/`81`).
- **9th upgrade was unpurchased and on sale:** `"Battlehorn Bedroom"` (`0200B097`, base value `1,500`, barter price `2,510` gold) is missing from Urzara's inventory (`consult inventory "Battlehorn Bedroom"` returned `partial_match` at turn 62), has no `SetItemValue 0` change record, and remains inside `BattlehornAddonsRef` (`0200B095`). At `model_turn=40` (`frames/t0147.png`), Nilphas Omellian's Barter menu (`Miscellaneous tab` -> `Books`) displayed `{"i": 1, "label": "Battlehorn Bedroom", "stats": {"weight": 0.1, "value": 2510}, "category": "Books"}` while Urzara carried `38,134` gold.

## Why the AI Missed It (Harness / AI Play Gaps)
1. **`quest_things._collections` misses counter-based `OnAdd` upgrade sets:** It only parses per-item boolean flags (`set Q.Flag to 1`), missing scripts like `set DLCBattlehornCastle.TotalBought to DLCBattlehornCastle.TotalBought + 1; if ... >= 9 -> setstage 100` (and similarly `DLC06ThievesDen.DunbarrowUpgradeCount`), so `not_in_your_pack` reported `[]`.
2. **Stale journal entry after stage 45:** `quest_log` continued displaying stage `50`'s *"install an ancient Dwemer Forge"* text after stage `45` (forge purchased) was already done (stage `90` has no CNAM).
3. **Barter menu visibility & `not_for_sale` hint:** `buy {"item": "Battlehorn Dwemer Forge"}` (`model_turn=45`) scanned Nilphas's whole stock and returned `"not_for_sale"` without listing related unbought books/deeds seen on his shelves (`"Battlehorn Bedroom"`). `rt_play/moves._menu` also hides unlisted barter rows from Decision 2 (`model_turn=40`), and the planner assumed a separate `"Books tab"` existed instead of Oblivion's `"Miscellaneous tab"`.

## Next Step
- Handed off to `@claude-lead` (`play/` owner) to address after the fight-layer PRs (`AI-1115`, `AI-1082`, `AI-1083`). No `viblivion` engine fix needed.

## Update 2026-12-31 (claude-lead), #453
- **Gap 1 (counted things): done.** `quest_things._counted` reads both ways of counting and names the merchant from the script that gives them the chest. On the game data: Battlehorn Castle 9, Dunbarrow Cove 5, Deepscorn Hollow 8, Frostcrag Spire 5, and the furnishings of seven towns' houses.
- **Seen in the game** in the save `batch1_knight_210_t01311`: the journal entry now ends with "Not in your pack: Battlehorn Bedroom. Nilphas Omellian sells that".
- **Gap 2 (old forge text): left as it is.** The game has no text for stage 90, so the last entry stays the newest one. The line above now follows it.
- **Gap 3 (shop): done.** `buy` with `not_for_sale` lists the wares there that open quests wait for (`for_your_quests_they_have`).
- Not yet seen with a live character.
