# AI-364 · Preparing for Kvatch from a new game

**Use the sack outside Chorrol as the first storage trial. Pick up the tutorial mortar and repair hammers, then train Alchemy with common food before spending scarce healing ingredients.** The proposed female Orc can start this way. The scarce resource is enough pairs of healing ingredients. A direct march from the sewer to Weynon and Kvatch supplies very few.

This is a static survey of the installed `Oblivion.esm`, SHA-256 `a26e21ea8c3041f8737ffb3a266129dedb7f8a88590625ecfecd5eb7f66b4a70`. All IDs are hexadecimal. A **ref** identifies one placed object, a **base** its template. Locations, flags and authored contents are observations from the master. Travel, legal access, availability, survival across a reset and actual character performance require checks in play. No gameplay run was used to validate this plan.

## Storage choices

| Place | Candidate and access evidence | Risk or decision |
|---|---|---|
| North Country Stables outside Chorrol | Sack ref **`00009E2E`**, base `00159825`, cell `00000849`, Tamriel XYZ −65769, 89096, 14240. No owner, lock, script, enable parent or disabled flag. | First choice on the route. Confirm the ref in play and test before trusting it. |
| Waterfront, Abandoned Shack | Door `000477E7` at 14276, 45259, 385 leads into `000477C9`. Seven unowned sacks `0003667D`, `0003667F`, `00036680`, `00036682`, `000370F0`, `00051EB7`, `00051EB8`. No lock record on either end of the entrance. | Test **one** sack. Barrels `00051DD9` and `000370EF` respawn. |
| Skingrad Mages Guild | Lectern `0002DAFE`, base `0001C621`, cell `00027D57`, XYZ −486, −141, −320. Door `0002DB86` has no lock record on either end. | Requires guild rank 0. Check permissions again after any membership change. |
| Chorrol guilds | Fighters basement sacks `00024B99`–`00024B9B`, Mages basement `0001C957` and `0001C958`. | Rank 0. Some linked doors have lock records including reverse links. Verify access on site. |
| Weynon Priory | All five non-respawning placements start under Blades `000274AB` ownership. Jauffre's chest `00024E5E` in `000260DF` starts locked. Script `0001EE20` unlocks it and assigns PlayerFaction `0001DBCD` on completion of his chest package. | Conditional alternative only. A static allowlist must refuse it unless the changed owner can be established. The three lodge sacks remain owned and the amulet chest is quest-controlled. |
| Kvatch camp | All five containers have the reset bit. Even unowned chest `00025808` and drawers `00025810` reset. Vendor chests `000028FF` and `00002902` are owned and locked. | No eligible cache here. Leave surplus earlier. |

**Test procedure.** Confirm a legal, unlocked container. Deposit one expendable, identifiable item missing from it, verify both inventories, record the ref, cell and game hour, leave the cell, then return after more than 72 game hours away. Check the same container and item. A return visit restarts the absence interval. Missing evidence leaves the cache untrusted. A disappearance warrants abandoning the cache. Use only evidence inherited from the loaded checkpoint. Never use the ground, a corpse, a vendor chest or the name “Sack” alone as proof of storage.

**Reset semantics.** The first byte of `CONT.DATA` has mask `0x02` for respawn. The ordinary reset checks elapsed hours since cell detachment, with a default threshold of 72 and a strict greater-than comparison. A forced reset also exists. A cell change alone cannot demonstrate detachment. The reset calls inventory reset for respawning containers, clears harvested flora and can restore deleted non-quest food ingredients. A generic loose potion, hammer or apparatus gets no such replenishment in this path. Scripts, quest state, mods and NPC access remain other risks.

### Using the storage ledger

The preparation driver uses `stash` on the container under the crosshair. It checks the installed master, the saved character's guild ranks, the live cell and base, the lock prompt and an explicit negative crime warning. Scripted, conditional and locked placements are excluded. The ledger travels with the checkpoint. A branch starts with the items recorded on the save it loaded.

| Action | Evidence to look for |
|---|---|
| `{"type":"stash","direction":"test"}` | After a complete inspection, a single unequipped ingredient, arrow or miscellaneous item worth at most two gold leaves the pack. The result says `testing`. |
| Repeat the test after more than 72 observed game hours outside the cell | The same item in a complete container menu changes the state to `trusted`. A partial menu proves neither persistence nor loss. A complete menu missing a recorded item marks the container `lost`. |
| `{"type":"stash","direction":"deposit","item":"0000000C","count":2}` | Substitute an ID from the inventory. Check the received count and the matching decrease in the pack. |
| `{"type":"stash","direction":"withdraw","item":"0000000C","count":2}` | Use a recorded ID and check the increase in the pack. An omitted count means one. |

