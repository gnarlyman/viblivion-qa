# AI-364 · Does Shara’s preparation make sense?

**AI Play / preparation and decision quality.** I followed `nat_01_v` from `nat_01_u_t02745`, build 357 [main 786d007](https://github.com/new-coke/viblivion/commit/786d007f2cd0a18eb15ec78caee370aec3548522), frozen `natural_22` (`aea4150c51a9`, 141/141 file hashes matched). Earlier sessions on build 323 do not count as clean-main evidence.

**Result.** A stop request ended this segment after 117 decisions. Shara was at 130/130 HP and carried eight repair hammers, up from one. She gained one Acrobatics and one Athletics rank across 27 checkpoints. She took no fights, and Strength stayed at 6/10. This segment provides no combat verdict.

**First change to try.** Before offering a storage trip, name an eligible stack and show how much room it would free. The two completed storage visits (m0–17 and m57–79) used 41 of 117 decisions and freed 2.5 weight in total. That count excludes the final unfinished visit and the shorter detour after m24. A useful comparison on the next segment is how much weight each completed trip frees and whether Shara makes progress toward her missing Strength gains.

## Player review

Numbers prefixed **m** are zero-based model decisions in [turns.jsonl](file:///E:/ViblivionQA/ai_sessions/nat_01_v/turns.jsonl). The ranges include both ends. Count a detour when roughly six or more decisions go into repeating a check, pursuing a stale lead or doing work a player could skip. Ordinary travel, useful shopping and purposeful fights can take longer without qualifying.

### m0–17 · Rechecking the same pack next to the sack

**18 decisions, 2.5 weight freed.** Shara opened at 204.5/250. She checked the inventory, tried to deposit her only light gauntlets at m2, opened the sack and paged through [apparel](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t0007.png) and [weapons](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t0008.png). After seeing only the equipped longsword and the training mace she asked about weapons again at m10. She retried the same refused gauntlet deposit at m12. The sole transfer was [five Weak Potions of Sorcery](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t0031.png) at m16. She checked selling at m17 and moved on at m18.

**Player alternative.** Keep the practice gear and leave for the free hammers with 45.5 spare. If more room is needed now, store the six Cheese Wheels (`00033669`, 3 each). That buys 18 weight in one stack. The opening pack had 56 weight of ingredients, calculated from its counts and the master’s INGR DATA weights. Cheese Wheels give Restore Fatigue first, and six cannot meet the ten-per-ingredient batch threshold. They can be collected again later. A 100-weight margin matters at departure for Kvatch. Reopening the same sack on every preparation trip to reach that margin delays training.

**Why it recurs.** The opening readiness card’s only immediate action was `store`. It did not name a stack. The first goal was the Skingrad guild’s hammers. Show one concrete candidate with total weight saved, omit protected gear, and retire that suggestion when the pack and shelf no longer offer a useful transfer.

### m18–28 · A second storage plan without new loot

The walk out of the tower was necessary. The avoidable part was m22–28. Shara detoured into the Chorrol basement for supplies, searched three containers at m24 and took nothing. She then surveyed and started back toward the tower to store items at exactly the same 202 weight. She changed her mind at m28 and attempted fast travel indoors. She got outside and travelled successfully at m31.

**Player alternative.** From the guild hall, go straight outside and travel to Skingrad. Remember the prior legal [Chorrol hammer pickup](file:///E:/ViblivionQA/ai_sessions/nat_01_g/frames/t3040.png) on this save lineage. At `nat_01_g` t3185, manual activation of `000C861A` took the hammer count from zero to one with no crime warning. The run continued through `nat_01_g_t03341`. This is historical inventory evidence only. The opening search record in v had no entry for that reference. The hammer was absent from the nearby observations at m24 even 105 units from its original coordinates. Remember confirmed pickups separately from attempts, and reconsider after fresh evidence of a refill.

### m32–44 · A productive trip with one missed hammer

No six-decision detour here. Each travel timeout made progress (8,233 → 5,627 → 3,048 → 399 route units). At t492 the game reported no crime warning on `000C8799`. The [pickup](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t0450.png) raised the hammer count from one to two. The second hammer `000C8798` was still nearby. At m42 the model described it as visible, but [the view](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t0478.png) and [the next attempt](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t0499.png) show wooden rails obstructing the crosshair. Try a side step for a different angle before leaving. Distinguish an obstructed approach from a confirmed pickup.

### m57–79 · Skingrad to Chorrol to store weightless Wrist Irons

**23 decisions, zero weight freed.** After foraging, Shara still had 43.1 spare. Her pack had gained just 4.9 weight since the previous storage visit. The readiness card again suggested going to Chorrol to store spare gear. She travelled there, went through the guild and tower, opened the sack and saw [the same two weapons and fur gear](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t1481.png). At m72 she deposited Wrist Irons (`000BE335`, weight 0). At m75 she tried to deposit the protected Fur Gauntlets for the third time. She [reopened the sack](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t1495.png) and closed it. Weight remained 206.9/250 throughout. The exit trip is additional.

**Player alternative.** Travel from Skingrad straight to Cheydinhal for the other guild hammers. Check the weight of the proposed deposit before recommending an intercity trip. Keep the 100-spare departure requirement and separate that from a mid-training alert. At m57 the card also suggested gathering 17 plants at the location where the last gather ended `none_left`. Prefer an actual source of Carrot or Corn (nine of each carried) over a repeat sweep of exhausted ground.

### m80–104 · Cheydinhal was worth the trip

At m80 Shara tried fast travel indoors again, then went outside and succeeded at m87. She took both placed hammers, [`000C8601`](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t2074.png) and [`000C8602`](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t2087.png), at t2191 and t2205. Each showed `crime_warning=false`. The count went 3 → 4 → 5. Two more came from barrels at m95 and m104. Even the second basement search paid off. It reached a loose hammer the first one missed.

**The hammer advice then lost track of reality.** The Skingrad save `nat_01_v_t00578` marked both `000C8799` and `000C8798` searched. Only the first came into the pack. Conversely, the manual Chorrol pickup was absent from the search record. Keep a reason per reference so the planner can tell “taken” from “approach failed”.

**A smaller waste at m100.** The test action automatically chose Aloe Vera Leaves (`000A7924`) to [start a second storage test](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t2136.png). A second site can be useful, but that ingredient’s second effect is Restore Health. I replayed the actual test menu. Crab Meat (`0003366C`, t2251) and Flour (`00033674`, t2253) both passed the same eligibility checks at one gold each. Neither has Restore Health in its first two effects. Prefer either and keep the aloe for brewing.

### m105–116 · Another trip to the same sack

The search outside at m108 was worthwhile. Two more hammers from barrels brought Shara to eight. At m109 the only immediate suggestion was to store spare gear. Shara spent m109–116 on the trip to Chorrol, reaching [the tower trapdoor](file:///E:/ViblivionQA/ai_sessions/nat_01_v/frames/t3221.png) before the stop request. No deposit was attempted during these eight decisions. The next session resumed from `nat_01_v_t03351`.

**Player alternative.** Check the inventory in Cheydinhal first. There were 29.6 units free. The new Leather Gauntlets freed the old Fur Gauntlets for disposal, but those plus the Gold Trimmed Shoes weighed only 3.5. Sell them locally if convenient. Combine storage with another reason to visit Chorrol, or identify a heavier stack worth the trip before travelling.

## Advice checks

These are offline tests of the frozen logic with installed `Oblivion.esm` data. The hypothetical changes to the inventory and skill counts below never touched a save.

### Free gear

- **Passed on entry.** With the actual rank-zero Fighters Guild membership (`0002228F`), the first recommendation was two hammers in Skingrad (`000C8798`, `000C8799`). Bravil Wizard’s Grotto had no city tag. Treat any placement as a lead. The live crime warning still decides whether taking the item is legal.
- **A short list can hide four eligible hammers.** Keep the opening pack and also mark `000C8576`, `000C8798`, `000C8799`, `000C8601`, `000C8602` searched. `tracker._free(s, "hammers")` now returns an empty string. `free_gear.offers` puts the remaining guild hammers at positions 17–20 in Leyawiin (`000C8574`), Bruma (`000C85DF`), Chorrol (`000C861A`) and Bravil (`000C85CF`). Filter for eligible guild halls and the needed item before applying the nine-place limit. Consider the current town first.
- **Check the actual target.** An Iron Shield has rating 12. It improves on the Fur Shield but falls short of `readiness.ARMOR["shield"]` at 13.5. Treat such a find as an interim upgrade. A Steel Shield (`00023923`) meets the threshold.

### Enchanted gear

- **Two amulets for one neck.** With neither worn, `bonuses.to_put_on` offers Amulet of Reflection (`0009845B`, 20%) followed by Base Amulet of Reflection (`000937FA`, 14%). Both get “always” advice. `loot._Search.wear` records success after each click, so a weaker second choice can displace the first. Choose one, recheck the final outfit, and leave incomparable benefits to the player.
- **One ring can wrongly block two hands.** With Base Ring of Health (`00091C21`) worn, Base Ring of Strength (`00091ABF`) gets no automatic slot. Both masks are 64. [Actor.cpp](https://github.com/new-coke/viblivion/blob/786d007f2cd0a18eb15ec78caee370aec3548522/src/Oblivion/AI/Actor.cpp#L5506-L5542) uses the other hand when one ring is worn. Track ring occupancy separately.
- **Apron of the Master Artisan** (`000CA122`) recommends repair and brewing. Keep the repair advice. [RepairMenu.cpp](https://github.com/new-coke/viblivion/blob/786d007f2cd0a18eb15ec78caee370aec3548522/src/Oblivion/Interface/Menus/RepairMenu.cpp#L573-L631) reads current Armorer. [AlchemyMenu.cpp](https://github.com/new-coke/viblivion/blob/786d007f2cd0a18eb15ec78caee370aec3548522/src/Oblivion/Interface/Menus/AlchemyMenu.cpp#L454-L480) reads base Alchemy for effects, and [potion strength](https://github.com/new-coke/viblivion/blob/786d007f2cd0a18eb15ec78caee370aec3548522/src/Oblivion/Interface/Menus/AlchemyMenu.cpp#L708-L710) uses [base skill and luck](https://github.com/new-coke/viblivion/blob/786d007f2cd0a18eb15ec78caee370aec3548522/src/Oblivion/AI/Actor.cpp#L7920-L7924). The skill read comes from [TESNPC.cpp](https://github.com/new-coke/viblivion/blob/786d007f2cd0a18eb15ec78caee370aec3548522/src/TESShared/TESNPC.cpp#L504-L510). Fortify Alchemy +7 does not unlock the next ingredient effect or improve that strength calculation.
- **Stored gear.** The opening trusted sack `00024B4B` held Robe of Glib Tongues (`000478A5`). The original card showed its three bonuses only when carried. Replaying the opening save through the updated storage summary also showed +8 each to Mercantile, Speechcraft and Personality and when to wear it. The saved receipt stayed identical. This was an offline check after the `natural_23` freeze.

### Leveling

At m0, Endurance/Strength/Willpower gains were 17/6/13 with four major gains left. `_open_row` advised Blunt and at least one minor gain. The goal card said all four could come from Blade. Start with the mace on a lone weak opponent and verify the heavy pieces actually came off. If Heavy Armor rises first, four remaining Strength gains cannot all come from Blade.

The one-gain reserve assumes this equipment swap always happens. It skips strong foes, multiple foes and low health. At eight majors used with 15/5/10 gains, a 150 HP foe at 852 is allowed, the sword comes out and heavy gear stays on. One Blade and one Heavy Armor gain lock in +5/+3/+5 when other attributes are zero. The [control](leveling_review.md#one-remaining-major-gain-as-a-reserve) with two reserved gains stops the optional attack. Keep the larger reserve until a safe practice setup is observed. Always allow defense.

**Recheck on the next freeze.** I loaded the play package separately from `natural_22` and `natural_23` (`95afa970cfc9`, 141/141 hashes matched). In the case above, `preparation._ends_the_level` allowed the 150 HP target in 22 and refused it in 23. Both allowed a lone 40 HP target at the same distance. Both plans still showed one safe gain. The dispatch check now covers the strong-foe example. The test does not establish that a requested outfit change succeeded in game.

## Live follow-up · nat_01_w

[Model decisions and inventory observations](file:///E:/ViblivionQA/ai_sessions/nat_01_w/turns.jsonl) on build 357, `natural_23`. The resume point precedes the end of `nat_01_v`, so the final decisions in that session overlap the new branch.

**Storage.** At m0–6 Shara repeated the tower survey, opened the [Chorrol sack](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t0029.png) and closed it. Weight stayed at 220.4. Checking the Crumbling Mine barrel `000CB070` at m34 was useful. The Alkanet Flower was still there after over 84 hours away. At m47–50 she returned to retrieve the flower, adding 0.1 weight. At m58–61 she went [back to the barrel](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t0862.png) again. At m60 she explicitly noted the conflict between the storage prompt and readiness. The attempted deposit of her only Leather Gauntlets at m61 was correctly refused. She needed them at m64.

**Training.** At m30 the mace and light outfit worked. All four steel pieces came off. At m38 the level card advised Blunt, the gear card called the light pieces the wrong kind, and the goals card said all four Strength gains could come from Blade. Shara spent m38–46 [putting the steel back on](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t0726.png) and [switching to the sword](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t0731.png). After the next successful change to light gear at m66 she spent m71–82 [putting the armor back on again](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t1286.png). That is 21 manual decisions in two changes. Explain that the next attack will choose gear for that foe. Keep both sets and check the actual outfit before relying on the training plan.

**A failed swap matters.** At m64 the mace and Leather Gauntlets went on, but the [inventory warning](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t0931.png) said “You cannot change weapons while attacking.” All four steel pieces remained equipped through t1000 and the fight. The next card still showed four major gains available. The same four pieces came off at m66. The m64 observation demonstrates exposure to an extra Heavy Armor gain. No lost bonus was observed there.

**What the saves show.** Between t00515 and t01627, four kills took Blunt 23 from 3.42 to 8.92 usage (estimated 15% to 41% of the next rank). Only t00818–01141, which contains the m64 fight, moved Heavy Armor 43. Usage rose from 28.25 to 30.75, about 86% to 93%. At m105–108 Shara manually [switched back to the sword](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t1509.png), bringing the three inventory detours to 25 decisions. She finished at 130 HP after 115 decisions. Strength stayed at 6/10.

**A wait mistaken for a search.** Shara had dead bandit `FF000D2D` under the crosshair at t1263 when she [opened Wait](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t1190.png). That menu (1012) put the bandit on the list of opened bodies. Automatic looting at m67 skipped it. She explicitly selected the body at m68 and [found a lockpick](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t1228.png) at t1304. Replaying the same five menu transitions after the working-tree fix counted all four actual openings (1008) and skipped Wait. The repeated requests at m91, m92, m101 and m104 targeted already searched corpses and used zero game steps each. A searched marker on visible bodies would save the decisions.

**Which trips to recommend.** After a second rejected attempt to store the Leather Gauntlets at m89, Shara [left the Gold Trimmed Shoes](file:///E:/ViblivionQA/ai_sessions/nat_01_w/frames/t1340.png) in crate `000CB036` at m90, freeing 2.5 weight. Through m90 the game showed 66 storage suggestions. Replaying the recorded observations with the `natural_24` policy leaves eight. Trips to trusted sites require at least 10 spare weight. Once one permitted site is trusted, extra trials are offered in passing. The barrel and crate were still suggested at m33–34 and m86–87. This measures recommendations on the recorded path. The shorter list might have changed the path itself.

**Reporting check.** The [result](file:///E:/ViblivionQA/ai_sessions/nat_01_w/result.json) reported three Destruction gains. Turns 663, 664 and 666 showed the same HUD message. The verified start save had Destruction 5, checkpoint 669 had 6, and the last checkpoint 1778 still had 6. No later notice appeared. Count one gain. A proposed correction replayed `nat_01_u` and `nat_01_v` without changing their correct results. Skill increases after the last checkpoint still depend on HUD evidence.

## Black Rock Caverns ? nat_01_x

[Decisions and observations](file:///E:/ViblivionQA/ai_sessions/nat_01_x/turns.jsonl) on build 357, `natural_26`, from `nat_01_w_t01778`. Here m means model decision and t means journal turn. Frame numbers can differ from both.

**Keep the steel on while enemies can follow.** At m9 the isolated bandit was good practice. Shara recovered to 130 HP. She put her armor back on, but [the sword swap failed](file:///E:/ViblivionQA/ai_sessions/nat_01_x/frames/t1077.png) during the last swing. At m14 she fled a group through door `0001C59B`. At m15 only one bandit was visible, 772 units away. Despite the pursuit warning she took off four steel pieces to train. By t1341 three bandits were within 300. She killed one, fell from 120.8 to [51.6 HP](file:///E:/ViblivionQA/ai_sessions/nat_01_x/frames/t1432.png) and spent m16?22 [putting armor back on](file:///E:/ViblivionQA/ai_sessions/nat_01_x/frames/t1434.png). Keep combat equipment on until the pursuit clears.

**Stop repeating a failed escape.** In 65 decisions at m24?88 Shara crossed between `0001C4FF` and `0001C59B` 15 times. Both `FF000D6E` and `FF000D78` appeared at the next decision every time, never farther than 227. Compare [m55](file:///E:/ViblivionQA/ai_sessions/nat_01_x/frames/t1506.png) and [m88](file:///E:/ViblivionQA/ai_sessions/nat_01_x/frames/t1581.png). She opened inventory 14 times, [drank](file:///E:/ViblivionQA/ai_sessions/nat_01_x/frames/t1461.png) three potions for 60 HP and took 25.3 damage without attacking. After both follow out and back, try a different exit or defend in place and finish one.

**Advice replay.** Across all 117 decisions the shared planner recognized 53 observations after failed round trips. It removed 52 approaches and 15 overlapping activation suggestions for that door. No options changed on `nat_01_u`, `v` or `w`. Direct player control stays available. This checks advice only. The frozen `natural_27` snapshot predates this change.

## Returning to the bandits ? nat_01_y

Build 357, `natural_28` (`e9ffb4b076be`, 141 files checked). Compare the [journal](file:///E:/ViblivionQA/ai_sessions/nat_01_y/turns.jsonl) with the [prompts actually sent](file:///E:/ViblivionQA/ai_sessions/nat_01_y/driver_io.jsonl).

**Separate the reload from the decision.** In `nat_01_x` the two followers were absent just before the quicksave at t1672. They appeared 31 world frames later during that action, 57 and 179 units away. On resuming the same node neither was visible for the entire first decision. The game [refused to wait](file:///E:/ViblivionQA/ai_sessions/nat_01_y/frames/t0001.png). Shara [cast healing spells](file:///E:/ViblivionQA/ai_sessions/nat_01_y/frames/t0076.png) in place for a net 63 HP, reaching 129.6. No door advice was involved. She then killed `FF000D6C` alone, searched the area and repaired her equipment.

**A useful retreat has an end.** At m7 Shara went back to the main chamber with 130 HP. At m9 and m11 she tried crossing away from the pair. Both followed. The m12 and m13 prompts warned that the same pair had followed both ways and gave their health as 9 and 18. She [backed away on foot](file:///E:/ViblivionQA/ai_sessions/nat_01_y/frames/t0481.png), then explicitly cited the failed split and chose a guarded attack. She killed [the 9 HP bandit first](file:///E:/ViblivionQA/ai_sessions/nat_01_y/frames/t0502.png) at m13 and [the other alone](file:///E:/ViblivionQA/ai_sessions/nat_01_y/frames/t0539.png) at m14. She reached 80.2 HP in combat, then recovered to 130. Both warnings ran together. One fight cannot establish which changed the choice.

**Keep the sword in hand.** At t514 the first fight ended at 105.1 HP. Shara waited 50 frames for the swing to finish before [putting her mace back on](file:///E:/ViblivionQA/ai_sessions/nat_01_y/frames/t0510.png). The other bandit hit for 12.51 during that wait at t516. She immediately drew the same sword. Replaying the revised outfit selection on m13?14 skips both mace swaps and preserves all five armor restorations after training at m2. Avoided damage remains unmeasured.
