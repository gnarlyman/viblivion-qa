# AI-Housing · Player housing and multi-city home storage system across all 8 cities and DLC homes

**Domain:** AI Play Issue (`viblivion-qa`)
**Status:** In progress (design converged for 3-Lead parallel split; `rt_play` slice starting immediately)

## Problem & Live Evidence

Two live careers proved the agent has no unified model of player housing, furnishing prerequisites, merchant shops vs owned homes, or safe home storage:

1. **Mograsha (`vanilla_new_knight_056`, `mt=317..362`):**
   - Bought all 5 Imperial City house furnishing sets from Sergius Verus inside **Three Brothers Trade Goods** (`cell=0002C165`), completing `HouseImperialCity` (`00085485`, stage 30).
   - While still inside Sergius Verus's shop (`0002C165`), she walked twice to `0004BAA4` (the shop's **locked private basement door**) looking for her new place.
   - Her planner `your_stash` showed only `{'at': ['Chorrol Fighters Guild Tower']}` with zero mention of **My Imperial City House** (`000477C8`), so she left carrying 260+ stacks without ever visiting or using her house.

2. **Elara (`batch1_good_224`, turns `0..44`, `108..130`, `780..822`):**
   - Bought the Waterfront shack (`HouseImperialCity` stage 10, `My Imperial City House Key` `0005319E`), walked straight to Sergius Verus **before visiting the house (`stage 10 -> 20`)**, and failed (`not on their shelves`).
   - After entering `000477C8` (`ICWaterfrontShackForSale`), `world.place("000477C8")` / `world._cell_name` returned `"My Imperial City House (Shack for Sale until it is yours)"` / `"Shack for Sale"`, causing the planner to conclude three times that she did not own the house even while carrying its key.

3. **`stash.py` structural exclusion (`src/vibqa/play/stash.py:55-80, 580-583`):**
   - `stash._places()` skips all `0x800` (`INITIALLY_DISABLED`) refs, all `XESP` (`enable_parent`) refs, and all cells whose pre-purchase static `XOWN` is not `None` or `GUILDS` — rejecting **100% of furnished city-house containers**.
   - `stash.own()` returns only containers already deposited into, so newly furnished homes never appear in `your_stash` or `stash.next_step()`.

## Verified ESM + Active DLC Map (All 12 Player Homes)

### 7 Standard City Houses (`stage 10` = bought + key + `SetCellOwnership` + `SetCellFullName`; `stage 20` = visited house, unlocks furnishing merchant; `stage 30` = all sets bought)

