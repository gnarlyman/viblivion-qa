# Top Nexus Oblivion mods vs Retail 1.2.0416 - Viblivion x64 Build #368 (2026-12-25)

Source: Nexus v2 GraphQL top-300 by endorsements (game `oblivion`) + v1 `files.json`. Method: `vibqa run-ab --build-id 368 --shim`, motion-bearing scenarios, one pinned Nexus mod per scenario.

## Tested mods

_(filled in as waves are verified)_

| Mod | Nexus ID | Lane | Scenario | Retail run | Viblivion run | Result | Motion / glitch notes |
|---|---|---|---|---|---|---|---|

## Out-of-scope / non-testable top mods (113)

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

## Swap-ins / packaging quirks found by lanes

_(none yet)_