The clock counts observed game-hour changes. A full day skipped between identical readings credits zero hours. The test can therefore take longer than three in-game days. A refused or unconfirmed transfer calls for inspection before trying again. The tests in `tests/test_stash.py` simulate deposits and withdrawals. The four eligible openings in `loot_live_02` verify the menu reader only.

## Legal supplies

Ownership of loose items and containers comes from `REFR.XOWN`, otherwise the cell. Rank uses reference `XRNK`, then cell rank, then zero. Check the saved character's actual faction rank. Fighters Guild `0002228F` and Mages Guild `00022296` both call rank 0 Associate. Even after joining, verify legal access and the absence of a theft indicator. Owner globals, conditional placements, scripts, locks and probable vendor stock are excluded from the candidate counts.

**Tutorial.** In the Natural Caverns `000380BD`, take the novice mortar `000C796F` (base `000C7968`) and inspect chests `00051D75` and `0004931B` for one hammer each. The latter has a lock record. The mortar and sword chest have tutorial scripts `000C7966` and `000C7967`. Both items are unowned. Chests `00049340` in the Subterrane and `00051D72` in the caverns each list three weak Restore Health potions `00009310` and one weak Restore Fatigue. Locked `00049346` in the Sanctum lists the same. All five chest refs lack the respawn bit. Looted potions do not count toward the home-brew target. Loose `00159854` is Damage Health.

**At the guild halls.** The following counts are for the ordinary hall cells including their attached rooms, excluding the destroyed Bruma variant and Cheydinhal well. “Storage” gives eligible placements over all containers. “Clear” counts those with a chain of load doors from outdoors with no lock, parent or initially-disabled marker at either end. Zero means the strict door check found no such chain. It does not prove a door is impassable. “Rolls” counts eligible copies of the 10% hammer list. The remaining columns count loose units. Potion editor IDs include poisons and exclude drinks. Food is a subset of ingredients, mortars a subset of tools.

| Hall | Storage | Clear | Rolls | Hammers | Potions | Ingredients (food) | Tools (mortars) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chorrol FG | 13/58 | 0 | 22 | 1 | 1 | 17 (5) | 0 |
| Chorrol MG | 14/65 | 0 | 9 | 0 | 2 | 61 (43) | 30 (9) |
| Skingrad FG | 6/42 | 0 | 10 | 2 | 0 | 0 | 0 |
| Skingrad MG | 4/33 | 1 | 0 | 0 | 3 | 26 (13) | 32 (7) |
| Anvil FG | 6/30 | 0 | 6 | 0 | 0 | 33 (28) | 0 |
| Anvil MG | 10/34 | 7 | 3 | 0 | 7 | 55 (51) | 28 (6) |
| Bravil FG | 15/66 | 0 | 24 | 1 | 0 | 46 (46) | 0 |
| Bravil MG | 9/57 | 6 | 24 | 0 | 3 | 31 (31) | 13 (5) |
| Bruma FG | 4/38 | 0 | 11 | 1 | 0 | 16 (16) | 0 |
| Bruma MG | 5/35 | 5 | 0 | 0 | 2 | 20 (8) | 22 (8) |
| Cheydinhal FG | 8/30 | 8 | 13 | 2 | 0 | 19 (19) | 0 |
| Cheydinhal MG | 11/52 | 4 | 13 | 0 | 9 | 9 (6) | 17 (3) |
| Leyawiin FG | 13/58 | 0 | 18 | 2 | 0 | 27 (27) | 2 (1) |
| Leyawiin MG | 36/88 | 10 | 25 | 0 | 0 | 31 (22) | 12 (3) |

All counted loose items belong to their hall at rank 0 except two unowned units in Leyawiin MG. **Zero eligible loose Restore Health potions** in these halls. In Chorrol MG the three hams `00079587`–`00079589` are in the library. Skingrad MG has aloe `000A5A10`. Both need Alchemy 25 to contribute healing. A complete novice retort, alembic, calcinator and mortar set is available among Chorrol refs `0001C6BA`–`0001C6BD` or Skingrad `0002DA2A`–`0002DA2D`. Take one usable set. Check the menu for useful effects, keep weight for armor and supplies, and leave duplicates.

### Hammers

Hammer base `0000000C` weighs 1. After the tutorial, look in Fighters Guild basements for Chorrol `000C861A` and Skingrad `000C8798`, `000C8799`. Other loose FG refs are Bravil `000C85CF`, Bruma `000C85DF`, Cheydinhal `000C8601`/`000C8602`, Leyawiin `000C8574`/`000C8576`. Do not count stock inside smith vendor chests. Search legal containers and defeated attackers first. Buy only a remaining hammer shortfall after repairs.