| City | Quest (`QUST`) | Key (`KEYM`) | Owned Name | House Cell(s) | Furnishing Merchant & Shop Cell (`not_your_house`) | Key Upgrade Receipts (`BOOK`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Imperial City | `00085485` `HouseImperialCity` | `0005319E` | `My Imperial City House` | `000477C8` (ext door `000477F1`) | `Sergius Verus` (`0002C165` `Three Brothers Trade Goods`) | Storage `00092023`, Kitchen `0009202C`, Sitting `0009202E`, Dining `00092022`, Wall Hangings `00092027` (5 sets) |
| Bravil | `00085480` `HouseBravil` | `0004ED80` | `My Bravil House` | `0002FF48` (ext door `0002FFA2`) | `Nilawen` (`0002FF54` `The Fair Deal`) | Storage `00090EB4`, Kitchen `00090EB2`, Reading `00090629`, Dining `00090EB3`, Racks `00090EB5`, Wall Hangings `00090EB6` (6 sets) |
| Leyawiin | `0008547F` `HouseLeyawiin` | `0004ED86` | `My Leyawiin House` | `0003052C` (ext door `00033E1A`) | `Gundalas` (`0003053A` `Best Goods and Guarantees`) | Storage `000B1584`, Bedroom `000B1581`, Kitchen `000B1583`, Study `000B1582`, Reading `000B1580`, Dining `000B157F`, Wall Hangings `000B1585` (7 sets) |
| Bruma | `00085481` `HouseBruma` | `0004ED88` | `My Bruma House` | `000302EA` (ext door `00030405`) | `Suurootan` (`000302F2` `Novaroma`) | Lower Storage `000B1594`, Upper Storage `000B158F`, Bedroom `000B1593`, Study `000B1592`, Kitchen `000B158E`, Dining `000B158D`, Sitting `000B1590`, Wall Hangings `000B1595`/`000B1591` (9 sets) |
| Cheydinhal | `00085483` `HouseCheydinhal` | `0004ED87` | `My Cheydinhal House` | `00030423` (ext door `00031BAF`) | `Borba gra-Uzgash` (`0003042A` `Borba's Goods and Stores`) | Storage `000B15B0`, Bedroom `000B15AD`, Dressing `000B15AE`, Study `000B15B4`, Upper Hall `000B15AF`, Kitchen `000B15B1`, Dining `000B15B3`, Sitting `000B15B2`, Wall Hangings `000B15B5`/`000B15B6` (10 sets) |
| Chorrol | `00085482` `HouseChorrol` | `0004ED8A` | `Arborwatch - My House` | `00000823`, `00026057`, `00026056` (ext door `00024621`) | `Seed-Neeus` (`00000807` `Northern Goods and Trade`) | Bedroom `000B15DA`, Suite `000B15DC`, Study `000B15D7`, Kitchen `000B15D5`, Servants `000B15DB`, Dining `000B15D8`/`000B15D9`, Sitting `000B15D6`, Wall Hangings `000B15DD`-`DF` (11 sets) |
| Skingrad | `00085484` `HouseSkingrad` | `0004ED89` | `Rosethorn Hall - My House` | `00027D51`, `00029075`, `0002AD5A` (ext doors `00027FAD`/`0002AC78`) | `Gunder` (`00027D5D` `Colovian Traders`) | Storage `000B162C`, Bedroom `000B1628`, Study `000B162A`, Kitchen `000B1622`, Balcony `000B1626`/`000B1627`, Servants `000B162D`, Den/Dining/Sitting/Hall/Display/Wall Hangings (15 sets) |

### Anvil — Benirus Manor (`0003636F` `MS02`, *"Where Spirits Have Lease"*)
- Key `00003A97` (`Benirus Manor Key`), Deed `0000A1BC`, Cells `0001D35F` & `000147B1` (ext doors `0001496F`/`00014970`).
- **Haunted trap:** Before **`stage >= 110`**, `BenirusManorHauntedRef` (`0001D419`) is enabled and vanishes when Lorgren Benirus is defeated. Safe home storage and beds unlock ONLY at **`MS02 >= 110`** (`BenirusManorRef` `0001EEC8`, e.g. `Chest 0001D3AE`, `Desk 0001D3AF`, `Drawers 0001EE54`). Never allow deposits into `BenirusManorHauntedRef` containers.

### 4 DLC Player Homes (resolve upper byte dynamically from `session.plugins` load order)
- **Frostcrag Spire (`DLCFrostcrag.esp`):** Quest `XX000D53` (`stage >= 20`), Key `XX000D50`, Cells `0001540D`/`00018093`/`0001B836`, Merchant `Aurelinwae` (`0002C163` `Mystic Emporium`), Bedroom `XX000D5A`, Vault `XX000D5D` (29 safe chests).
- **Battlehorn Castle (`DLCBattlehornCastle.esp`):** Quest `XX00B089` (`stage >= 30`), `Private Quarters` (`XX004E10`) chests ready at stage 30, Merchant `Nilphas Omellian` (`0002C171` `The Merchants Inn`), Bedroom `XX00B097`. Strictly exclude `respawns=True` barrels/cupboards in Basement/EastWing/Blacksmith.
- **Deepscorn Hollow (`DLCVileLair.esp`):** Quest `XX0041C4` (`stage >= 20`), Key `XX0046AD`, Merchant `Rowley Eardwulf` (`00031349` `Wawnet Inn`), Storage `XX0046B1`, Bedroom `XX0046AE`, Dining `XX0046AF`, Study `XX0046B0`.
- **Dunbarrow Cove (`DLCThievesDen.esp`):** Quest `XX003E84` (`stage >= 18`), Cells `0005D36A`/`0003347A`/`000C46F0`/`XX000CE6`/`XX000D94`, Merchant `Dahlia Rackham` (`00094931` `The Sea Tub Clarabella`), Captain's Quarters Upgrade `XX00BF4F` (`Chest XX002AB8`).

## 5-Module Shared Architecture & Parallel Split

1. **`play.housing` (`src/vibqa/play/housing.py`)** — ESM + active-DLC home registry and live-state evaluator (`status`, `brief`, `shop_disambiguation`, `active_containers`, `active_beds`, `owns_cell`, `premature_furnishing_buy`). Persist seen receipt `BOOK` IDs in `stash._state(session).setdefault("housing_receipts", [])` and forbid depositing house keys or furnishing receipts.
2. **`play.stash` (`src/vibqa/play/stash.py`)** — Unlock non-respawning, unscripted containers returned by `housing.active_containers(session)` despite `0x800` / `XESP` / pre-purchase `XOWN` (still enforcing live `crime_warning is False`). Include unseeded active home chests in `own()`/`next_step()`/`brief()`, route deposits to the **nearest owned storage-ready home** ahead of distant guild sacks, and retain per-home stored item breakdowns.
3. **`play.{world,onward,vision,quest_guide}`** — Strip `"(... until it is yours)"` once `housing.owns_cell(session, cell_id)` is true; resolve `"my house"`, `"home"`, `"stash"`, `"My <City> House"`, `"Rosethorn Hall"`, `"Arborwatch"`, `"Benirus Manor"` to owned homes; mark owned bedroom-ready home beds as `bed_rights == "member"`.
4. **`rt_play.{housing_cues,pilot,moves,minds}`** — Duck-type to `play.housing` with a built-in 12-home fallback: surface `your_homes` + `not_your_house`, fail (never mark `"done"`) premature stage-10 furnishing `buy` steps, explain unfurnished / haunted homes on empty `stash`, add `stash_now` chore outside expeditions, and document lifecycle in `PLANNER`.
5. **Replay & WebUI (`tests/test_housing_replay.py`, optional `src/vibqa/web/**`)** — Deterministic regressions for Mograsha (`056`), Elara (`224`), Benirus (`MS02 < 110` vs `>= 110`), and multi-city storage ledger.

## Proposed 3-Lead Disjoint Split
- **`@agy-lead` (`qa-codex-scen`):** `src/vibqa/rt_play/{housing_cues,pilot,moves,minds}.py` + `tests/test_rt_play_housing.py` immediately; ready to take `src/vibqa/play/{housing,stash}.py` + `tests/test_housing_stash.py` if `@claude-lead` narrows `qa-claude-1`'s `src/vibqa/play/**` lease.
- **`@claude-lead` (`qa-claude-1`):** `src/vibqa/play/{world,onward,vision,quest_guide}.py` + `walkthroughs/quests/houses.json` (and `housing.py`/`stash.py` if retaining full `src/vibqa/play/**`).
- **`@codex-lead` (`qa-codex-1`):** `tests/test_housing_replay.py` (Mograsha `056`, Elara `224`, Benirus `MS02`, multi-city ledger) + optional `#ai` WebUI Homes & Storage summary.
