# Restricted Crusader relics loop ready_armor popups, strip fallback armor, dump relics mid-fight, and report false 0% broken gear

**Classification:** AI Play Issue (`viblivion-qa`).

## Seen (`batch1_knight_183` t=18..29, `batch1_knight_185` t=56..70)
After an accidental friendly kill raised `GetPCInfamy >= 2` (`AI-1037`), `Knights.esp` (`ND00SCRIPT`) popped `"unfit to wield the Crusader's Relics"` and unequipped Helm/Cuirass/Boots of the Crusader. With Heavy Armor 100 Master perk, carry weight jumped `+90.0 lb` (`470.2 -> 560.2 / 500.0`). Four compounding bugs followed:

1. **Infinite `ready_armor` loop (`chores.py:1056-1121`, `loot.py:418-445`)**: Modal rejection popups were dismissed with zero quarantine memory, so every subsequent `attack` reopened inventory, clicked all 3 relics, and dismissed 3 popups (22-30s wall-clock gaps while Martin died).
2. **Fallback armor actively stripped (`chores.py:1116-1117`, `ui/inventory.py:258-286`)**: `covered` only counted preferred Heavy Armor pieces, so clicking `Cuirass of the Crusader` unequipped fallback `Glass Cuirass` first before the script stripped the relic back off (`armor_pieces_worn: 4 -> 3`). `InventoryModel` also kept awarding `is_best` to unusable relics, causing `shed.lighten` to drop 3 fallback `Glass Cuirasses` (`183` t=21).
3. **Relics dropped on the battlefield (`shed.py:37-43`, `duel.py:2892`)**: `SCRIPTED` relics with `to_store=True` bypassed `shed._loose`'s `role != "quest"` guard, dumping `Cuirass of the Crusader` and `Mace of the Crusader` onto the ground (`185` t=58).
4. **False `0% condition broken_gear` notice (`session.py:3610-3632`)**: Script-unequipped items were reported broken at `0%` without checking `health == 0`.

## Fix Plan
- Track `restricted_gear` & `relics_unfit` in `UiMemory`; detect Crusader/holy-armor rejection notices and silent wear rejections; exclude restricted gear from `InventoryModel`, `ready_armor`, `ready_weapon`, and `better_carried`.
- Treat any worn off-skill piece as covering its slot when no usable preferred upgrade exists.
- Never drop `SCRIPTED` items in `shed._loose`.
- Check `health == 0` / `broken_items` in `_note_broken_gear`.
