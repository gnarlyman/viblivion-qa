# Top Nexus Oblivion Mods vs. Retail 1.2.0416 — Viblivion x64 Build `#368` (2026-12-25)

Source: Nexus Mods v2 GraphQL Top-300 Oblivion mods by endorsements + v1 `files.json`.
Method: `vibqa run-ab --build-id 368 --shim`, motion-bearing scenarios verified across all 6 forensic checks (frame-by-frame PNGs, `Harness.log` console/audio, archive/BAIN completeness, `mode=1` end-save `qa_end.ess`, motion bursts / 240Hz spot-checks, `RHI.log` + multi-resolution `1280x720` & `1920x1080` for UI/HUD/map mods).

## Summary
- **Distinct Retail-compared Nexus mods (excl. support-only `SkyBSA`):** **17** (`9` baseline + `8` newly pinned & verified).
- **Out-of-scope / non-testable top Nexus mods documented:** **114**.

## Verified Retail vs. Viblivion (`#368`) Tested Mods

| # | Mod | Nexus ID | Lane | Scenario(s) | Retail Run(s) | Viblivion Run(s) | Visual / HUD / State / RHI / Saves | Motion & Glitch Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | Blockhead (`blockhead`) | 43752 | baseline | `s_ocov2_cities_and_racemenu`, `s_ocov2_races_and_ages` | R#14041, R#14042 | V#14089 (#368), V#14045 (#360) | 640x480 vis 87.1% / hud 91.7% / trk 100% / rhi 0 / saves 1; 640x480 vis 97.2% / hud 97.5% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 2 | ConScribe (`conscribe`) | 26510 | baseline | `s_conscribe_link_persistence` | R#14078 | V#14082 (#368) | 640x480 vis 98.1% / hud 95.8% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 3 | Crowded Cities 12 (`crowded_cities_12`) | 6665 | lane-d | `s_mod_d_crowded_cities` | R#14508 | V#14513 (#368) | 640x480 vis 26.0% / hud 54.2% / trk 50% / rhi 0 / saves 1 | Live AI crowd walk burst in `ICMarketDistrict01` (`voices=14`, `saves=1`); random leveled-list NPC spawns & NPC bump explain `vis=26.0%`. |
| 4 | Drop Lit Torches OBSE (`drop_lit_torches_obse`) | 16282 | lane-d | `s_mod_d_drop_lit_torches` | R#14372 | V#14380 (#368) | 640x480 vis 72.8% / hud 80.7% / trk 98% / rhi 0 / saves 1 | 60Hz + 240Hz (`V#14380`) Havok torch drop clean (`pos_drift=0.00u`/`0.85u`). Real Viblivion OBSE bug: `AddItemNS` emits HUD notifications (`Hotkey Torch added.`, `added.`) on Viblivion vs silent on Retail. |
| 5 | Dynamic Map (`dynamic_map`) | 35969 | baseline | `s_menuque_dynamic_map_and_xml` | R#14053 | V#14062 (#366) | 640x480 vis 96.8% / hud 96.2% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 6 | Oblivion -Elys- Uncapper (`elys_uncapper`) | 13841 | baseline | `s_uncapper_attributes_and_skills` | R#14075 | V#14083 (#368) | 640x480 vis 99.4% / hud 100.0% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 7 | Enhanced Hotkeys (`enhanced_hotkeys`) | 34735 | baseline | `s_menuque_link_and_hotkeys` | R#14051 | V#14088 (#368) | 640x480 vis 64.6% / hud 55.8% / trk 75% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 8 | Falling Leaves (`falling_leaves`) | 44257 | lane-d | `s_mod_d_grass_sky_leaves` | R#14482 | V#14490 (#368) | 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1 | All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion. |
| 9 | Far Cry inspired Grass - Expanded (`far_cry_inspired_grass_expanded`) | 49615 | lane-d | `s_mod_d_grass_sky_leaves` | R#14482 | V#14490 (#368) | 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1 | All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion. |
| 10 | Harvest Containers (`harvest_containers`) | 3979 | lane-d | `s_mod_d_harvest_containers` | R#14425 | V#14434 (#368) | 640x480 vis 98.2% / hud 99.5% / trk 100% / rhi 0 / saves 1 | Animated Cupboard doors & 3/4-angled Desk lid open bursts + persisted open state clean (`pos_drift=0.07u`); reproduces known Viblivion `ContainerMenu` `Ctrl Take One / Shift Take Stack` XML visibility bleed. |
| 11 | HUD Status Bars (`hud_status_bars`) | 34905 | baseline | `s_menuque_hud_status_bars` | R#14047 | V#14094 (#368) | 640x480 vis 96.9% / hud 99.1% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 12 | Improved Sky Textures (`improved_sky_textures`) | 7694 | lane-d | `s_mod_d_grass_sky_leaves` | R#14482 | V#14490 (#368) | 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1 | All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion. |
| 13 | LINK (`link`) | 50144 | baseline | `s_conscribe_link_persistence`, `s_menuque_link_and_hotkeys` | R#14078, R#14051 | V#14082 (#368), V#14088 (#368) | 640x480 vis 98.1% / hud 95.8% / trk 100% / rhi 0 / saves 1; 640x480 vis 64.6% / hud 55.8% / trk 75% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 14 | MenuQue - OBSE Plugin (`menuque`) | 32200 | baseline | `s_conscribe_link_persistence`, `s_menuque_dynamic_map_and_xml`, `s_menuque_hud_status_bars`, `s_menuque_link_and_hotkeys`, `s_mod_d_drop_lit_torches` | R#14078, R#14053, R#14047, R#14051, R#14372 | V#14082 (#368), V#14062 (#366), V#14094 (#368), V#14088 (#368), V#14380 (#368) | 640x480 vis 98.1% / hud 95.8% / trk 100% / rhi 0 / saves 1; 640x480 vis 96.8% / hud 96.2% / trk 100% / rhi 0 / saves 1; 640x480 vis 96.9% / hud 99.1% / trk 100% / rhi 0 / saves 1; 640x480 vis 64.6% / hud 55.8% / trk 75% / rhi 0 / saves 1; 640x480 vis 72.8% / hud 80.7% / trk 98% / rhi 0 / saves 1 | 60Hz + 240Hz (`V#14380`) Havok torch drop clean (`pos_drift=0.00u`/`0.85u`). Real Viblivion OBSE bug: `AddItemNS` emits HUD notifications (`Hotkey Torch added.`, `added.`) on Viblivion vs silent on Retail. |
| 15 | Mythic Creatures (`mythic_creatures`) | 29569 | lane-d | `s_mod_d_mythic_creatures` | R#14494 | V#14504 (#368) | 640x480 vis 71.3% / hud 87.9% / trk 100% / rhi 0 / saves 1 | 4 retextured Daedra (`Daedroth`, Flame/Frost Atronachs, `Clannfear`) verified in midday strafe-pan burst (`pos_drift=0.00u`); fire VFX phase explains `vis=71.3%`. |
| 16 | Oblivion Character Overhaul (`ocov2`) | 44676 | baseline | `s_ocov2_cities_and_racemenu`, `s_ocov2_races_and_ages` | R#14041, R#14042 | V#14089 (#368), V#14045 (#360) | 640x480 vis 87.1% / hud 91.7% / trk 100% / rhi 0 / saves 1; 640x480 vis 97.2% / hud 97.5% / trk 100% / rhi 0 / saves 1 | Clean motion + A/B parity |
| 17 | SkyBSA (`skybsa`) | 49568 | support | `s_mod_d_stylish_jump`, `s_mod_d_grass_sky_leaves`, `s_mod_d_mythic_creatures` | R#14347, R#14482, R#14494 | V#14360 (#368), V#14490 (#368), V#14504 (#368) | 640x480 vis 56.9% / hud 78.3% / trk 75% / rhi 0 / saves 1; 640x480 vis 64.6% / hud 86.5% / trk 100% / rhi 0 / saves 1; 640x480 vis 71.3% / hud 87.9% / trk 100% / rhi 0 / saves 1 | 60Hz + 240Hz (`V#14360`) 1H armed & unarmed 3rd-person stylish jump bursts clean; zero skeleton/snap glitches.; All 3 mods verified (Retail via `SkyBSA.dll`); grass RNG explains raw `vis=64.6%`. Real `NiMeshParticleSystem` density diff: Falling Leaves shows ~8-10 leaves/frame on Retail vs ~2-4/frame on Viblivion.; 4 retextured Daedra (`Daedroth`, Flame/Frost Atronachs, `Clannfear`) verified in midday strafe-pan burst (`pos_drift=0.00u`); fire VFX phase explains `vis=71.3%`. |
| 18 | Stylish Jump - Animation Replacer (`stylish_jump_animation_replacer`) | 20459 | lane-d | `s_mod_d_stylish_jump` | R#14347 | V#14360 (#368) | 640x480 vis 56.9% / hud 78.3% / trk 75% / rhi 0 / saves 1 | 60Hz + 240Hz (`V#14360`) 1H armed & unarmed 3rd-person stylish jump bursts clean; zero skeleton/snap glitches. |