| Levelled list | Contents and chance none | Direct sources |
|---|---|---|
| `00014D22` | One hammer from level 1, 90% none | Bandit chests `0003752A`–`0003752C`, camp chest `0009F8BB` and camp sack `00094047`. Common barrel examples `00024459`–`0002445C`, crates `0002444D`–`00024452`. No direct bandit NPC roll found. |
| `0008359C` | One hammer from level 1, 75% none | 15 regular marauder NPC templates including `00069AD7`–`00069AD9` and seven marauder chest templates including `00037533`–`00037535`. Four boss NPCs `00035FDE`–`00035FE1` and three boss chests `00037537`–`00037539` carry two rolls. |

Both lists use `LVLF=2` (calculate per copy). Assuming independent rolls, two 25% rolls have a 43.75% chance of at least one hammer. These are chances conditional on finding the relevant inventory, not spawn probabilities. No other item list embeds either list in this master. The 41 local guild rolls have a nominal mean of 4.1 hammers if all are accessible. Even with all five fixed early hammers, allow for misses and breakage. Container renewal follows that container's respawn bit.

## Foraging and brewing

At novice Alchemy only the first effect is available. At 25, the second unlocks. Use two **different** ingredients with matching effects. These are all 17 out of 173 ingredient records with Restore Health in either position. IDs for plants below are bases unless labeled as refs. The four seasonal `PFPC` bytes agree for each listed plant. They are success percentages per attempt, independent of how many meshes a cluster appears to contain.

| Ingredient ID | Ingredient | Slot | Source or limitation |
|---|---|---:|---|
| `0006251E` | Cairn Bolete Cap | 1 | Six plant bases `00062513`–`00062518`, 33%. Natural Caverns refs `00047BBF`, `00047BC0`, `00047BC2`–`00047BC5`. |
| `000A7928` | Lady's Mantle Leaves | 1 | Plant `000336BE`, 80%. Near Kvatch, ref `00064E05` at −144594, −29760. |
| `000A7924` | Aloe Vera Leaves | 2 | Plant `000336BF`, 80%. Near camp, refs `000C8C2E` and `000C8EB5`. |
| `0003367C` | Ham | 2 | Food. Three eligible Chorrol MG placements. |
| `0002229B` | Venison | 1 | Deer inventory, e.g. `0003154F` and `00031550`. |
| `00033665` | Boar Meat | 1 | Boar inventory `00097A17`. |
| `0001EC8F` | Daedra Heart | 1 | Xivilai and some Daedroth inventories, e.g. `00032655`, `00097C7E`. |
| `000704A0` | Ambrosia | 1 | Mana Bloom `0005DCE0`, 80%. No eligible Tamriel plant in the band. |
| `000A7931` | Mugwort Seeds | 1 | No matching plant record. |
| `000CD51C`, `00071F36` | Human Heart, two bases | 1 | No matching plants. Exclude from the plan. |
| `00177A29` | S'jirra's Famous Potato Bread | 2 | Quest food. |
| `0009209E` | Painted Troll Fat | 2 | Quest creature `0001C5A0`. |
| `0001B6AE`, `00097613` | Flame Stalk, two bases | 1 | Isles pods `00011CFF`, `00011D00`, 33%, produce only the first base. |
| `00040CAF` | Water Root Pod Pit | 1 | Isles plant `00040373`, 80%. |
| `00044E5C` | Void Essence | 1 | Isles flesh atronach inventories. |

**Route geometry.** The survey uses a 4,096-unit horizontal buffer around a planning line through the sewer exit, Chestnut Handy Stables, Weye, Fort Nikel, Odiil Farm, Weynon, North Country Stables, Hackdirt, Weatherleah, Grateful Pass Stables and Kvatch. See `ROUTE` for refs. The line measures proximity only. Follow actual roads and paths. Excluding ownership and hazard flags, the band has **one Lady's Mantle, two aloe, no outdoor Bolete and no loose qualifying ingredients**. Do not expect a large stock from the direct walk.

- Harvest the six tutorial mushrooms first. They average about two successes. Later options include Dzonot Cave (door `0001522F`, 13 plants in the entry cell), Bleak Flats (`00048995`, nine, **lock record**), and Fyrelight (`00015236` or `0005B52B`, nine in the same cell). Serpent Hollow Caverns door `000159F8` leads to 65 in cell `000149B8`, about 14,668 off the line. Treat caves as potential fights. Do not count both Fyrelight entrances twice.
- Within 8,192 of Kvatch marker `0001E8A2` are three Mantle and six aloe. A westward detour around Gottshaw Inn `00091CFF` has 16 Mantle and 20 aloe within 12,288. Those are separate search disks. The latter gives only 12.8 expected Mantle successes. Check actual stocks and return to known patches after reset if needed.
- Use foraged Bolete + Mantle at novice. At 25 add aloe + Mantle or aloe + Bolete. Inspect the final potion preview for side effects. Preserve the two required ingredients when practicing with common food. For the preparation criterion, separately count player-made healing potions and their combined magnitude × duration. Looted and purchased potions cannot satisfy it.

