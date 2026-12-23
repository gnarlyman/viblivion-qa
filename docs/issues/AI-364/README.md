# AI-364: A naturally played character, ready for Kvatch

**Domain:** AI Play / preparation (`src/vibqa/play/`)
**Status:** DONE (2026-12-23). Ready at level 6, then closed the gate and took the Sigil Stone in 3 of 3 runs from the same save.
The harness was changed between preparation sessions. Only the three Kvatch runs share one frozen version.

## Goal

Play a new character from a new game until it is ready for the Kvatch gate, then close the gate with it in at least 2 of 3 runs from the same save. Everything is earned in play: no console, no added items, no bought healing potions, no theft.

Until now every Kvatch run started from one prepared save, `kvatch_pregate_steel_clean_t00060` (level 8, assisted).

## The build

- Custom class, female Orc, The Lady. Sword and shield, heavy armor, Restoration.
- Majors: Blade, Heavy Armor and five rarely used skills.
- Minors on purpose: Block, Armorer, Restoration, Blunt, Destruction, Alchemy. They add attribute bonuses without using up the ten major gains of a level.

## What ready means

`readiness.py` reads it from the live inventory and the last save. An unread value counts as not met.

| Need | Winning save | Target |
|---|---|---|
| Health | 176 | 176 |
| Restoration / Blade / Heavy Armor | 49 / 46 / 50 | the same |
| Armor slots, shield, one-handed blade | full steel | steel or better in every slot, heavy |
| Condition | not compared | 85% or better |
| Healing potions | none used | 20 home-brewed, restoring 600 health in all |
| Repair hammers | 20 carried, 0–3 used | 10 |
| Spare carry weight | 103 | 100 (Drain Strength takes 100 capacity, [AI-363](../AI-363/README.md) Part J) |
| Self heal | about 7 a cast | 25 a cast (Heal Major Wounds `000A9822`, Restoration 25) |
| Shield spell | — | any castable one |

The five winning runs measured (c74, c77, c78, c81, c82) each lost and healed back 1,274–1,912 health, so healing magic carries a run and potions are for emergencies.

## Leveling (`leveling.py`)

The user: this has to be solid, so no level is wasted. The rules come from `PlayerCharacter.cpp`:

- Each skill gain counts once for its attribute. Ten in a level give +5, and more give nothing. Gains in attributes not chosen are lost.
- The tenth **major** gain still counts for its own level. Everything after it belongs to the next one, slept or not. Codex found this timing.
- Health is twice Endurance, plus a tenth of Endurance at each level-up, never paid back. Checked on Shara: 130 at Endurance 65, and 120 with Blood Lung (-5).

The plan:

- Always Endurance, Strength and Willpower, until one is at 100. Before, the two furthest on were taken, so running a lot chose Speed.
- Blade feeds Strength and Heavy Armor feeds Endurance, so major gains are spent on the targets, not held back.
- **Nothing may be missing when two major gains are left**, because one fight can raise both major skills before the next decision ([Codex's review](leveling_review.md)). Then sparring, lock picking and going after distant foes are refused.
- While a level waits for a bed, the next one is planned already.
- Three full bonuses come before a more useful but poor one.
- History: the first rule was one gain left. The first version counted on that last gain being the right skill. A fight can raise either one: in 126 of 200 simulated careers a level fell one gain short.
- Gains are counted as the game announces them, not at the next save.
- While Blunt is trained with Endurance full, the heavy pieces come off before a fight with one weak foe (`chores.ready_armor`): a hit on them trains Heavy Armor, a major skill.
- The mace is drawn on weak foes when Strength needs more than Blade can give.
- With all three full, finishing the level comes first, then sleeping in the nearest legal bed, bedrolls in cleared caves too.
- The level-up screen can only be left with the most useful three chosen.

`tests/test_play_leveling.py` plays 300 random careers that follow the plan. Every level gives +5 in all three, up to Endurance 100.

Forecast from `nat_01_n_t01603` with perfect levels: 147 health at level 2, 164 at 3, **182 at 4**. Blade and Heavy Armor are on target at level 3 and Restoration at level 5, because Willpower can only use ten gains a level.

## Pieces

| Piece | Where |
|---|---|
| Readiness score and level plan | `readiness.py` |
| Readiness card, what can be done here, firm rules | `preparation.py` |
| Preparation as scored options beside the fight | `situation_v1/preparation_options.py` |
| Storage in containers that never reset (Codex) | `stash.py` |
| Healing potions in a fight | `combat_magic.drink_health`, `duel.py`, `VIBQA_DUEL_DRINK_HEALTH=1` |
| Looting, brewing, repair and healing practice as single actions | `loot.py`, `chores.py`, `field_repair.maintain(whole_round=True)` |
| Goal and judge | `goals/prepare_kvatch.json`, `judge.judge_ready` |

World data (storage, free supplies, plants, hammers): [world_data.md](world_data.md) (Codex).

## Live checks of the new actions

Each used a scripted driver on an older save, so it shows that the action works, not that the player uses it well.

| Session | Action | Result |
|---|---|---|
| `loot_live_01`, `loot_live_02` | `loot` | Searched 7 places each. The second put on two pieces of armor for bare slots. |
| `chores_live_01` | `repair`, `brew` | Correctly did nothing: gear already full, no matching batch. |
| `chores_live_02`, `_03` | `repair` | **Failed:** stopped after one item. An item at 100% leaves the Repair list, and the missing row was read as an error. Fixed with `whole_round`. |
| `chores_live_04`, `_05` | `repair` | 4 and 2 items in one action, until the hammers ran out. |
| `chores_live_02` to `_05` | `brew` | 12 potions each, about 22 steps for the batch. |

| `practice_live_01` | `practice` | From Shara's guild hall save: 15 casts over 3 game hours, Restoration +1, one decision. |
| `stash_live_01` | `stash` | Left one Wisp Stalk Cap in sack `00024B4B` (Chorrol Fighters Guild Tower), saved, and started the 72-hour clock. A second try at once said `testing`. The return after 72 hours is not tested yet. |

- `nat_01_f` first failed a `practice`: the game swallows the first input after a load. It now tries again twice.
- `chores_live_02` brewed 12 Aloe into fatigue potions. Plants that will heal at Alchemy 25 are now used last (`preparation._batches`).
- Not tested live: a Restore Health batch. It needs Alchemy 25, and every save found with Aloe and Lady's Mantle was below that.

## Healing potions as a last resort: lab

`tools/duel_survival.py`, two Scamps at once, 176 health, the winning save's gear. Both arms carry 20 test potions (`0018887E`, 5 health a second for 5 s) added by console. This is a lab, not the natural character. Sessions `duel_survival_potion3_<pair>_<a|b>`.

| Pair | Without (`a`) | With `VIBQA_DUEL_DRINK_HEALTH=1` (`b`) | Health at each drink |
|---|---|---|---|
| 0 | won, lowest 22.4 | won, lowest 35.1 | 54, 35 |
| 1 | **died** | won, lowest 24.1 | 49, 31, 33, 30, 31 |
| 2 | won, lowest 9.1 | won, lowest 29.9 | 30, 31 |

- Every drink came at 17–31% health: the "nearly dead" rule at 20%, or the "predicted to die" rule below 40%.
- Three pairs are a good sign, not proof. Pairs 0 and 1 are marked `source_changed`, because unrelated navigation files were edited while they ran. `duel.py` and `combat_magic.py` were not edited.
- These potions restore 25 each. The first ones Shara brews will be weaker.

## Shara's log

| Session | From | Version | End | What happened |
|---|---|---|---|---|
| `nat_01_start` | new game | `natural_01` | stopped by me | Race, sex and name. |
| `nat_01_b` | `nat_01_start_t00709` | `natural_02` | stopped by me | First cave, goblins and rats. |
| `nat_01_c` | `nat_01_b_t01967` | `natural_03` | stopped by me | Stuck at a wall ([AI-365](../AI-365/README.md)). |
| `nat_01_d` | `nat_01_c_t00130` | `natural_04` | **goal met** | The Lady, custom class, out of the sewers. 176 model turns, 9 kills. |
| `nat_01_e` | `nat_01_d_t01424` | `natural_05` | stopped by me | Goal is now `prepare_kvatch`. Chorrol, joined the Mages Guild, free novice alchemy set, Willpower gains 9 of 10. Score 34. |
| `nat_01_f` | `nat_01_e_t01293` | `natural_06` | **harness error** | Joined the Fighters Guild. Willpower gains 10 of 10. Then her first storage test crashed the session: `stash` was offered and accepted, but the session had no route to `stash.transfer`. Fixed, with a test over every chore. |
| `nat_01_g` | `nat_01_f_t00262` | `natural_07` | stopped by me | Storage test started. Foraged six times without completing a pair. Went in circles between the guilds, with stale goals. No Endurance gains. |
| `nat_01_h` | `nat_01_g_t03341` | `natural_08` | stopped by me | Looted enough flour and rice for a batch. `brew` failed on a hidden list row. Planned over the map and put capped healing practice first. |
| `nat_01_i` | `nat_01_h_t00396` | `natural_09` | stopped by me | First leg with tracked goals. Alchemy 12, Fine Steel Longsword and Silver Shortsword found, 116 gold from Seed-Neeus. Then 60 decisions between one shop and one cellar: the shop does not buy weapons, and the stall counter restarted at each change of goal. |
| `nat_01_j` | `nat_01_i_t02355` | `natural_10` | stopped by me | Sold the longsword and arrows to Rasheda for 73 gold. First dungeon, Nonwyll Cavern: 3 trolls, a crab, lowest health 68 of 130. No Endurance gain: weak foes died before she blocked a blow. |
| `nat_01_k` | `nat_01_j_t02946` | `natural_11` | stopped by me | `spar` on a rat, two wolves and a skeleton: Block 23 to 27, Endurance gains 4 to 8. Her shield broke from it with no hammer left. An old harness rule then kept the inventory open at 73% health until she would drink a potion: about 40 decisions lost. Caught Blood Lung from the rat, cured with a looted potion. |
| `nat_01_l` | `nat_01_k_t03821` | `natural_12` | harness error | Never started: a new attribute clashed with an old one. A live smoke test now comes before each freeze. |
| `nat_01_m` | `nat_01_k_t03821` | `natural_13` | stopped by me | Killed a wolf, walked back to Chorrol for hammers, then to the troll cave again. The place advice did not know leveled spawns, so it never named a bandit lair. |
| `nat_01_n` | `nat_01_m_t02436` | `natural_14` | stopped by me | Black Rock Caverns: 3 bandits killed, Block 31, **Endurance gains full**. No shield on them. Then stood in a pit under a bowman with 12 health: a six-node path led to him, and the duel hid from his arrows instead (seen by the user). |
| `nat_01_o` | `nat_01_n_t01603` | `natural_15` | stopped by me | Ran the bowman down: 107 steps, 2 swings. All bandits in the chamber dead, **Fur Shield found**. She called both swords broken, but the later save shows them whole. |
| `nat_01_p` | `nat_01_o_t01372` | `natural_16` | stopped by me | Killed a foe with the Club in 9 swings instead of 2. Sold surplus to Sabine Laul for 64 gold. |
| `nat_01_q` | `nat_01_p_t00933` | `natural_17` | stopped by me | Crumbling Mine: 2 bandits killed with the Club, Iron Mace found. Then about 40 decisions around the entrance: a flame trap was reported anew at each approach, and named chests were searched again. |
| `nat_01_r` | `nat_01_q_t01079` | `natural_18` | stopped by me | Crumbling Mine cleared, 4 bandits in all, Strength gains 4. Then Hrotanda Vale: fell into its spike pit again and again for 40 decisions, partly on the new advice to walk past traps. |
| `nat_01_s` | `nat_01_r_t03236` | `natural_19` | **stalled** | Broken Promises Cave: beat two bandits at once, down to 33 health. Strength gains 5, but a Heavy Armor gain used up a major one. About 14 blocked waits. Ended by the stall guard: she opened and closed the map five times without a destination. |
| `nat_01_t` | `nat_01_s_t04170` | `natural_20` | stopped by me | The Tower sack passed its test of over 72 hours: trusted. Fort Wooden Hand: one marauder killed, then left with broken gear. Strength gains 6, all by Blunt. Last run on build 323. |
| `nat_01_u` | `nat_01_t_t05721` | `natural_21` | stopped by me | First run on build 357 (`main-786d007`, clean upstream main). Fast travel to Leyawiin, then a full set of steel (cuirass, greaves, boots, helmet), iron gauntlets and a hammer from the Fighters Guild. Gear went from 0 to 5 of 7. Sold the spare iron for 66 gold and took the Iron Mace back from the sack. About 20 decisions went to a shield in Bravil that turned out to lie in a lair. |
| `nat_01_v` | `nat_01_u_t02745` | `natural_22` | stopped by me | Guild halls of Skingrad and Cheydinhal: 8 repair hammers without buying one. About 15 decisions went to storing things when all of the load was in use. |
| `nat_01_w` | `nat_01_v_t03351` | `natural_23` | stopped by me | Crumbling Mine: four lone foes killed with the mace, no deaths. Blunt went from 15% to 41% of a rank, so no Strength gain yet. 25 decisions went to putting steel back on by hand, and more to storage with nothing to store. A mine barrel passed its storage test. |
| `nat_01_x` | `nat_01_w_t01778` | `natural_26` | stopped by me | Black Rock Caverns. First practice fight: all steel back on by itself, but not the sword. Then a **bad practice fight**: three bandits followed through a door, she saw one, and took her armor off. 121 to 59 health. After that 65 decisions through the same door 15 times with two weak bandits behind her, and no attack. Heavy Armor rose while she fled, so 3 major gains are left for 4 Strength gains. No death. |
| `nat_01_y` | `nat_01_x_t01672` | `natural_28` | **ended: `driver_invalid`** | Turned on the two bandits that had followed her and killed both. Practice fights: 6 and 8 swings a foe, armor back on by itself. **Blunt 24, Strength gains 7**, Alchemy 16. Ended when "Keep Club" was refused three times as an invalid reply. It is an outcome now. |
| `nat_01_z` | `nat_01_y_t01566` | `natural_30` | stopped by me | Club and dagger fetched in 12 decisions. **Brewing failed five times**: the shim reports 160 menu tiles, her ingredient list needs 356, and Apple was cut off. The mix now starts with whichever ingredient is in view. Checked live in `brew_live_04`: 7 of 7 potions. |
| `nat_01_za` | `nat_01_z_t00809` | `natural_32` | stopped by me | 21 potions, Alchemy 22. Two practice fights with the club. In the second the steel stayed on: the weapon was drawn first, and the game bars taking gear off meanwhile. Block 34. |
| `nat_01_zb` | `nat_01_za_t02484` | `natural_34` | stopped by me | **Level 2.** Three bandits at once in full steel: Blade and Heavy Armor rose in one fight, down to 24 health. `practice` cast Starlight seven times and stopped at the tenth major gain. Slept in a Chorrol guild bed: Endurance +5 (70), Willpower +5 (60), Strength +4 (54). About 25 decisions from the earned level to the bed. Then healing practice: Restoration 19 to 29, Willpower gains 10 of 10, stopped there. With 532 gold she crossed the province twice for one hammer each, and not for the healing spell. |
| `nat_01_zc` | `nat_01_zb_t04197` | `natural_35` | stopped by me | About 25 decisions on the same hammer under a shelf in Bruma, although the healing spell was listed first. What could not be reached is now kept with the save, hammers wait while the spell can be bought, and buying it is an action on the card. |
| `nat_01_zd` | `nat_01_zc_t01089` | `natural_36` | stopped by me | **Bought Heal Major Wounds (311 gold) and Protect (68)** from Trayvond. His shop opens by day: at 06:15 there was no Spells option, at 08:17 there was. Heal Major Wounds takes 64 of her 80 magicka for 25 health, so fights keep the small heal. Then back to the Bruma hammer. |
| `nat_01_ze` | `nat_01_zd_t01487` | `natural_38` | stopped by me | One dog on the way to Capstone Cave: `spar` raised Block to 35 at a cost of 57 health. Then she spent her last hammers on steel at 96 to 98 percent and went back to town for more. Practice repairs keep two hammers now, and hammers wait while the gear is sound. |
| `nat_01_zf` | `nat_01_ze_t01856` | `natural_39` | stopped by me | Black Rock Caverns and Crumbling Mine: seven foes killed. Endurance gains 3 to 7, Block 38, Heavy Armor 46. **Fur Shield broke while sparring, unannounced.** She went on with a club against a ringleader and came down to 7 health. A looted hammer mended the shield. |
| `nat_01_zg` | `nat_01_zf_t05651` | `natural_40` | stopped by me | Endurance gains 7 to 9, Blade 35, Armorer 25. 2,500 steps against a bowman with a mine post between them: fights now step aside. She did not cast for Intelligence, because the card still said to leave practice for the next level. The Fur Shield broke again. |
| `nat_01_zh` | `nat_01_zg_t05270` | `natural_42` | stopped by me | Stood at Sabine Laul in Chorrol, who sells armor and hammers, looked for hammers only, and left without either. Then after carrots. Buying the shield is an action on the card now, and hammers wait for it. |
| `nat_01_zi` | `nat_01_zh_t00632` | `natural_44` | stopped by me | **Endurance 10 of 10. Bought an Iron Shield from Rasheda** and put it on. Steel shields are sold from level 3. First Mysticism gain. Long walks for one more carrot or beef: the batch search stopped at the first 99 of her 201 ingredient pairs, and the three she could brew came later (Codex). |
| `nat_01_zj` | `nat_01_zi_t01361` | `natural_45` | stopped by me | **Level 3 with +5, +5, +5** (Endurance 75, Willpower 65, Intelligence 45; 164 health, 90 magicka). Three brews and seven casting actions gave the ten Intelligence gains and ended the level: 14 decisions. **Alchemy 25.** The bed took another 25 decisions. Then Restoration 29 to 39 and Willpower 10 of 10. Back to the Bruma hammer once more, as "not reached" ran out after three days. It is kept for good now. |
| `nat_01_zk` | `nat_01_zj_t03466` | `natural_46` | stopped by me | Capstone Cave: eight foes. Endurance gains 4, Heavy Armor 47, Block 43. First dagger fights: 7 to 8 swings a foe, but 10 of 18 swings missed. The Iron Shield broke in block practice. |
| `nat_01_zl` | `nat_01_zk_t04691` | `natural_48` | stopped by me | Sell practice potions, let a smith mend the cheap pieces, then on toward level 4. |

No deaths so far. Each stop by me was to move her to a newer version of the harness.

## Going in circles (`nat_01_g`)

| What she did | Cause | Fix |
|---|---|---|
| Searched the Fighters Guild basement and got nothing | `loot` ignored loose items, and aimed through the floor at containers below the stairs | It takes the route to another level first and picks up loose supplies. `hammer_live_01`: 2 hammers from the same spot. |
| Gathered six times, no batch | Nothing named the pair closest to complete | `readiness.next_batch`: what she has, what is missing, how far the nearest plant is |
| Asked four times whether she had joined the Mages Guild | Not on her card | `readiness.member_of` |
| Tried capped practice and repair without hammers | The same | `this_level.capped`, and the Endurance advice says there are no hammers |
| "Endurance goal met" from the start (seen by the user) | "6 more gains" was compared with the attribute, 65 | Attribute goals count gains this level, out of 10 |
| Goals unchanged since `nat_01_e` | Reviews came only after 120 idle decisions or a journal loop | Reviewed when a goal is met, a guild joined or a level gained, every 60 decisions, and once after a new session starts |

One potion gives 5 Alchemy points, so rank 25 takes about 60 potions. The user's rule of 10 of each ingredient stays.

## Training Endurance: `spar`

From the tutorial to `nat_01_j`, Block did not gain a point. Her saves give the price of one rank:

| Skill | Points each | One rank now |
|---|---|---|
| Armorer 20 | 1.5 a hammer strike | about 12 strikes |
| Block 23 | 1.25 a blocked blow | about 17 blows |
| Heavy Armor 41 (major, but it counts for Endurance) | 1.25 a hit taken | about 24 hits |

The duel kills a weak foe in two or three swings. `spar` faces one weak foe behind the shield and strikes nothing until Block rises, health is at half, a second foe comes or a blow costs over 12% of her health.

`spar_live_01`, one sewer rat, about 90 seconds: Block 23 (8.9) to 24 (20.0), 35 health lost and healed again with Heal Minor Wounds.

## Goals from game data (`tracker.py`)

The user saw goals that were stale, met from the start, or not what she was doing. The player no longer writes them.

- Each goal is computed from the game or the last save: progress, and `open`, `later` with the reason, or `done`.
- Every decision names the goal it serves. If the action cannot serve that goal (looting under "healing practice"), it is counted where it can. That goal is shown first, as "Working on now".
- 25 decisions on a goal without progress set it aside for 60, however often it was left and taken up again. Any step forward opens the others.
- Endurance, hammers and armor name the nearest cave or ruin. Selling names the kind of merchant, and who refused already.

## Loot by need, sell the rest

- `contents.py` reads what each container and creature can hold. `loot` opens only those that can hold something still needed, remembers them with the save, and looks again after 73 game hours.
- `sell` (`market.py`) sells what this build never uses in an open Barter menu. Worn, enchanted, scripted and unknown things are never sold.

| Session | Action | Result |
|---|---|---|
| `hammer_live_01` | `loot` | Fighters Guild basement: 2 hammers, where `nat_01_g` got nothing. |
| `brew_live_03` | `brew` | 10 potions from her own save, Alchemy 5 to 12. |
| `sell_live_01` | `sell` | 81 gold. Missed pieces at the edge of a long list. |
| `sell_live_02` | `sell` | Tab by tab: 176 gold, weight 259 to 168. Sabine Laul, same basement. |

Hidden rows: the ingredient picker and the class skill list offered rows outside the visible list, and clicking them did nothing (Flour in `nat_01_h`, Conjuration in `nat_01_d`). They now scroll into view first (`v3.py`).

## Restoration practice

- One heal is worth 0.6 use points, whatever it costs. From rank 11, Restoration 25 takes about 465 casts and 49 about 2,800, at four casts a game hour.
- Only 10 gains an attribute count toward one level's bonus. `practice` stops at each rank and refuses once Willpower has its 10, so practice is spread over the levels.
- A single cast looked like a failure to the player: the turn ended before the magicka was taken. She rechecked her spells several times over it.

## Build

Everything up to `nat_01_t`, and Kvatch groups 1 to 24, ran on build 323. That is a review build of
[new-coke/viblivion#115](https://github.com/new-coke/viblivion/pull/115) with timing changes that are not on
main. From `nat_01_u` on, runs use build 357 (`main-786d007`, clean upstream main). Kvatch results from 323 do not
count toward this goal.

## Free steel (`free_gear.py`)

The user guessed that a Fighters Guild has some. Read from `Oblivion.esm`, with ownership and rank:

| Where | What | Who may take it |
|---|---|---|
| Leyawiin Fighters Guild, 2nd Floor East | Steel Cuirass, Greaves, Boots, Helmet; Iron Gauntlets; Repair Hammer | any member |
| Anvil Fighters Guild, Company Offices | Steel Boots, Steel Greaves, Iron Helmet | any member |
| Skingrad Fighters Guild | 2 Repair Hammers (`000C8798`, `000C8799`) | any member |
| Bravil Wizard's Grotto | Steel Helmet, Steel Shield | unowned, but a dungeon |

"Ceremonial" ebony and dwarven pieces have an armor value of 1 and are left alone.

Checked in the game with `nat_01_u` (turns 365 to 416): all six Leyawiin pickups had `crime_warning` false. The live
warning still decides each time.

Found on the way, and fixed in `natural_22`:

- `wear` put on one piece of six. The armor tab was already open, so its button was missing, and the search ended there.
- "Leyawiin" matched the castle marker at the edge of the map, which could not be dragged that far. Gates come first now,
  and the next match is tried.
- A search went on through twelve places out of reach (about 300 steps, twice). It ends after four in a row.
- Unowned gear in a city's name is not a safe pick-up. Only guild halls count as free in town.

## Fixes from Codex's leveling review (`natural_23`)

- Armor taken off to train Strength was reported as broken. In `nat_01_t` five whole pieces were, and she left Fort
  Wooden Hand because of it. What is worn is now read after the change of clothes.
- A spare heavy piece no longer hides a light one for the same slot.
- The weakest weapon is drawn only against a lone weak foe, not in a fight with several.
- With only Strength missing and two major gains left, she does not seek out a strong foe: heavy armor stays on there,
  and one fight could use both.
- No plant is picked with a hostile within 900 units.
- A locked or unreachable place is no longer recorded as searched.
- The best heavy piece for each slot is never stored or sold, also while it is off.

## Reach of the practice weapon

The user saw it: with the dagger she misses after a block stagger. In `nat_01_zk` all eight hits came within 115 units and
all ten misses at 120 to 144. The duel swung from where a longsword lands (150), as it knew one distance for every weapon.
Reach is now read from the weapon (`WEAP` data: longsword 1.0, shortsword 0.8, dagger 0.6), kept apart for each, and after
a stagger she steps in before she swings. Not yet seen in play.

## Smith or hammers

The user: a smith is usually cheaper than buying hammers, but some things are very expensive to repair. He takes 0.9 of the
item's value for the part that is gone (`fRepairCostMult`): 40 gold for a broken Iron Shield, 162 for a Steel Cuirass. A
hammer costs 18 and gave back 53 percent of an item on average (50 repairs, 17 hammers). So the smith mends pieces below 70
percent for up to 45 gold each, and hammers do the rest (`preparation.mending`).

In `nat_01_zl` none of it was mended. A repair list was the one long list that jumped from end to end when scrolled, so
rows 6 and 7 of twelve were never on the screen: 11 clicks ended in `outside_list`. It now scrolls to the row, and in a
smith's list `repair` pays for all the cheap pieces in one action (`chores.smith`). In `smith_live_01` it mended the
gauntlets, Iron Shield, boots and greaves for 91 gold, nine clicks, and left the Steel Cuirass (91 gold alone).

Rasheda and Seed-Neeus also refused her practice potions. Buying potions is a service of its own in the game data, so
the goal now names a potion merchant.

## Talking and quests

The user asked whether curiosity was still set up. It was, and no Shara session had ever used it: her short prompt names
it once in a list, and no goal led to it. She had met nine people in 38 sessions and left "Missing Daughter", "Reynald
Jemane" and "Rumors" unasked. The user: investigate dialogue options, seek quests out, pile them up in the log, do one only
when ready, and loot, forage and pick locks on the way.

- **`ask` (`talk.py`).** Walks up to a person, asks every topic that is new and leaves, in one action. It skips services,
  town talk and what two others already said. A question that commits her is left to her. In a conversation it needs no ref.
- **Goal `quests`.** Lists what is in the saved journal with the reviewed risk, and up to three known quests to start.
  Main quest entries stay out: Kvatch comes last.
- **`do_now`** offers someone near who was not asked yet, also one she only traded with.
- **Curiosity** gives new leads for the town she stands in. Of 105 uses, 77 had a search term, mostly a town, and got past
  visits only.
- **Loot.** Below 1,000 gold, a container that can hold gold is worth opening outside towns. In town need still decides.

`ask_live_01`: five topics from Sabine Laul in one action (36 steps, 4 s of game time), and Separated at Birth was added.

`nat_01_zm` opened the smith's list twice and closed it unpaid: the goal text said to repair before buying, and the prompt
called `repair` a job for her own hammers. Both now say that a smith's cheap repairs are money well spent.

## Aim and reach from the body

The user: at an Imp she aimed at the feet, and the dagger missed most blows. The duel aimed 45 above any creature's feet,
and an Imp's middle is at 80. It also never looked down more than 35 degrees: an Imp 80 lower on a slope needs 56.
`bodies.py` reads each creature's box (BSBound) from its skeleton in the mesh archive. On `imp_live_08` the view was within
one degree of the middle for most of the fight (median 0, before that -7).

The game ignores aim height for a blow: only heading (20 degrees) and distance count. Distance is 128 times the weapon's
reach plus half of both bodies. For people that gives 112 with a dagger and 163 with a longsword. Recorded: dagger hits to
115, misses from 120. Longsword hits to 168, misses from 175. So the reach of a short weapon is computed, not learned.

In `nat_01_zm` she stood in reach of the Imp for 18 s and struck twice, because the duel waits for a foe to recoil from the
shield and an Imp does not. In a practice fight she now strikes right after a foe's blow, or when it waits. Same Imp:
17 of 20 blows landed in 35 s (`imp_live_07`), for 26 health.

## Shops

From `nat_01_zn`, reported by the user: in and out of Rasheda's shop and menus, no repair of a cuirass at 37 percent, one page
of her stock seen. Rasheda had mended the Iron Shield on the first visit. It stayed in the pack, so the goals went on asking
for a shield, for about 60 decisions.

- A whole piece better than the one worn is put on by `repair`, `loot` and the smith action (`chores.better_carried`).
- Choosing Repair in a talk mends everything worth it in one action. Without hammers that includes a piece below 50 percent
  for up to a third of the purse. By the game's formula four strikes, some 1.4 hammers, would mend the cuirass for about
  25 gold. She had none, and fought on in it.
- `buy` looks through the whole stock and names what beats her gear. With an item it finds and buys it.

`shop_live_01`: five pieces for 226 gold in one decision, the shield on her arm, then all 11 pieces of armor seen. No steel
shield was for sale.

In The Grey Mare a search ran 636 steps. A step covers 48 units and a turning point had to be met within 45, so she ran past
it and back 560 times. Four turns right round in one spot now count as having met it, and then as stuck
(`skills._Bounce`). Places out of reach are left alone for a day, not an hour. Same search: 172 steps (`mare_live_01`).

## Gates, the altar and waiting

Also from `nat_01_zn`, reported by the user. Two causes at the churchyard. A gate swings toward her and pushed her 81 units
in front of its post, and the code that takes her back into line ran indoors only. On the next walk she pressed the same
gate again and shut it. The shim already reports `open_state` for each door (1 open, 2 opening, 3 closed, 4 closing), and
nothing used it. `skills.gate_state` now reads it, and the player sees "open" or "shut". Walks of 8 s were a decision each:
now 30 s, and danger still ends them. From the Fighters Guild to the chapel door: nine decisions before, two after (`gate_live_01`).

The base of the Altar of the Nine stops her 143 from its middle, and she only began to aim within 110. A fixture that
blocks the way within 210 is now aimed at from there (`altar_live_02`). She has been cured of Helljoint.

- `wait_hour {"until": 9}` waits for a shop to open in one action, and Wait in the menu runs to the end.
- Choosing Barter sells what she never uses, looks through the armor and buys up to three hammers for the field. Choosing
  Repair does the same after the repairs (`visit_live_01`: one decision).
- Searches leave out what the game data gives to someone else. She had walked 209 steps round The Grey Mare for nothing.
- Armor below 50 percent comes before foraging and fighting in her goals.

The user: do not let her get ahead of my attention. She now plays legs of about 15 decisions and is paused while each is read.

## Level 4 and what it took (nat_01_zo to zzh, 2026-12-23)

Level 4 in `nat_01_zx` with +5 Endurance, +5 Willpower, +5 Intelligence: 182 health. At `nat_01_zzh_t01586`: Restoration 49,
Heavy Armor 50, Blade 38 of 46, 11 of 20 healing potions, steel in every slot but the shield. No deaths. All in legs of 12 to
25 decisions, read one by one. Faults found that way and fixed:

| Seen | Cause | Now |
|---|---|---|
| Pressed Cancel on a rest that was running, left the bed | the menu shows only Cancel meanwhile | Rest and Wait run to the end (`chores.count_down`) |
| 44 potions possible, none offered | ten of each needed | three of each while Intelligence is short, all pairs in one `brew` |
| Dagger missed 4 of 6 on a Rat | recoil throws it 135 away before the blow lands | she runs with it (`duel.run_with`): 4 of 4 |
| Quest giver Teekeeus not asked about Earana | two townspeople had gossiped about her | every topic is asked of everyone |
| 22 potions no merchant took | tries were counted by name, and eight stacks shared one | counted by stack |
| Left Steel Gauntlets at 86 gold with 620 | buying was left to a decision | a missing slot is bought at under 30 percent of the purse |
| Asked Sabine everything, never traded | two separate decisions | `ask` does the business too |
| Session crashed in a fight | `chores.around` left out `stop_on_target`, and the test had a stand-in for it | fixed, and the tests compile real turns |
| 13 swings at a bandit behind the cave door | the player's blow needs a line of sight, and her own steps reset the check | the check ignores her steps |
| Shield held first, then one sword blow | sparring and Blade practice were separate | a weak foe is fought with the dagger: Block and Blade together |
| 1,260 steps without a save | no event | a routine save every eight decisions |

Hammers in the field: five found or bought were used for repairs that raised Armorer, which finished Endurance.

## Ending a level on time

The user asked whether staying at level 1 was planned efficiency or poor planning. Mostly the second. At
`nat_01_za_t02484` she had 20 Endurance and 14 Willpower gains where ten count, and Strength at 7. Speed (32) and
Intelligence (17) are not chosen, so those are lost too. The plan held the major gains back, but nothing stopped the
minor ones, and nothing said how a level ends.

- **Trigger (`leveling.finisher`).** When all bonuses are ready, `practice` casts a self spell of a major skill she never
  fights with, until the level is earned. She knows Starlight (Illusion), Minor Life Detection (Mysticism) and Summon
  Skeleton (Conjuration). In `cast_live_01` Starlight gave two Illusion gains in 14 casts and two hours of waiting. Then
  `nat_01_zb` ended its first level with it: seven casts, one hour, and it stopped at the tenth major gain.
- **Overdue levels.** With eight or more gains wasted in the chosen attributes, +4 is taken for the others. Endurance
  still needs +5.
- **Steel stays on** in practice fights, unless each major gain left is needed for Strength. The user asked why she wore
  leather gauntlets. By then it protected nothing worth protecting.

For the next new game: buy or learn one cheap self spell for each unused magic major on the first day.

## Intelligence instead of Strength

Ten Strength gains take some 450 to 500 landed blows at 0.5 points each, about 90 foes a level. So the third attribute
of a level is now Intelligence, unless Strength is already at four gains and ahead (`leveling._targets`). It gives
magicka, which limits her healing (80 now). Mysticism, an unused major skill, counts toward it: seven casts of Minor
Life Detection a gain at 25 (`cast_live_03`). Alchemy counts too. 200 simulated careers got full bonuses every level.
Blade still has to reach 46, and those gains bring Strength in later levels.

`practice` chooses by itself: Restoration until Willpower is full, then Mysticism while Intelligence has room, then any
unused major to end the level.

## Locked containers

The user: locked chests are a major source. `loot` passed eleven of them with 60 lockpicks in the pack. It now uses Auto
Attempt up to eight times when the lock is within her Security, two picks are left and the level is not in its last major
gains. Security is a major skill, so opened locks also count for the level. Checked in `lock_live_01`.

## How many blows a level takes

A blow that lands with a sword or mace is worth **0.5 points**, whatever its damage (`SKIL` data and
`PlayerCharacter::UseSkill`; seen in `nat_01_w`: two mace hits, one point). The notes assumed about one. A Blade rank
takes 22 points at 33, so 44 blows. With a longsword that is three blows a foe and dozens of foes a level.

So a lone weak foe is now a practice fight (`chores.practice_fight`):

- The weakest weapon of the wanted skill is drawn. A Rusty Iron Dagger does 3 damage, her longsword 13. Two daggers
  lie in the Chorrol sack, and the goal card says to fetch one.
- No damage spell is cast. In `nat_01_w` a Flare took the last blow.
- The good weapon and the armor go back on by themselves after the fight. What broke stays off.
- When the game refuses the change of clothes ("You cannot change weapons while attacking"), it is tried once more if
  the foe is still far. One refused change in `nat_01_w` added 2.5 points to Heavy Armor.

Rules added after `nat_01_x` (`natural_28`):

- Practice only on a foe that is alone, with no other enemy seen in the last minute (`preparation.followed`).
- It turns into a real fight when another enemy comes within 1,200 units or her health falls below 60%: armor and sword
  go back on, then she fights on. The inventory stops time, so this is safe.
- No power attacks in practice: one does the work of four blows and trains like one.
- When the same enemies follow through two doors, the card says to turn and fight, with their health. The advice to
  "split them through a door first" and the way back through that door are dropped then (Codex).
- A menu now says how many living enemies stand near. She had read the missing list as "no hostiles".
- A healing potion is also allowed with death in sight: up to 33% health with two enemies in reach, 41% with three.
- Only a real attack is called a wind-up. 32 of 39 such warnings were for enemies that were just near (Codex).

Not yet seen in play: how many more blows a foe takes with a dagger.

## Wearing things for their bonus (`bonuses.py`)

Rings and amulets with a helpful constant effect go on at once when the slot is empty. Other enchanted clothes are
listed on the card with what they give and when to wear them. Shara owns a Robe of Glib Tongues (Mercantile, Speechcraft
and Personality +8), now in the Chorrol sack: worth wearing to sell. The effects are read from `Oblivion.esm`. Not yet
seen in play.

## What to do differently in the next new game

The user saw it first: at `nat_01_t_t05393` she had 49 minor gains and 3 major ones since the class choice, and was
still level 1. The minor ranks are kept, but gains past ten in an attribute earn nothing at the level-up: Speed had 25,
Endurance 17, Willpower 13.

1. **Gear first.** Join both guilds, then fast travel to Leyawiin and Skingrad for steel and hammers before the first
   lair. She fought for days in fur, with broken shields and no hammer.
2. **Spend major gains from the start.** A perfect level is 10 major gains (Blade and Heavy Armor) and about 20 minor
   ones. Use the sword and heavy armor in every ordinary fight, and minor skills only for what the majors do not cover.
3. **Stop each minor skill at ten gains for its attribute.** Then turn to the next one, or finish the level.
4. **Train Block with `spar`** on one weak foe, and Restoration with `practice`. Both are single actions.
5. **Collect food in pairs** from the first inn on. Ten of each of two foods is a batch for Alchemy.
6. **Start the storage test on the first day**, so that it is done when the pack fills up.
7. **Leave lairs of eight or more** until she has steel, a whole shield and a hammer.

## Known risks

- **Hammers.** `repair` uses every hammer carried. Ready needs 10.

- **Pace.** 75 earlier self-directed preparation runs with recorded outcomes made 2 level-ups in 6,856 model turns. Many were short tests.
- ~~**Character creation.** No recorded run made a custom class.~~ `nat_01_d` did, with the right race, sex, sign and seven majors ([AI-366](../AI-366/README.md)).

## Ready, and Kvatch closed (2026-12-23)

**Ready:** 100 percent at `nat_01_zzzi_t00634`, level 6, no deaths. 219 health, Restoration 69, Blade 46, Heavy Armor 56, steel in
every slot, 22 home-brewed healing potions (798 health), 10 hammers, 106 spare weight, both spells.

**The bar, set by the user on 2026-12-23:** take the Sigil Stone, then repeat the whole run unaided, without big mistakes or
getting stuck. It replaces "2 of 3 runs".

| Run | From | Result | What stopped it |
|---|---|---|---|
| `shara_kv_01` | the ready save | Failed, stalled at full health | A Scamp on a ledge that could not reach her ([AI-369](../AI-369/README.md)) |
| `shara_kv_a1` | the portal | Failed, stopped | Retreated from one Clannfear seven times ([AI-371](../AI-371/README.md)) |
| `shara_kv_p1` to `p3` | later saves | Practice. Stone taken in `p3` | Could not aim at the Keeper's body ([AI-370](../AI-370/README.md)) |
| **`shara_kv_full1`** | **the portal** | **Passed.** 26 of 26 attackers dead, lowest health 100 of 219, 176 decisions, 32 min | |
| **`shara_kv_full2`** | **the portal** | **Passed.** 22 of 23 attackers dead, lowest 91, 180 decisions, 32 min | The one left, `FF001879`, had no way to her when last seen, nor she to it |
| **`shara_kv_full3`** | **the portal** | **Passed.** 30 of 30 attackers dead, lowest 101, 202 decisions, 36 min | |

**Three of three**, one life each, same save, same frozen code. No healing potion was used in any of them. So the older bar
(2 of 3, every attacker dead) is met as well, by the first and the third.

`shara_kv_full1` ran on frozen code (`kvatch_shara_5`) with no pause and no help: 176 decisions, 32 minutes.
Still slow, not harmful: stops at trap warnings and at the walk timer ([AI-368](../AI-368/README.md)), and a Churl one level
up in the top chamber that she waited for.
