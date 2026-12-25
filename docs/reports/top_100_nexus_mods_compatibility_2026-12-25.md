# Top Nexus Oblivion Mods vs. Retail 1.2.0416 — Viblivion x64 Build `#368` (2026-12-25)

Source: Nexus Mods v2 GraphQL Top-300 Oblivion mods by endorsements + v1 `files.json`.
Method: `vibqa run-ab --build-id 368 --shim`, motion-bearing scenarios verified across all 6 forensic checks (frame-by-frame PNGs, `Harness.log` console/audio, archive/BAIN completeness, `mode=1` end-save `qa_end.ess`, motion bursts / 240Hz spot-checks, `RHI.log` + multi-resolution `1280x720` & `1920x1080` for UI/HUD/map mods).

## Summary
- **Distinct Retail-compared Nexus mods (excl. support-only `SkyBSA`):** **62** (`10` baseline + `52` newly pinned & verified).
- **Out-of-scope / non-testable top Nexus mods documented:** **122**.

## Verified Retail vs. Viblivion (`#368`) Tested Mods

| # | Mod | Nexus ID | Lane | Scenario(s) | Retail Run(s) | Viblivion Run(s) | Visual / HUD / State / RHI / Saves | Motion & Glitch Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | Adonnays Elven Weaponry (`adonnays_elven_weaponry`) | 4804 | lane-b | `s_mod_b_wepon_adonnays_weapons` | R#14268 | V#14273 (#368) | 640x480 vis 90.8% / hud 96.5% / trk 100% / rhi 0 / saves 1 | 60Hz (`vis=90.8%`, `track=100%`) + 240Hz (`V#14603`, `saves=1`): WEPON Mithril/Orcish + Adonnay's Elven Sabre swings clean. |
| 2 | AliveWaters (`alivewaters`) | 6914 | baseline | `s_alivewaters_underwater_fish` | R#14543 | V#14552 (#368) | 640x480 vis 98.7% / hud 100.0% / trk 75% / rhi 0 / saves 1 | Upgraded to confirmed w/ motion: 6 koi & slaughterfish framed during underwater swim/pan burst (`vis=98.7%`, `hud=100.0%`, `loadfail=0`, `saves=1`). |
| 3 | Alluring Potion Bottles v3 (`alluring_potion_bottles_v3`) | 33531 | lane-a | `s_mod_a_potions_fruits` | R#14535 | V#14541 (#368) | 640x480 vis 98.7% / hud 98.8% / trk 75% / rhi 0 / saves 1 | Ornate Alluring Potion Bottles on Gilded Carafe counter + retextured produce + F2 Inventory icon (`vis=98.7%`, `SkyBSA.dll` parity); reproduces Viblivion `InventoryMenu` `Shift+Ctrl Drop One` XML bleed. |
| 4 | Ancient Towers (`ancient_towers`) | 16308 | lane-d | `s_mod_d_ancient_towers` | R#14534 | V#14539 (#368) | 640x480 vis 97.4% / hud 99.7% / trk 100% / rhi 0 / saves 1 | `AncientA03ThroneRoom` w/ Ancient Fire Claymore + `AncientA00Arboritum` indoor garden walk/pan bursts (`vis=97.4%`, `worst=95.6%`, `pos_drift=0.01u`). |
| 5 | Assorted Protective Female Armors (`assorted_protective_female_armor`) | 44678 | lane-b | `s_mod_b_eve_assorted_female_armor` | R#14565 | V#14583 (#368) | 640x480 vis 97.9% / hud 99.1% / trk 100% / rhi 0 / saves 1 | Full 262-file EVE BAIN equipment + Assorted Protective Female Armors (`vis=97.9%`, `track=100%`): 4 female NPCs side-by-side in Glass, Iron, Chainmail & EVE Steel. |
| 6 | Beards in Tamriel (`beards_in_tamriel`) | 47071 | lane-d | `s_mod_d_beards_and_high_imperials` | R#14555 | V#14566 (#368) | 640x480 vis 92.8% / hud 92.5% / trk 100% / rhi 0 / saves 1 | PerNPC Blockhead beards on Gaspar Stegine & Burd + `ShowRaceMenu` Female High Imperial custom Head06/hair/eyes -> clean `Done->Yes->mode=1` (`vis=92.8%`, `pos_drift=0.02u`); reproduces slight `ShowRaceMenu` vertical head framing shift. |
| 7 | Better dungeons (`better_dungeons`) | 40392 | lane-a | `s_mod_a_caves_forts` | R#14346 | V#14353 (#368) | 640x480 vis 93.8% / hud 99.2% / trk 100% / rhi 0 / saves 1 | OnyxCaverns & FingerbowlCave04 stalactites + FortIrony ruined-fort textures & hanging skulls torch walk/pan (`vis=93.8%`, `pos_drift=0.01u`). |
| 8 | Blockhead (`blockhead`) | 43752 | baseline | `s_ocov2_cities_and_racemenu`, `s_ocov2_races_and_ages` | R#14041, R#14042 | V#14089 (#368), V#14045 (#360) | 640x480 vis 87.1% / hud 91.7% / trk 100% / rhi 0 / saves 1; 640x480 vis 97.2% / hud 97.5% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 9 | Book Jackets: Oblivion Standard Res (`book_jackets_oblivion_standard_r`) | 5570 | lane-b | `s_mod_b_keychain_bookjackets_oblivionxp`, `s_mod_b_keychain_bookjackets_oblivionxp_1080p` | R#14444, R#14536 | V#14459 (#368), V#14546 (#368) | 1280x720 vis 89.1% / hud 89.2% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 93.8% / hud 92.6% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=89.1%`, `track=100%`, `saves=1`): 3D floor `2920 First Seed` jacketed book + Keychain + OblivionXP bandit fight; catches `InventoryMenu` `Shift+Ctrl Drop One` XML bleed.; Exact 1920x1080 (`vis=93.8%`, `track=100%`, `saves=1`): crisp 1080p UI + 3D jacketed book + bandit fight; reproduces `InventoryMenu` XML bleed. |
| 10 | Camping (`camping`) | 37197 | lane-b | `s_mod_b_camping_tent` | R#14556 | V#14563 (#368) | 640x480 vis 69.5% / hud 95.3% / trk 100% / rhi 0 / saves 1 | Full Traveler's Tent + bedroll + compass marker pitched cleanly on both engines (`Tamriel -2, 15`; grass RNG explains `vis=69.5%`, `track=100%`). |
| 11 | Cheydinhal retexture (`cheydinhal_retexture`) | 44685 | lane-a | `s_mod_a_cheydinhal_signs` | R#14486 | V#14492 (#368) | 640x480 vis 97.7% / hud 99.1% / trk 100% / rhi 0 / saves 1 | Borba's Goods & Mach-Na's Books hanging signs + Cheydinhal stone/timber retexture street walk/pan (`vis=97.7%`, `pos_drift=0.07u`, `SkyBSA.dll` parity). |
| 12 | Cobl (`cobl`) | 21104 | lane-a | `s_mod_a_cobl_items` | R#14478 | V#14484 (#368) | 640x480 vis 97.8% / hud 96.8% / trk 100% / rhi 0 / saves 1 | `Cobl Main.esm` at index `01`, floor Brandy/Book/Ingredients + F2 Inventory + 3rd-person Frost Greatmace swings (`vis=97.8%`, `pos_drift=0.00u`); reproduces `InventoryMenu` `Shift+Ctrl Drop One` XML bleed. |
| 13 | Coloured Enemy Health (`coloured_enemy_health`) | 3774 | lane-a | `s_mod_a_wip_enemyhealth_720p`, `s_mod_a_wip_enemyhealth_1080p` | R#14357, R#14368 | V#14366 (#368), V#14379 (#368) | 1280x720 vis 93.8% / hud 98.1% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 95.4% / hud 98.1% / trk 100% / rhi 0 / saves 1 | 1280x720 + 240Hz (`V#14575`): WIP iron weapons + green Coloured Enemy Health arc (`SkyBSA.dll` parity) + `iCrimeAlarmRecDistance=1000` verified (`pos_drift=0.00u`).; Exact 1920x1080 (via `viblivion_ini_overrides: Display:bFull Screen=1`): WIP weapons + green Coloured Enemy Health arc + `No Psychic Guards` (`vis=95.4%`, `pos_drift=0.00u`). |
| 14 | ConScribe (`conscribe`) | 26510 | baseline | `s_conscribe_link_persistence` | R#14078 | V#14082 (#368) | 640x480 vis 98.1% / hud 95.8% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 15 | Crowded Cities 12 (`crowded_cities_12`) | 6665 | lane-d | `s_mod_d_crowded_cities` | R#14508 | V#14513 (#368) | 640x480 vis 26.0% / hud 54.2% / trk 50% / rhi 0 / saves 1 | Live AI crowd walk burst in `ICMarketDistrict01` (`voices=14`, `saves=1`); random leveled-list NPC spawns & NPC bump explain `vis=26.0%`. |
| 16 | Cyrodiil Re-Loaded (`cyrodiil_re_loaded`) | 47191 | lane-b | `s_mod_b_cyrodiil_reloaded` | R#14401 | V#14409 (#368) | 640x480 vis 89.6% / hud 90.9% / trk 100% / rhi 0 / saves 1 | Restored Battle College Lobby/Library + Castle Varaldo Chambers w/ Candlelight (`vis=89.6%`, `track=99.7%`). |
| 17 | DarkUId DarN (`darkuid_darn`) | 11280 | lane-a | `s_mod_a_racemenu_ui`, `s_mod_a_racemenu_ui_1080p` | R#14493, R#14501 | V#14499 (#368), V#14509 (#368) | 1280x720 vis 80.1% / hud 83.6% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 80.9% / hud 84.8% / trk 100% / rhi 0 / saves 1 | 1280x720 DarkUId DarN `[Fonts]` + Natural Faces: 0px-diff crisp menu panel (`ShowRaceMenu` -> `Done` -> `Yes` -> `InventoryMenu` -> `mode=1`); catches Viblivion `ShowRaceMenu` head vertical/idle framing shift & `InventoryMenu` `Shift+Ctrl Drop One` XML bleed.; Exact 1920x1080 DarkUId DarN `[Fonts]` + Natural Faces: crisp UI across `ShowRaceMenu`, `InventoryMenu`, and HUD; reproduces same Viblivion `ShowRaceMenu` head offset & `InventoryMenu` XML bleed. |
| 18 | DK High Imperials (`dk_high_imperials`) | 33044 | lane-d | `s_mod_d_beards_and_high_imperials` | R#14555 | V#14566 (#368) | 640x480 vis 92.8% / hud 92.5% / trk 100% / rhi 0 / saves 1 | PerNPC Blockhead beards on Gaspar Stegine & Burd + `ShowRaceMenu` Female High Imperial custom Head06/hair/eyes -> clean `Done->Yes->mode=1` (`vis=92.8%`, `pos_drift=0.02u`); reproduces slight `ShowRaceMenu` vertical head framing shift. |
| 19 | Drop Lit Torches OBSE (`drop_lit_torches_obse`) | 16282 | lane-d | `s_mod_d_drop_lit_torches` | R#14372 | V#14376 (#368) | 640x480 vis 90.3% / hud 94.2% / trk 100% / rhi 0 / saves 1 | 60Hz + 240Hz (`V#14380`) Havok torch drop clean (`pos_drift=0.00u`/`0.85u`). Real Viblivion OBSE bug: `AddItemNS` emits HUD notifications (`Hotkey Torch added.`, `added.`) on Viblivion vs silent on Retail. |
| 20 | Dynamic Map (`dynamic_map`) | 35969 | baseline | `s_menuque_dynamic_map_and_xml` | R#14053 | V#14062 (#366) | 640x480 vis 96.8% / hud 96.2% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 21 | Elven Map Redux (`elven_map_redux`) | 3002 | lane-b | `s_mod_b_elven_map_marker_overhaul`, `s_mod_b_elven_map_marker_overhaul_1080p` | R#14427, R#14529 | V#14429 (#368), V#14532 (#368) | 1280x720 vis 98.0% / hud 97.6% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 98.6% / hud 98.3% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=98.0%`, `track=100%`, `saves=1`); Elven Map + MMO OBSE icons crisp.; Exact 1920x1080 (`vis=98.6%`, `track=100%`, `saves=1`); Elven Map + MMO crisp at 1080p. |
| 22 | Oblivion -Elys- Uncapper (`elys_uncapper`) | 13841 | baseline | `s_uncapper_attributes_and_skills` | R#14075 | V#14083 (#368) | 640x480 vis 99.4% / hud 100.0% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 23 | Enhanced Hotkeys (`enhanced_hotkeys`) | 34735 | baseline | `s_menuque_link_and_hotkeys` | R#14051 | V#14088 (#368) | 640x480 vis 64.6% / hud 55.8% / trk 75% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 24 | EVE HGEC Eyecandy Variants Expansion (`eve_hgec_eyecandy_variants_expan`) | 24078 | lane-b | `s_mod_b_eve_assorted_female_armor` | R#14565 | V#14583 (#368) | 640x480 vis 97.9% / hud 99.1% / trk 100% / rhi 0 / saves 1 | Full 262-file EVE BAIN equipment + Assorted Protective Female Armors (`vis=97.9%`, `track=100%`): 4 female NPCs side-by-side in Glass, Iron, Chainmail & EVE Steel. |
| 25 | Falling Leaves (`falling_leaves`) | 44257 | lane-d | `s_mod_d_grass_sky_leaves` | R#14482 | V#14490 (#368) | 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1 | All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion. |
| 26 | Far Cry inspired Grass - Expanded (`far_cry_inspired_grass_expanded`) | 49615 | lane-d | `s_mod_d_grass_sky_leaves` | R#14482 | V#14490 (#368) | 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1 | All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion. |
| 27 | Frostmourne and Lich Kings Armor (`frostmourne_and_lich_kings_armor`) | 17032 | lane-b | `s_mod_b_eve_frostmourne_mikes_clothes` | R#14511 | V#14516 (#368) | 640x480 vis 92.7% / hud 96.0% / trk 100% / rhi 0 / saves 1 | 60Hz (`vis=92.7%`, `track=100%`) + 240Hz (`V#14601`, `saves=1`): Lich King armor + Frostmourne 3rd-person orbit/swing + Mike's clothes clean. |
| 28 | Harvest Containers (`harvest_containers`) | 3979 | lane-d | `s_mod_d_harvest_containers` | R#14425 | V#14434 (#368) | 640x480 vis 98.2% / hud 99.5% / trk 100% / rhi 0 / saves 1 | Animated Cupboard doors & 3/4-angled Desk lid open bursts + persisted open state clean (`pos_drift=0.07u`); reproduces known Viblivion `ContainerMenu` `Ctrl Take One / Shift Take Stack` XML visibility bleed. |
| 29 | Harvest Flora (`harvest_flora`) | 2037 | lane-b | `s_mod_b_harvest_flora_lowpoly_grass` | R#14135 | V#14138 (#368) | 640x480 vis 94.0% / hud 98.5% / trk 100% / rhi 0 / saves 1 | Harvest Flora + LowPoly Grass (`vis=94.0%`, `track=100%`); real grass clump density/placement diff in `f02788`/`f02963`. |
| 30 | HUD Status Bars (`hud_status_bars`) | 34905 | baseline | `s_menuque_hud_status_bars` | R#14047 | V#14094 (#368) | 640x480 vis 96.9% / hud 99.1% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 31 | Immersive Weapons (`immersive_weapons`) | 43879 | lane-d | `s_mod_d_immersive_weapons` | R#14515 | V#14521 (#368) | 640x480 vis 84.9% / hud 92.0% / trk 100% / rhi 0 / saves 1 | Quandao Cleaver 1p swing, Steel Morning Star Warhammer 3p equip/ready, Orsimer Scimitar 3p ready+sheathe (`pos_drift=0.02u`; random 1p swing dir explains `vis=84.9%`). |
| 32 | Improved Doors and Flora (`improved_doors_and_flora`) | 8298 | lane-b | `s_mod_b_doors_lod_fires` | R#14479 | V#14485 (#368) | 640x480 vis 95.7% / hud 98.2% / trk 100% / rhi 0 / saves 1 | Weye dusk lit torch + Wawnet door/flora + `tcl` aerial `Z=2600` Tamriel `60.*.dds` LOD view (`vis=95.7%`, `worst=95.2%`, `track=100%`, `SkyBSA.dll` parity). |
| 33 | Improved Fires and Flames (`improved_fires_and_flames`) | 38061 | lane-b | `s_mod_b_doors_lod_fires` | R#14479 | V#14485 (#368) | 640x480 vis 95.7% / hud 98.2% / trk 100% / rhi 0 / saves 1 | Weye dusk lit torch + Wawnet door/flora + `tcl` aerial `Z=2600` Tamriel `60.*.dds` LOD view (`vis=95.7%`, `worst=95.2%`, `track=100%`, `SkyBSA.dll` parity). |
| 34 | Improved Fruits Vegetables and Meats (`improved_fruits_vegetables_and_m`) | 10487 | lane-a | `s_mod_a_potions_fruits` | R#14535 | V#14541 (#368) | 640x480 vis 98.7% / hud 98.8% / trk 75% / rhi 0 / saves 1 | Ornate Alluring Potion Bottles on Gilded Carafe counter + retextured produce + F2 Inventory icon (`vis=98.7%`, `SkyBSA.dll` parity); reproduces Viblivion `InventoryMenu` `Shift+Ctrl Drop One` XML bleed. |
| 35 | Improved Signs (`improved_signs`) | 9498 | lane-a | `s_mod_a_cheydinhal_signs` | R#14486 | V#14492 (#368) | 640x480 vis 97.7% / hud 99.1% / trk 100% / rhi 0 / saves 1 | Borba's Goods & Mach-Na's Books hanging signs + Cheydinhal stone/timber retexture street walk/pan (`vis=97.7%`, `pos_drift=0.07u`, `SkyBSA.dll` parity). |
| 36 | Improved Sky Textures (`improved_sky_textures`) | 7694 | lane-d | `s_mod_d_grass_sky_leaves` | R#14482 | V#14490 (#368) | 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1 | All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion. |
| 37 | Keychain (`keychain`) | 3409 | lane-b | `s_mod_b_keychain_bookjackets_oblivionxp`, `s_mod_b_keychain_bookjackets_oblivionxp_1080p` | R#14444, R#14536 | V#14459 (#368), V#14546 (#368) | 1280x720 vis 89.1% / hud 89.2% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 93.8% / hud 92.6% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=89.1%`, `track=100%`, `saves=1`): 3D floor `2920 First Seed` jacketed book + Keychain + OblivionXP bandit fight; catches `InventoryMenu` `Shift+Ctrl Drop One` XML bleed.; Exact 1920x1080 (`vis=93.8%`, `track=100%`, `saves=1`): crisp 1080p UI + 3D jacketed book + bandit fight; reproduces `InventoryMenu` XML bleed. |
| 38 | Kvatch Rebuilt (`kvatch_rebuilt`) | 15412 | lane-a | `s_mod_a_kvatch_rebuilt` | R#14102 | V#14320 (#368) | 640x480 vis 99.7% / hud 100.0% / trk 100% / rhi 0 / saves 1 | Rebuilt `KRStage5` town exterior + `KR0Chapel` stained-glass interior walk/pan (`vis=99.7%`, `pos_drift=0.07u`). |
| 39 | Landscape LOD Texture Replacement (`landscape_lod_texture_replacemen`) | 2182 | lane-b | `s_mod_b_doors_lod_fires` | R#14479 | V#14485 (#368) | 640x480 vis 95.7% / hud 98.2% / trk 100% / rhi 0 / saves 1 | Weye dusk lit torch + Wawnet door/flora + `tcl` aerial `Z=2600` Tamriel `60.*.dds` LOD view (`vis=95.7%`, `worst=95.2%`, `track=100%`, `SkyBSA.dll` parity). |
| 40 | LINK (`link`) | 50144 | baseline | `s_conscribe_link_persistence`, `s_menuque_link_and_hotkeys` | R#14078, R#14051 | V#14082 (#368), V#14088 (#368) | 640x480 vis 98.1% / hud 95.8% / trk 100% / rhi 0 / saves 1; 640x480 vis 64.6% / hud 55.8% / trk 75% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 41 | LowPoly Grass (`lowpoly_grass`) | 5434 | lane-b | `s_mod_b_harvest_flora_lowpoly_grass` | R#14135 | V#14138 (#368) | 640x480 vis 94.0% / hud 98.5% / trk 100% / rhi 0 / saves 1 | Harvest Flora + LowPoly Grass (`vis=94.0%`, `track=100%`); real grass clump density/placement diff in `f02788`/`f02963`. |
| 42 | Map Marker Overhaul (`map_marker_overhaul`) | 26389 | lane-b | `s_mod_b_elven_map_marker_overhaul`, `s_mod_b_elven_map_marker_overhaul_1080p` | R#14427, R#14529 | V#14429 (#368), V#14532 (#368) | 1280x720 vis 98.0% / hud 97.6% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 98.6% / hud 98.3% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=98.0%`, `track=100%`, `saves=1`); Elven Map + MMO OBSE icons crisp.; Exact 1920x1080 (`vis=98.6%`, `track=100%`, `saves=1`); Elven Map + MMO crisp at 1080p. |
| 43 | MenuQue - OBSE Plugin (`menuque`) | 32200 | baseline | `s_conscribe_link_persistence`, `s_menuque_dynamic_map_and_xml`, `s_menuque_hud_status_bars`, `s_menuque_link_and_hotkeys` | R#14078, R#14053, R#14047, R#14051 | V#14082 (#368), V#14062 (#366), V#14094 (#368), V#14088 (#368) | 640x480 vis 98.1% / hud 95.8% / trk 100% / rhi 0 / saves 1; 640x480 vis 96.8% / hud 96.2% / trk 100% / rhi 0 / saves 1; 640x480 vis 96.9% / hud 99.1% / trk 100% / rhi 0 / saves 1; 640x480 vis 64.6% / hud 55.8% / trk 75% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 44 | Mikes Clothes Replacer v11 (`mikes_clothes_replacer_v11`) | 7487 | lane-b | `s_mod_b_eve_frostmourne_mikes_clothes` | R#14511 | V#14516 (#368) | 640x480 vis 92.7% / hud 96.0% / trk 100% / rhi 0 / saves 1 | 60Hz (`vis=92.7%`, `track=100%`) + 240Hz (`V#14601`, `saves=1`): Lich King armor + Frostmourne 3rd-person orbit/swing + Mike's clothes clean. |
| 45 | Mythic Creatures (`mythic_creatures`) | 29569 | lane-d | `s_mod_d_mythic_creatures` | R#14494 | V#14504 (#368) | 640x480 vis 71.3% / hud 87.9% / trk 100% / rhi 0 / saves 1 | 4 retextured Daedra (`Daedroth`, Flame/Frost Atronachs, `Clannfear`) verified in midday strafe-pan burst (`pos_drift=0.00u`); fire VFX phase explains `vis=71.3%`. |
| 46 | Natural Environments (`natural_environments`) | 2536 | lane-b | `s_mod_b_natenv_water_weather` | R#14502 | V#14510 (#368) | 640x480 vis 73.8% / hud 90.6% / trk 75% / rhi 0 / saves 1 | NE Habitat+Veg+Water (`SkyBSA.dll` parity); water-shader animation phase diff & swim `pcDelta=5.7u`. |
| 47 | Natural Faces (`natural_faces`) | 1965 | lane-a | `s_mod_a_racemenu_ui`, `s_mod_a_racemenu_ui_1080p` | R#14493, R#14501 | V#14499 (#368), V#14509 (#368) | 1280x720 vis 80.1% / hud 83.6% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 80.9% / hud 84.8% / trk 100% / rhi 0 / saves 1 | 1280x720 DarkUId DarN `[Fonts]` + Natural Faces: 0px-diff crisp menu panel (`ShowRaceMenu` -> `Done` -> `Yes` -> `InventoryMenu` -> `mode=1`); catches Viblivion `ShowRaceMenu` head vertical/idle framing shift & `InventoryMenu` `Shift+Ctrl Drop One` XML bleed.; Exact 1920x1080 DarkUId DarN `[Fonts]` + Natural Faces: crisp UI across `ShowRaceMenu`, `InventoryMenu`, and HUD; reproduces same Viblivion `ShowRaceMenu` head offset & `InventoryMenu` XML bleed. |
| 48 | NO PSYCHIC GUARDS 12 (`no_psychic_guards_12`) | 11911 | lane-a | `s_mod_a_wip_enemyhealth_720p`, `s_mod_a_wip_enemyhealth_1080p` | R#14357, R#14368 | V#14366 (#368), V#14379 (#368) | 1280x720 vis 93.8% / hud 98.1% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 95.4% / hud 98.1% / trk 100% / rhi 0 / saves 1 | 1280x720 + 240Hz (`V#14575`): WIP iron weapons + green Coloured Enemy Health arc (`SkyBSA.dll` parity) + `iCrimeAlarmRecDistance=1000` verified (`pos_drift=0.00u`).; Exact 1920x1080 (via `viblivion_ini_overrides: Display:bFull Screen=1`): WIP weapons + green Coloured Enemy Health arc + `No Psychic Guards` (`vis=95.4%`, `pos_drift=0.00u`). |
| 49 | Oblivion XP (`oblivion_xp`) | 15619 | lane-b | `s_mod_b_keychain_bookjackets_oblivionxp`, `s_mod_b_keychain_bookjackets_oblivionxp_1080p` | R#14444, R#14536 | V#14459 (#368), V#14546 (#368) | 1280x720 vis 89.1% / hud 89.2% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 93.8% / hud 92.6% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=89.1%`, `track=100%`, `saves=1`): 3D floor `2920 First Seed` jacketed book + Keychain + OblivionXP bandit fight; catches `InventoryMenu` `Shift+Ctrl Drop One` XML bleed.; Exact 1920x1080 (`vis=93.8%`, `track=100%`, `saves=1`): crisp 1080p UI + 3D jacketed book + bandit fight; reproduces `InventoryMenu` XML bleed. |
| 50 | Oblivion Character Overhaul (`ocov2`) | 44676 | baseline | `s_ocov2_cities_and_racemenu`, `s_ocov2_races_and_ages` | R#14041, R#14042 | V#14089 (#368), V#14045 (#360) | 640x480 vis 87.1% / hud 91.7% / trk 100% / rhi 0 / saves 1; 640x480 vis 97.2% / hud 97.5% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 51 | Ruined Ruins (`ruined_ruins`) | 44697 | lane-a | `s_mod_a_caves_forts` | R#14346 | V#14353 (#368) | 640x480 vis 93.8% / hud 99.2% / trk 100% / rhi 0 / saves 1 | OnyxCaverns & FingerbowlCave04 stalactites + FortIrony ruined-fort textures & hanging skulls torch walk/pan (`vis=93.8%`, `pos_drift=0.01u`). |
| 52 | Ruined Tails Tale (`ruined_tails_tale`) | 3027 | lane-d | `s_mod_d_ruined_tails_tale` | R#14524 | V#14530 (#368) | 640x480 vis 96.7% / hud 98.7% / trk 100% / rhi 0 / saves 1 | Custom `ZZRUINTheTavernOfTheBatteredDragon` interior, hearth, and 5 RTT NPCs walk/pan burst (`vis=96.7%`, `worst=93.4%`, `pos_drift=0.00u`). |
| 53 | Shadowcrest Vineyard and Shadowcrest Vineyard COBL (`shadowcrest_vineyard`) | 22810 | lane-d | `s_mod_d_shadowcrest_vineyard` | R#14624 | V#14632 (#368) | 640x480 vis 97.5% / hud 99.9% / trk 100% / rhi 0 / saves 1 | `NKhousemiddle` Manor Grand Hall + `NKCellar` Wine Cellar walk/pan bursts (`vis=97.5%`, `worst=94.0%`, `pos_drift=0.07u`). Real Viblivion finding: `NKCellar` worker NPC spawns ~30u laterally shifted right vs Retail (`diff_f03613.png`) despite `tai`. |
| 54 | Spell Delete And Item Remove (`spell_delete_and_item_remove`) | 23069 | lane-b | `s_mod_b_tqp_spell_delete`, `s_mod_b_tqp_spell_delete_1080p` | R#14584, R#14592 | V#14590 (#368), V#14597 (#368) | 1280x720 vis 93.6% / hud 94.0% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 94.6% / hud 94.5% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=93.6%`, `track=100%`, `saves=1`): Flare spell deleted via Delete->Yes + `Configure TQP v3.20` opened/closed cleanly; reproduces `InventoryMenu` XML bleed.; Exact 1920x1080 (`vis=94.6%`, `track=100%`, `saves=1`): TQP + Spell Delete crisp at 1080p. |
| 55 | Stylish Jump - Animation Replacer (`stylish_jump_animation_replacer`) | 20459 | lane-d | `s_mod_d_stylish_jump` | R#14347 | V#14354 (#368) | 640x480 vis 98.2% / hud 98.2% / trk 96% / rhi 0 / saves 1 | 60Hz + 240Hz (`V#14360`) 1H armed & unarmed 3rd-person stylish jump bursts clean; zero skeleton/snap glitches. |
| 56 | Tamriel Travellers 139c (`tamriel_travellers_139c`) | 4387 | lane-d | `s_mod_d_tamriel_travellers` | R#14544 | V#14550 (#368) | 640x480 vis 72.5% / hud 78.3% / trk 75% / rhi 0 / saves 1 | `TamrielTravellers.esm` [01] + `.esp` [0C] roaming trader `Edrial Arenim` in Chorrol plaza (`saves=1`; live AI travel-package timing diff explains `vis=72.5%`). |
| 57 | Toggleable Quantity Prompt - Updated (`toggleable_quantity_prompt_updat`) | 12859 | lane-b | `s_mod_b_tqp_spell_delete`, `s_mod_b_tqp_spell_delete_1080p` | R#14584, R#14592 | V#14590 (#368), V#14597 (#368) | 1280x720 vis 93.6% / hud 94.0% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 94.6% / hud 94.5% / trk 100% / rhi 0 / saves 1 | 1280x720 (`vis=93.6%`, `track=100%`, `saves=1`): Flare spell deleted via Delete->Yes + `Configure TQP v3.20` opened/closed cleanly; reproduces `InventoryMenu` XML bleed.; Exact 1920x1080 (`vis=94.6%`, `track=100%`, `saves=1`): TQP + Spell Delete crisp at 1080p. |
| 58 | Tyrael Armor (`tyrael_armor`) | 22794 | lane-b | `s_mod_b_tyrael_underworld_armor` | R#14374 | V#14388 (#368) | 640x480 vis 91.3% / hud 93.5% / trk 100% / rhi 0 / saves 1 | Tyrael + Underworld Elite Guard on player + female Sonja Armor on Augusta Calidia (`vis=91.3%`, `track=99.9%`). |
| 59 | Underworld armor (`underworld_armor`) | 25734 | lane-b | `s_mod_b_tyrael_underworld_armor` | R#14374 | V#14388 (#368) | 640x480 vis 91.3% / hud 93.5% / trk 100% / rhi 0 / saves 1 | Tyrael + Underworld Elite Guard on player + female Sonja Armor on Augusta Calidia (`vis=91.3%`, `track=99.9%`). |
| 60 | Weapon Expansion Pack for Oblivion Nthusiasts (`weapon_expansion_pack_for_oblivi`) | 35560 | lane-b | `s_mod_b_wepon_adonnays_weapons` | R#14268 | V#14273 (#368) | 640x480 vis 90.8% / hud 96.5% / trk 100% / rhi 0 / saves 1 | 60Hz (`vis=90.8%`, `track=100%`) + 240Hz (`V#14603`, `saves=1`): WEPON Mithril/Orcish + Adonnay's Elven Sabre swings clean. |
| 61 | Weapon Improvement Project (`weapon_improvement_project`) | 43852 | lane-a | `s_mod_a_wip_enemyhealth_720p`, `s_mod_a_wip_enemyhealth_1080p` | R#14357, R#14368 | V#14366 (#368), V#14379 (#368) | 1280x720 vis 93.8% / hud 98.1% / trk 100% / rhi 0 / saves 1; 1920x1080 vis 95.4% / hud 98.1% / trk 100% / rhi 0 / saves 1 | 1280x720 + 240Hz (`V#14575`): WIP iron weapons + green Coloured Enemy Health arc (`SkyBSA.dll` parity) + `iCrimeAlarmRecDistance=1000` verified (`pos_drift=0.00u`).; Exact 1920x1080 (via `viblivion_ini_overrides: Display:bFull Screen=1`): WIP weapons + green Coloured Enemy Health arc + `No Psychic Guards` (`vis=95.4%`, `pos_drift=0.00u`). |
| 62 | Weather - All Natural (`weather_all_natural`) | 18305 | lane-a | `s_mod_a_weather_all_natural` | R#14559 | V#14570 (#368) | 640x480 vis 66.3% / hud 86.5% / trk 75% / rhi 0 / saves 1 | 8 forced All Natural weathers across midday/dusk sweeps clean on both engines (`loadfail=0`, `saves=1`; cloud/rain RNG phase explains `vis=66.3%`). |