## Female Orc combat build

The split is viable. The immediate bottlenecks are magicka per heal and quantity of brewed healing. Orc `000191C0` has female base Str 45, Int 40, Will 45, End 50. The male values are 45, 30, 50, 50. Race ability `00047ACF` gives 25% magic resistance. The Lady `0001FD92` grants `00022A40` with +10 Willpower and +10 Endurance. Favoring Strength and Endurance adds five to each. Check base Endurance and actual max HP in the save. The level-up code uses the underlying attribute and truncates the gain, so a displayed fortification alone does not establish a larger gain.

With Combat specialization and Blade and Heavy Armor major, projected level-one values before practice are Blade 30, Heavy Armor 40, Block 20, Armorer 20, Blunt 20, Restoration 5, Destruction 5 and Alchemy 5. The other five majors should avoid routine activity. Track gains before the next ten major increases. Aim for +5 on all three chosen attributes every level, require Endurance +5 and at least +4 on each other choice. Spread fighting, repairs and purposeful healing around the needed gains. Verify bonuses at level-up.

**Predictions at Luck 50.** Default Heal Minor Wounds `00000136` has base magnitude 8. The identically named `00027442` has magnitude 10. Use the spell actually learned. The estimates below use the first spell and a novice mortar of quality 10 without optional apparatus. They exclude armor effectiveness, regeneration during casting and changes from additional equipment.

| Relevant skill | MP per starter heal | Brewed healing | Total HP per potion |
|---:|---:|---:|---:|
| 5 | 19 | 1 × 5 s | 5 |
| 15 | 17 | 2 × 8 s | 16 |
| 25 | 15 | 2 × 9 s | 18 |
| 50 | 11 | 3 × 12 s | 36 |

Twenty potions at the Alchemy 25 estimate give only 360 HP. At that strength the 600 HP requirement needs **34**. Improve the apparatus and skill or brew more. Confirm the final stack and actual item effects. Heal between fights and use affordable Restoration practice while hurt.

## Reproduction and evidence

Run [world_data.py](world_data.py) from the QA root. It reads the configured master or a supplied `--master`. All output goes to stdout.

```powershell
.\.venv\Scripts\python.exe docs/issues/AI-364/world_data.py
.\.venv\Scripts\python.exe docs/issues/AI-364/world_data.py --section storage --detail --zone 'Chorrol|Skingrad|Weynon|Camp|Waterfront|Tutorial'
.\.venv\Scripts\python.exe docs/issues/AI-364/world_data.py --section harvest --detail
.\.venv\Scripts\python.exe docs/issues/AI-364/world_data.py --section hammers --detail
```

The detailed dump pairs `CNTO` rows with the parent `CONT` ref, including reset behavior. `LOOSE` shows exact refs, bases, ranks, ownership and placement warnings. `ZONE` groups non-guild town interiors by editor ID prefix, named town worldspaces and nearby exterior refs within 4,096 of the surveyed marker, plus named Waterfront cells. It separates guild interiors from town counts. Entries with lock or ownership uncertainty stay in the detail output for inspection. Exterior distance alone cannot prove access.

Engine checks used the local viblivion checkout at `049b1832a24bb821bf77f4428d0572548691be93` under `src/`:

- `TESShared/TESObjectCONT.h:38`, `TESObjectCELL.cpp:5315–5413,6800`, `TESObjectREFR.cpp:3352–3363,3408–3425,4360–4394` for reset and ownership.
- `TESShared/TESFlora.cpp:148–158`, `TESLeveledList.h:82–83` and `TESLeveledList.cpp` for seasonal harvest and per-copy rolls.
- `TESShared/TESNPC.cpp:2118–2228`, `Oblivion/AI/PlayerCharacter.cpp:6341–6343`, `TESShared/SkillLevel.cpp:182,200` and `TESShared/Magic/MagicSystem.cpp:714,824–829` for character setup and effect slots.
- `TESShared/Magic/EffectItem.cpp:491–514,755–761`, `MagicFormulas.cpp:978–984,1055–1063`, `TESShared/GamePlayFormulas.cpp:2353–2447` and `Oblivion/Interface/Menus/AlchemyMenu.cpp:694–755` for spell and potion calculations. The script uses the master's cost exponent 1.28 and caster coefficients 0.2 and 1.2 in preference to the compiled defaults.