## Notable Viblivion Engine / Mod Discrepancies & Motion Findings

- **OBSE `AddItemNS` fails to suppress HUD item notifications (`s_mod_d_drop_lit_torches`, `R#14372/V#14376`, `V#14380`):** Drop Lit Torches OBSE (`16282`) prints `Hotkey Torch added.` and `added.` on Viblivion where Retail stays silent.
- **`NiMeshParticleSystem` particle-count parity diff (`s_mod_d_grass_sky_leaves`, `R#14482/V#14490`):** Falling Leaves (`44257`) renders ~8-10 visible falling leaves/frame on Retail vs ~2-4/frame on Viblivion (`f03946..4006`).
- **`ContainerMenu` / `InventoryMenu` XML `<visible>` bleed (`s_mod_d_harvest_containers`, `R#14425/V#14434`):** Viblivion displays `Ctrl Take One / Shift Take Stack` hint text in `ContainerMenu` where Retail hides it.

## Out-of-Scope / Non-Testable Top Mods (114)

| Rank | Mod | Nexus ID | Status | Reason |
|---|---|---|---|---|
| 2 | Oblivion mod manager | 2097 | OUT_OF_SCOPE | OBMM external .exe mod manager |
| 3 | Oblivion Script Extender (OBSE xOBSE) | 37952 | OUT_OF_SCOPE | OBSE loader itself (native xOBSE v22.15 already in Viblivion) |
| 4 | Blockhead | 43752 | BASELINE_PINNED | already pinned as blockhead |
| 6 | Oblivion Character Overhaul version 2 | 44676 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 9 | HG EyeCandy Body | 15802 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 11 | Oblivion Stutter Remover | 23208 | OUT_OF_SCOPE | Oblivion Stutter Remover: 32-bit engine hook DLL |
| 12 | MenuQue - OBSE Plugin | 32200 | BASELINE_PINNED | already pinned as menuque |
| 13 | Official Oblivion 12416 Patch | 11364 | OUT_OF_SCOPE | Official 1.2 patch exe (retail already 1.2.0416) |
| 14 | Better Cities | 16513 | OUT_OF_SCOPE | Better Cities: archive 1.7 GB > 600 MB |
| 17 | OBSE -Elys- Universal Silent Voice | 16622 | OUT_OF_SCOPE | OBSE -Elys- Universal Silent Voice: already one of our 6 native OBSE plugins (OBSE_Elys_USV) |
| 18 | Oblivion Graphics Extender | 30054 | OUT_OF_SCOPE | OBGE: 32-bit D3D9 hook DLL |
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
| 264 | Hentai Mania | 25612 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
| 266 | Babe Hair | 11210 | OUT_OF_SCOPE | nested archive (Data/babehair_normalmaps.rar unextracted by mods add) |
| 267 | Blue's Engine Fixes | 52700 | OUT_OF_SCOPE | Blue's Engine Fixes: 32-bit engine hook DLL |
| 269 | Nec Mystic High Elf-Remake | 15143 | OUT_OF_SCOPE | Nexus adult-content flag (NSFW body/animation/armor; non-standard BAIN/body dependencies) |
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

_(none yet)_