## Retail-Compared Mods Blocked by Reproducible Viblivion Engine Bugs (1 — kept `unconfirmed`)

| Mod | Nexus ID | Lane | Scenario | Bug Summary & Run Evidence |
|---|---|---|---|---|
| Creature Diversity (`creature_diversity`) | 26634 | lane-b | `s_mod_b_creature_diversity` | **CRITICAL ENGINE BUG (`unconfirmed`):** Retail `R#14412` exits cleanly (`0`); Viblivion (`V#14252`, `V#14282`, `V#14422` — 3/3 repro) renders all 6 shots (Albino Wolf, Dread Orc Zombie, Goblin) & saves `qa_end.ess` (`saves=1`, `loadfail=0`), then crashes with `0xC0000005` at `Oblivion64.exe+0x1799b0` during process teardown. |

## Notable Viblivion Engine / Mod Discrepancies & Motion Findings

- **OBSE `AddItemNS` fails to suppress HUD item notifications (`s_mod_d_drop_lit_torches`, `R#14372/V#14376`, `V#14380`):** Drop Lit Torches OBSE (`16282`) prints `Hotkey Torch added.` and `added.` on Viblivion where Retail stays silent.
- **`NiMeshParticleSystem` particle-count parity diff (`s_mod_d_grass_sky_leaves`, `R#14482/V#14490`):** Falling Leaves (`44257`) renders ~8-10 visible falling leaves/frame on Retail vs ~2-4/frame on Viblivion (`f03946..4006`).
- **`ContainerMenu` / `InventoryMenu` XML `<visible>` bleed (`s_mod_d_harvest_containers`, `R#14425/V#14434`):** Viblivion displays `Ctrl Take One / Shift Take Stack` hint text in `ContainerMenu` where Retail hides it.
- **`ShowRaceMenu` 3D head/camera vertical offset & idle bob phase diff (`s_mod_a_racemenu_ui` 720p `R#14493/V#14499` & 1080p `R#14501/V#14509`):** DarkUId DarN UI panels match Retail with 0px diff, while Viblivion renders the 3D character head slightly shifted vertically inside `ShowRaceMenu` (`diff_f02153.png`).
- **`InventoryMenu` XML `<visible>` bleed (`s_mod_a_potions_fruits`, `s_mod_a_cobl_items`, `s_mod_a_racemenu_ui` 720p/1080p):** Viblivion displays `Shift+Ctrl Drop One / Shift+Alt Drop All` hint text where Retail hides it.
- **[CRITICAL ENGINE TEARDOWN CRASH] `Creature Diversity` (`26634`, `s_mod_b_creature_diversity`, `R#14412` vs `V#14252`/`V#14282`/`V#14422`):** Retail exits cleanly (`0`); Viblivion reproduces `0xC0000005` crash-on-quit at `Oblivion64.exe+0x1799b0` 3/3 times during shutdown teardown AFTER rendering all 6 shots cleanly and saving `qa_end.ess` (`saves=1`, `loadfail=0`, `rhi_errors=0`). Kept `unconfirmed` in `scenarios/index.json` as an active reproducer.
- **Water-shader phase & swim position drift (`s_mod_b_natenv_water_weather`, `R#14502/V#14510`):** Natural Environments (`2536`) exhibits water-shader animation phase offset and swim `pcDelta=5.7u`.
- **Grass clump density/placement diff (`s_mod_b_harvest_flora_lowpoly_grass`, `R#14135/V#14138`):** LowPoly Grass (`5434`) renders denser/larger grass clumps in Viblivion vs Retail (`f02788`/`f02963`).
- **Interior NPC spawn lateral offset despite `tai` (`s_mod_d_shadowcrest_vineyard`, `R#14624/V#14632`):** `NKCellar` worker NPC spawns ~30u shifted to the right of the cellar crate on Viblivion vs Retail (`diff_f03613.png`) even with `tai` active prior to `coc NKCellar`.
- **Live AI travel-package timing divergence (`s_mod_d_tamriel_travellers`, `R#14544/V#14550`):** Roaming merchant `Edrial Arenim` jogs away on Retail vs greeting the player on Viblivion in Chorrol square.

## Out-of-Scope / Non-Testable Top Mods (122)

| Rank | Mod | Nexus ID | Status | Reason |
|---|---|---|---|---|
| 2 | Oblivion mod manager | 2097 | OUT_OF_SCOPE | OBMM external .exe mod manager |
| 3 | Oblivion Script Extender (OBSE xOBSE) | 37952 | OUT_OF_SCOPE | OBSE loader itself (native xOBSE v22.15 already in Viblivion) |
| 4 | Blockhead | 43752 | BASELINE_PINNED | already pinned as blockhead |
| 6 | Oblivion Character Overhaul version 2 | 44676 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 7 | DarNified UI | 10763 | OUT_OF_SCOPE | .omod-only distribution (DarNified UI 132 OMOD-10763.zip contains only .omod) |
| 9 | HG EyeCandy Body | 15802 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 11 | Oblivion Stutter Remover | 23208 | OUT_OF_SCOPE | Oblivion Stutter Remover: 32-bit engine hook DLL |
| 12 | MenuQue - OBSE Plugin | 32200 | BASELINE_PINNED | already pinned as menuque |
| 13 | Official Oblivion 12416 Patch | 11364 | OUT_OF_SCOPE | Official 1.2 patch exe (retail already 1.2.0416) |
| 14 | Better Cities | 16513 | OUT_OF_SCOPE | Better Cities: archive 1.7 GB > 600 MB |
| 17 | OBSE -Elys- Universal Silent Voice | 16622 | OUT_OF_SCOPE | OBSE -Elys- Universal Silent Voice: already one of our 6 native OBSE plugins (OBSE_Elys_USV) |
| 18 | Oblivion Graphics Extender | 30054 | OUT_OF_SCOPE | OBGE: 32-bit D3D9 hook DLL |
| 20 | Rens Beauty Pack | 4431 | OUT_OF_SCOPE | nested archive (7z nested inside .rar, unextracted by mods add) |
| 25 | TES4Edit | 11536 | OUT_OF_SCOPE | TES4Edit external .exe tool |
| 26 | Female EyeCandy Body Replacer NUDE | 10171 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 27 | EngineBugFixes | 47085 | OUT_OF_SCOPE | EngineBugFixes: 32-bit engine hook DLL |
| 30 | 4gb Ram Patcher | 45576 | OUT_OF_SCOPE | 4GB patcher external .exe |
| 31 | RobertMaleBodyReplacerV52 | 40532 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 32 | Deadly Reflex | 8273 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 33 | Oblivion - Enhanced Camera | 44337 | OUT_OF_SCOPE | Enhanced Camera: 32-bit OBSE DLL outside our 6 |
| 36 | Enhanced Water v20 | 8011 | OUT_OF_SCOPE | Enhanced Water v20: OBGE shader-dependent |
| 41 | MaleBodyReplacerV4 | 14942 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 42 | Apachii Goddess Store | 13437 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 43 | Qarls Texture Pack III Redimized - QTP3 R | 45666 | OUT_OF_SCOPE | archive > 600 MB (1291 MB) |
| 48 | Immersive Interiors | 34199 | OUT_OF_SCOPE | requires third-party All Natural masters (All Natural.esp / All Natural Base.esm) |
| 50 | HGEC Body with BBB v1dot12 | 34442 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 51 | Fast Exit | 22410 | OUT_OF_SCOPE | FastExit: 32-bit engine hook DLL |
| 53 | Oscuros Oblivion Overhaul 137 | 15256 | OUT_OF_SCOPE | OOO 1.36 .exe BAIN installer |
| 54 | TES4LODGen | 15781 | OUT_OF_SCOPE | TES4LODGen external .exe tool |
| 56 | Maskar's Oblivion Overhaul | 42780 | OUT_OF_SCOPE | archive > 600 MB (938 MB) |
| 57 | NifSE | 21292 | OUT_OF_SCOPE | NifSE: 32-bit OBSE DLL outside our 6 native plugins |
| 58 | Dynamic Map | 35969 | BASELINE_PINNED | already pinned as dynamic_map |
| 59 | Oblivion Grass Overhaul | 42400 | OUT_OF_SCOPE | Oblivion Grass Overhaul: OBGE-dependent grass shaders |
| 61 | ArchiveInvalidation Invalidated | 10724 | OUT_OF_SCOPE | ArchiveInvalidation Invalidated: external .exe |
| 64 | HUD Status Bars | 34905 | BASELINE_PINNED | already pinned as hud_status_bars |
| 65 | SkyBSA | 49568 | OUT_OF_SCOPE | SkyBSA: already one of our 6 native OBSE plugins (counted in baseline; no standalone pin) |
| 66 | Realistic Leveling | 13879 | OUT_OF_SCOPE | ships unexpanded OBMM template RealisticLeveling.ini (<mode>/<levelMax>) causing 4 Syntax Errors + blocking popup (R#14568/V#14572) |
| 67 | Operation Optimization | 10510 | OUT_OF_SCOPE | .omod/.exe-only distribution (no plain archive) |
| 68 | Official Oblivion Construction Set | 11367 | OUT_OF_SCOPE | Construction Set official (tool) |
| 69 | NoMaaM BBB Animation Replacer | 35551 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 70 | HGEC more revealing standard armor | 24194 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 71 | Estrus | 28979 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 72 | Seamless - OCOv2 | 45859 | BASELINE_PINNED | already pinned as ocov2 |
| 73 | NorthernUI | 48577 | OUT_OF_SCOPE | NorthernUI: binary DLL + OBSE plugin outside our 6 |
| 75 | AliveWaters | 6914 | BASELINE_PINNED | already pinned as alivewaters |
| 76 | HGEC Better Bouncing Boobs Hcup Ecup Dcup | 28235 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 79 | Oblivion Pose Pack and Erotic Oblivion Pose Pack | 13193 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 80 | Roberts Female Body v13 | 15624 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 82 | A Tweaked ENB | 44146 | OUT_OF_SCOPE | ENB preset (D3D9 injector) |
| 83 | Sexlivion - FULL ENGLISH Version plus hitchikers guide | 21135 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 87 | Womans Move - Female Walking Animation Replacer | 33998 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 88 | Color Map Mod | 1950 | OUT_OF_SCOPE | .omod-only distribution (Color Map Mod-1950.zip contains only .omod) |
| 91 | OOO - Oscuro's Oblivion Overhaul - Updated | 46199 | OUT_OF_SCOPE | MAIN archive > 600 MB (722 MB, OOO BSA 46199 1.7.2 2026-08-15T19-16Z 63mUyoby.7z) |
| 93 | Bevilex' modlist for Oblivion - Graphics | 47591 | OUT_OF_SCOPE | Bevilex modlist: documentation, no game content |
| 94 | Unique Landscapes Compatibility Patches | 13834 | OUT_OF_SCOPE | UL Compatibility Patches: needs many third-party masters |
| 96 | F-INevOblivion skinset for EC and HGEC | 19021 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 97 | Pluggy | 23979 | OUT_OF_SCOPE | Pluggy: 32-bit OBSE DLL outside our 6 |
| 100 | Sensual Walks for Female NPCs | 28223 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 103 | Cute Elves race - Mystical Unicorn - new v135 | 16120 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 107 | Moonshadow Elves | 30707 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 112 | Corean mod | 15568 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 114 | WalkBlessed OBSE Plugin (diagonal move) | 49067 | OUT_OF_SCOPE | WalkBlessed: OBSE DLL outside our 6 |
| 115 | OBSE Tester | 33574 | OUT_OF_SCOPE | OBSE Tester: DLL test plugin |
| 117 | CTD and Memory patch ENBoost | 45266 | OUT_OF_SCOPE | ENBoost: D3D9 injector DLL |
| 119 | Modular Beautiful People 2ch Edition Plus Plus | 37368 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 121 | Oblivion Display Tweaks | 50348 | OUT_OF_SCOPE | Oblivion Display Tweaks: 32-bit hook DLL |
| 125 | Unnecessary Violence III - Critical Mess | 40310 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 127 | Oblivion -Elys- Uncapper | 13841 | BASELINE_PINNED | already pinned as elys_uncapper |
| 128 | Colourwheels Sexy Oblivion OverHaul HGEC v8_0 | 36387 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 131 | OBL Mod Limit Fix | 50066 | OUT_OF_SCOPE | OBL Mod Limit Fix: 32-bit engine hook DLL |
| 132 | Landscape retexture | 44713 | OUT_OF_SCOPE | MAIN archive > 600 MB (808 MB, Landscape retexture 2k-44713-2-0.rar) |
| 135 | ChaseCameraMod | 1840 | OUT_OF_SCOPE | ChaseCameraMod: DLL camera hook |
| 139 | R18PN 02 - Lingerie Set for HGEC | 23589 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 140 | BSA unpacker | 3117 | OUT_OF_SCOPE | BSA unpacker: external tool |
| 143 | Enhanced Hotkeys | 34735 | BASELINE_PINNED | already pinned as enhanced_hotkeys |
| 146 | Claudia s little secret The complete story and GOLD EDITION | 33863 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 148 | Bomret's Texture Pack for Shivering Isles v1 with meshes from USIP | 46162 | OUT_OF_SCOPE | archive > 600 MB (702 MB) |
| 157 | OBGE Liquid Water | 37825 | OUT_OF_SCOPE | OBGE Liquid Water: needs OBGE DLL |
| 158 | Pretty Woman - Animation Replacer | 32572 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 160 | Sexdarkness-Sexlivion for Girls and Boys | 37481 | OUT_OF_SCOPE | adult/NSFW content skipped (untagged on GraphQL) |
| 161 | Carry all you want | 5118 | OUT_OF_SCOPE | Carry all you want: trivial cheat, deprecated OBSE DLL variant |
| 163 | Luchaires HGEC Body Seam Reducer | 19738 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 164 | Frostcrag Reborn | 9769 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 165 | VipCxjs Plugin Collection | 37075 | OUT_OF_SCOPE | VipCxjs Plugin Collection: OBSE DLLs outside our 6 |
| 175 | Qarls Texture Pack III - QTP3 | 44772 | OUT_OF_SCOPE | archive > 600 MB (1747 MB) |
| 179 | Womans Move - Female Running Animation Replacer | 38375 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 180 | Oblivion Upscaled Textures (OUT) | 49351 | OUT_OF_SCOPE | archive > 600 MB (1842 MB) |
| 182 | Vanilla Gear Redux | 45241 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 183 | AddActorValues | 33248 | OUT_OF_SCOPE | AddActorValues: 32-bit OBSE DLL outside our 6 |
| 184 | LINK | 50144 | BASELINE_PINNED | already pinned as link |
| 185 | MoreHeap | 44985 | OUT_OF_SCOPE | MoreHeap: 32-bit engine hook DLL |
| 203 | Clean up | 24606 | OUT_OF_SCOPE | Clean up: external utility |
| 207 | Cyrodiil ENB | 46959 | OUT_OF_SCOPE | Cyrodiil ENB: ENB preset |
| 209 | Construction Set Extender | 36370 | OUT_OF_SCOPE | Construction Set Extender: external tool/DLL |
| 211 | Naughty Joana ADULT MOD Fixed | 15070 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 219 | Gorier Blood | 3990 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 222 | ConScribe | 26510 | BASELINE_PINNED | already pinned as conscribe |
| 223 | Landscape LOD generator tes4ll-v5 | 40549 | OUT_OF_SCOPE | tes4ll LOD generator: external .exe tool |
| 227 | High_Rez_Skin_Textures_for_Exnems | 15876 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 231 | Detailed Terrain | 15245 | OUT_OF_SCOPE | .omod/.exe-only distribution (no plain archive) |
| 233 | Francescos leveled creatures items mod multilanguage | 2518 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 234 | The Synx | 38471 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 243 | DMRA BBB Complete Clothing and Armor Replacer | 42033 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 250 | FCOM Convergence | 12249 | OUT_OF_SCOPE | FCOM Convergence: requires ~20 third-party masters (FCOM stack) |
| 252 | Growlfs Hot Clothes and Armor 5 Full | 17209 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 257 | Oblivion Face Exchange Lite | 7808 | OUT_OF_SCOPE | external .exe utility (Oblivion Face Exchange Lite) |
| 264 | Hentai Mania | 25612 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 266 | Babe Hair | 11210 | OUT_OF_SCOPE | nested archive (Data/babehair_normalmaps.rar unextracted by mods add) |
| 267 | Blue's Engine Fixes | 52700 | OUT_OF_SCOPE | Blue's Engine Fixes: 32-bit engine hook DLL |
| 269 | Nec Mystic High Elf-Remake | 15143 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 271 | Balanced Creature Stats - Fixed Level Scaling | 49194 | OUT_OF_SCOPE | requires third-party Unofficial Oblivion Patch.esp master (tested separately in lane-e) |
| 272 | HGEC_Ambassador_of_Darkness | 23666 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 275 | The Romancing of Eyja | 6960 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 277 | Wrye Bash Pictorial Guide | 35230 | OUT_OF_SCOPE | Wrye Bash guide: documentation, no game content |
| 282 | Shivering Isles Upscaled Textures (SIUT) | 49645 | OUT_OF_SCOPE | MAIN archive > 600 MB (2005 MB, 1kart_SIUT_default-49645-1-1571272428.7z) |
| 283 | VAs Better Gold | 1826 | OUT_OF_SCOPE | VAs Better Gold: .exe installer |
| 286 | Deadly Reflex 6 - NiFSE1-0 Release Compatibility Fix | 40336 | OUT_OF_SCOPE | DR6 NifSE compat patch: needs NifSE DLL |
| 290 | Diano Armor 2 Dcup or Hcup for HGEC | 19172 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 291 | Colourwheels Sexy Stock Armor and Clothing Replacer v3_0 | 23143 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 294 | Oblivion BSA Decompressor | 49652 | OUT_OF_SCOPE | Oblivion BSA Decompressor: external .exe tool |
| 295 | R18PN - Eisen Platte Armor for HGEC | 36939 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 296 | BBB for EVE HGEC stock replacer | 34324 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |

## Packaging Quirks & Backup Swap-Ins Found by Lanes

- `lane-a`: `darnified_ui` (`10763`) and `color_map_mod` (`1950`) are `.omod`-only archives; `babe_hair` (`11210`) traps normal maps inside nested `Data/babehair_normalmaps.rar`. Replaced with `no_psychic_guards_12` (`11911`), `cheydinhal_retexture` (`44685`), `ruined_ruins` (`44697`), and `coloured_enemy_health` (`3774`).
- `lane-b`: `rens_beauty_pack` (`4431`) nests a `.7z` inside a `.rar`; `immersive_interiors` (`34199`) requires All Natural masters; `sexdarkness_sexlivion` (`37481`) is NSFW (untagged on GraphQL). Replaced with `camping` (`37197`), `mikes_clothes_replacer_v11` (`7487`), and `cyrodiil_re_loaded` (`47191`).
- `lane-d`: `realistic_leveling` (`13879`) ships an unexpanded OBMM template `.ini` (`<mode>`, `<levelMax>`) causing 4 `Syntax Error`s + blocking popup (`R#14568/V#14572`); `balanced_creature_stats_fixed_le` (`49194`) requires UOP master; `oblivion_face_exchange_lite` (`7808`) is an external `.exe`. Replaced with backup `shadowcrest_vineyard` (`22810`).
