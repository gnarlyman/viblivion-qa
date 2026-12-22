# Static Audit Coverage Map

> Pinned `origin/main`: `81c0ecdd926c42eb374478df328f85eb41ce26f0` · Total source files accounted for: **3,578** (45.96 MB) across **108** active Audit Units + **3** `SKIP` buckets.

## Totals by Tier

| Tier | Units | Files | Size (MB) | `S-n` Minted | `G-n` Promoted |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Tier 0** | 7 | 31 | 1.33 | 31 | 3 |
| **Tier 1** | 27 | 186 | 7.33 | 182 | 26 |
| **Tier 2** | 46 | 812 | 14.32 | 0 | 0 |
| **Tier 3** | 28 | 609 | 8.06 | 0 | 0 |
| **SKIP** | 3 | 1,940 | 14.92 | 0 | 0 |

## Stage Breakdown

| Stage | Units |
| --- | ---: |
| `SKIPPED` | 3 |
| `STAGE4_PENDING` | 34 |
| `UNSCANNED` | 74 |

## Open-PR Overlap Breakdown

| Overlap | Units |
| --- | ---: |
| `HEAVY_IN_FLIGHT` | 35 |
| `NONE` | 37 |
| `PARTIAL` | 39 |

## Audit Units

| Unit | Tier | Stage | Files | KB | PR Overlap | Leads (K2/R3) | `S-n` / `G-n` | Title |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- | :--- | :--- |
| `SKIP-THIRD-PARTY` | SKIP | `SKIPPED` | 37 | 3100.1 | NONE | 0 (0/0) | - / - | ThirdParty vendor headers & libraries |
| `SKIP-HAVOK-SDK` | SKIP | `SKIPPED` | 1020 | 4394.5 | NONE | 0 (0/0) | - / - | Havok SDK (Stage-0 64-bit cast scan only) |
| `SKIP-GAMEBRYO-OTHER` | SKIP | `SKIPPED` | 883 | 7780.2 | `HEAVY_IN_FLIGHT` (fork#16, #115, #144) | 0 (0/0) | - / - | Gamebryo non-container/non-pool corelibs |
| `AU-0-1-1` | Tier 0 | `STAGE4_PENDING` | 3 | 329.4 | `PARTIAL` (fork#42, #105) | 12 (0/1) | S-37, S-38, S-39, S-40, S-41, S-42, S-43, S-44, S-45 / - | Lock-free containers & model/tree/lip maps (part 1/2) |
| `AU-0-1-2` | Tier 0 | `STAGE4_PENDING` | 5 | 246.4 | `PARTIAL` (fork#42) | 8 (0/0) | S-28, S-29, S-30, S-31, S-32, S-33 / - | Lock-free containers & model/tree/lip maps (part 2/2) |
| `AU-0-2` | Tier 0 | `STAGE4_PENDING` | 2 | 62.5 | NONE | 7 (0/1) | S-33, S-34, S-35, S-36 / - | Async IO & background task manager |
| `AU-0-3-1` | Tier 0 | `STAGE4_PENDING` | 5 | 147.0 | `PARTIAL` (fork#16) | 5 (0/1) | S-46 / - | Memory heap/pool allocators & Main/static teardown order (part 1/3) |
| `AU-0-3-2` | Tier 0 | `STAGE4_PENDING` | 5 | 345.2 | `PARTIAL` (fork#9, fork#10, fork#16, fork#39 +6) | 10 (0/2) | S-47, S-48, S-49, S-50, S-51, S-52 / G-174, G-175 | Memory heap/pool allocators & Main/static teardown order (part 2/3) |
| `AU-0-3-3` | Tier 0 | `STAGE4_PENDING` | 4 | 84.4 | NONE | 5 (0/1) | S-27 / G-173 | Memory heap/pool allocators & Main/static teardown order (part 3/3) |
| `AU-0-4` | Tier 0 | `STAGE4_PENDING` | 7 | 148.9 | `HEAVY_IN_FLIGHT` (fork#10, fork#16, #115) | 9 (0/2) | S-53, S-54, S-55, S-56 / - | FpsUnlock, frame pacing & render-thread scene/light locks |
| `AU-1C-1a` | Tier 1 | `STAGE4_PENDING` | 13 | 262.0 | `PARTIAL` (fork#16, fork#43, #115) | 15 (2/0) | S-6, S-7, S-8, S-9, S-10 / - | Pilot A1: Arrow & Magic projectiles + teardown pack |
| `AU-1C-1b` | Tier 1 | `STAGE4_PENDING` | 4 | 300.0 | `PARTIAL` (#144) | 15 (3/0) | S-1, S-2, S-3, S-4, S-5, S-15 / G-167, G-168 | Pilot A2: ExtraDataList & ExtraDataCell + teardown pack |
| `AU-1C-1c` | Tier 1 | `STAGE4_PENDING` | 22 | 271.4 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 15 (2/1) | S-11, S-12, S-13, S-14 / G-166 | Pilot A3: ActiveEffect & stateful magic effects + teardown pack |
| `AU-1C-1d` | Tier 1 | `STAGE4_PENDING` | 2 | 102.9 | NONE | 15 (10/0) | S-105, S-106, S-107, S-108 / G-182, G-183 | ExtraDataObjects raw pointers & save serialization |
| `AU-1D-1` | Tier 1 | `STAGE4_PENDING` | 18 | 214.8 | `HEAVY_IN_FLIGHT` (#71, #144) | 15 (2/1) | S-16, S-17, S-18, S-19, S-20, S-21, S-22, S-23, S-24, S-25, S-26 / G-169, G-170, G-171, G-172 | Pilot B: OBSE co-save, mod table, arrays/strings & ephemeral refs |
| `AU-1A-1` | Tier 1 | `STAGE4_PENDING` | 2 | 435.3 | `HEAVY_IN_FLIGHT` (#71, #115, #144) | 24 (5/0) | S-57, S-58, S-59, S-60, S-61, S-62, S-63, S-64, S-65, S-66, S-67, S-68, S-69, S-70, S-71, S-72, S-73 / G-181 | TESSaveLoadGame core serializer/loader |
| `AU-1A-2` | Tier 1 | `STAGE4_PENDING` | 4 | 266.6 | `HEAVY_IN_FLIGHT` (#71, #147, #148) | 15 (4/0) | S-74, S-75, S-76, S-77, S-78, S-79, S-80, S-81, S-82, S-83 / G-176, G-177, G-178, G-179 | TESDataHandler & TESFile plugin loading / mod limits |
| `AU-1B-1` | Tier 1 | `STAGE4_PENDING` | 2 | 338.4 | `HEAVY_IN_FLIGHT` (#144) | 15 (4/0) | S-84, S-85, S-86, S-87, S-88, S-89, S-90, S-91, S-92, S-93 / - | InventoryChanges serialization & item ownership |
| `AU-1B-2` | Tier 1 | `STAGE4_PENDING` | 2 | 363.2 | `HEAVY_IN_FLIGHT` (fork#15, #71) | 15 (8/0) | S-94, S-95, S-96, S-97, S-98, S-99 / - | TESObjectREFR lifecycle & teardown |
| `AU-1B-3` | Tier 1 | `STAGE4_PENDING` | 2 | 318.8 | `HEAVY_IN_FLIGHT` (fork#15, #71, #105) | 15 (9/0) | S-100, S-101, S-102, S-103, S-104 / G-180 | TESObjectCELL unload/respawn & refs |
| `AU-1B-4-1` | Tier 1 | `STAGE4_PENDING` | 4 | 343.5 | `HEAVY_IN_FLIGHT` (#105) | 15 (7/0) | S-109, S-110, S-111, S-112, S-113, S-114, S-115, S-116 / G-186, G-187 | TES world state, TESForm & Package (part 1/2) |
| `AU-1B-4-2` | Tier 1 | `STAGE4_PENDING` | 2 | 91.3 | `HEAVY_IN_FLIGHT` (#71) | 15 (10/0) | S-117, S-118, S-119, S-120 / G-184 | TES world state, TESForm & Package (part 2/2) |
| `AU-1C-2-1` | Tier 1 | `STAGE4_PENDING` | 1 | 671.5 | `HEAVY_IN_FLIGHT` (fork#16, fork#41, fork#43, #115) | 29 (14/0) | S-121, S-122, S-123, S-124, S-125, S-126, S-127, S-128, S-129, S-130, S-131, S-132, S-134 / G-188, G-189 | Actor core lifecycle & AI hooks (part 1/2) |
| `AU-1C-2-2` | Tier 1 | `STAGE4_PENDING` | 1 | 109.6 | NONE | 1 (0/0) | S-133 / - | Actor core lifecycle & AI hooks (part 2/2) |
| `AU-1C-3-1` | Tier 1 | `STAGE4_PENDING` | 1 | 480.3 | `HEAVY_IN_FLIGHT` (fork#16, #105, #115) | 27 (8/0) | S-137, S-138, S-139, S-140, S-141, S-142, S-143, S-144, S-145, S-146, S-147, S-148, S-149, S-150, S-151 / G-185 | PlayerCharacter state & save/load (part 1/2) |
| `AU-1C-3-2` | Tier 1 | `STAGE4_PENDING` | 1 | 105.1 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 3 (1/0) | S-135, S-136 / - | PlayerCharacter state & save/load (part 2/2) |
| `AU-1C-4-1` | Tier 1 | `STAGE4_PENDING` | 1 | 347.5 | NONE | 12 (5/0) | S-152, S-153, S-154, S-156, S-157 / - | HighProcess & CombatController (part 1/4) |
| `AU-1C-4-2` | Tier 1 | `STAGE4_PENDING` | 1 | 58.0 | NONE | 0 (0/0) | S-155 / - | HighProcess & CombatController (part 2/4) |
| `AU-1C-4-3` | Tier 1 | `STAGE4_PENDING` | 1 | 487.0 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 30 (12/2) | S-158, S-160, S-161, S-162, S-163, S-164, S-165, S-166, S-167, S-168 / - | HighProcess & CombatController (part 3/4) |
| `AU-1C-4-4` | Tier 1 | `STAGE4_PENDING` | 1 | 66.0 | NONE | 0 (0/0) | S-159 / - | HighProcess & CombatController (part 4/4) |
| `AU-1C-5-1` | Tier 1 | `STAGE4_PENDING` | 4 | 292.3 | NONE | 15 (8/1) | S-169, S-170, S-171 / - | MiddleHigh/Low/BaseProcess & ProcessLists (part 1/3) |
| `AU-1C-5-2` | Tier 1 | `STAGE4_PENDING` | 4 | 337.2 | `PARTIAL` (fork#16) | 15 (6/0) | S-172, S-173, S-174, S-175, S-176, S-177, S-178, S-179, S-180, S-181 / - | MiddleHigh/Low/BaseProcess & ProcessLists (part 2/3) |
| `AU-1C-5-3` | Tier 1 | `STAGE4_PENDING` | 2 | 202.5 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 15 (4/0) | S-182, S-183, S-184, S-185, S-186, S-187, S-188, S-189, S-195 / - | MiddleHigh/Low/BaseProcess & ProcessLists (part 3/3) |
| `AU-1C-6-1` | Tier 1 | `STAGE4_PENDING` | 25 | 378.7 | `PARTIAL` (fork#16, #115) | 29 (16/0) | S-190, S-191, S-192, S-193, S-194, S-196, S-197, S-198 / - | Remaining Oblivion/AI units (part 1/2) |
| `AU-1C-6-2` | Tier 1 | `STAGE4_PENDING` | 6 | 63.3 | NONE | 0 (0/0) | S-199 / - | Remaining Oblivion/AI units (part 2/2) |
| `AU-1D-2-1` | Tier 1 | `STAGE4_PENDING` | 31 | 372.6 | `HEAVY_IN_FLIGHT` (#71, #144) | 15 (7/0) | S-200, S-201, S-202, S-203, S-204, S-205 / G-191 | Remaining OBSE core (non-Commands) (part 1/2) |
| `AU-1D-2-2` | Tier 1 | `STAGE4_PENDING` | 29 | 230.4 | `HEAVY_IN_FLIGHT` (#71, #144) | 15 (8/0) | S-206, S-207, S-208, S-209, S-210, S-211, S-212 / G-192, G-193, G-194, G-195 | Remaining OBSE core (non-Commands) (part 2/2) |
| `AU-2A-1-1` | Tier 2 | `UNSCANNED` | 4 | 368.6 | NONE | 0 (0/0) | - / - | TESScriptFunctions & script compiler/runtime (part 1/3) |
| `AU-2A-1-2` | Tier 2 | `UNSCANNED` | 1 | 582.6 | `HEAVY_IN_FLIGHT` (fork#9) | 0 (0/0) | - / - | TESScriptFunctions & script compiler/runtime (part 2/3) |
| `AU-2A-1-3` | Tier 2 | `UNSCANNED` | 7 | 44.8 | NONE | 0 (0/0) | - / - | TESScriptFunctions & script compiler/runtime (part 3/3) |
| `AU-2A-2-1` | Tier 2 | `UNSCANNED` | 20 | 373.2 | `PARTIAL` (#71) | 0 (0/0) | - / - | OBSE script command handlers (part 1/4) |
| `AU-2A-2-2` | Tier 2 | `UNSCANNED` | 16 | 378.1 | `PARTIAL` (fork#16, #71, #115) | 0 (0/0) | - / - | OBSE script command handlers (part 2/4) |
| `AU-2A-2-3` | Tier 2 | `UNSCANNED` | 14 | 360.0 | `PARTIAL` (#71) | 0 (0/0) | - / - | OBSE script command handlers (part 3/4) |
| `AU-2A-2-4` | Tier 2 | `UNSCANNED` | 16 | 204.6 | `PARTIAL` (#71) | 0 (0/0) | - / - | OBSE script command handlers (part 4/4) |
| `AU-2B-1-1` | Tier 2 | `UNSCANNED` | 10 | 312.0 | `PARTIAL` (fork#16) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 1/8) |
| `AU-2B-1-2` | Tier 2 | `UNSCANNED` | 11 | 378.4 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 2/8) |
| `AU-2B-1-3` | Tier 2 | `UNSCANNED` | 17 | 373.3 | `PARTIAL` (fork#16, #115, #152) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 3/8) |
| `AU-2B-1-4` | Tier 2 | `UNSCANNED` | 24 | 379.2 | `HEAVY_IN_FLIGHT` (fork#16, #144) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 4/8) |
| `AU-2B-1-5` | Tier 2 | `UNSCANNED` | 19 | 365.0 | `PARTIAL` (fork#16) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 5/8) |
| `AU-2B-1-6` | Tier 2 | `UNSCANNED` | 8 | 337.3 | NONE | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 6/8) |
| `AU-2B-1-7` | Tier 2 | `UNSCANNED` | 19 | 370.2 | `PARTIAL` (fork#10, fork#16, #105, #144) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 7/8) |
| `AU-2B-1-8` | Tier 2 | `UNSCANNED` | 23 | 313.3 | `HEAVY_IN_FLIGHT` (fork#16, #105) | 0 (0/0) | - / - | Oblivion/Interface menus & UI tiles (part 8/8) |
| `AU-2B-2-1` | Tier 2 | `UNSCANNED` | 28 | 375.7 | NONE | 0 (0/0) | - / - | FaceGen & TESShared/FaceGen (part 1/2) |
| `AU-2B-2-2` | Tier 2 | `UNSCANNED` | 9 | 180.5 | `PARTIAL` (#115) | 0 (0/0) | - / - | FaceGen & TESShared/FaceGen (part 2/2) |
| `AU-2C-1-1` | Tier 2 | `UNSCANNED` | 33 | 378.4 | `PARTIAL` (fork#16, #115) | 0 (0/0) | - / - | BSHavok & TESShared/Havok integration (part 1/5) |
| `AU-2C-1-2` | Tier 2 | `UNSCANNED` | 59 | 376.4 | `PARTIAL` (fork#16, #115) | 0 (0/0) | - / - | BSHavok & TESShared/Havok integration (part 2/5) |
| `AU-2C-1-3` | Tier 2 | `UNSCANNED` | 44 | 379.4 | NONE | 0 (0/0) | - / - | BSHavok & TESShared/Havok integration (part 3/5) |
| `AU-2C-1-4` | Tier 2 | `UNSCANNED` | 46 | 376.7 | `PARTIAL` (fork#16, #115) | 0 (0/0) | - / - | BSHavok & TESShared/Havok integration (part 4/5) |
| `AU-2C-1-5` | Tier 2 | `UNSCANNED` | 37 | 374.5 | NONE | 0 (0/0) | - / - | BSHavok & TESShared/Havok integration (part 5/5) |
| `AU-2D-1-1` | Tier 2 | `UNSCANNED` | 17 | 374.3 | `HEAVY_IN_FLIGHT` (fork#9, fork#10, fork#39) | 0 (0/0) | - / - | RHI/Vulkan renderer & backend (part 1/3) |
| `AU-2D-1-2` | Tier 2 | `UNSCANNED` | 15 | 281.6 | `PARTIAL` (fork#9, fork#10, fork#39) | 0 (0/0) | - / - | RHI/Vulkan renderer & backend (part 2/3) |
| `AU-2D-1-3` | Tier 2 | `UNSCANNED` | 3 | 136.4 | `PARTIAL` (fork#9, fork#10) | 0 (0/0) | - / - | RHI/Vulkan renderer & backend (part 3/3) |
| `AU-2D-2-1` | Tier 2 | `UNSCANNED` | 9 | 378.7 | `HEAVY_IN_FLIGHT` (fork#10, fork#16, fork#40, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 1/11) |
| `AU-2D-2-2` | Tier 2 | `UNSCANNED` | 5 | 348.0 | `PARTIAL` (fork#10, fork#16, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 2/11) |
| `AU-2D-2-3` | Tier 2 | `UNSCANNED` | 20 | 366.9 | `HEAVY_IN_FLIGHT` (fork#9, fork#10, fork#16, #105 +1) | 0 (0/0) | - / - | BSShader shaders & pools (part 3/11) |
| `AU-2D-2-4` | Tier 2 | `UNSCANNED` | 19 | 366.9 | `HEAVY_IN_FLIGHT` (fork#9, fork#10, fork#16, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 4/11) |
| `AU-2D-2-5` | Tier 2 | `UNSCANNED` | 8 | 279.4 | `PARTIAL` (fork#16) | 0 (0/0) | - / - | BSShader shaders & pools (part 5/11) |
| `AU-2D-2-6` | Tier 2 | `UNSCANNED` | 13 | 259.1 | `PARTIAL` (fork#16, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 6/11) |
| `AU-2D-2-7` | Tier 2 | `UNSCANNED` | 2 | 334.0 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 7/11) |
| `AU-2D-2-8` | Tier 2 | `UNSCANNED` | 2 | 283.4 | NONE | 0 (0/0) | - / - | BSShader shaders & pools (part 8/11) |
| `AU-2D-2-9` | Tier 2 | `UNSCANNED` | 6 | 376.4 | `PARTIAL` (fork#10, fork#16, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 9/11) |
| `AU-2D-2-10` | Tier 2 | `UNSCANNED` | 24 | 334.7 | `HEAVY_IN_FLIGHT` (fork#16, #105, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 10/11) |
| `AU-2D-2-11` | Tier 2 | `UNSCANNED` | 16 | 269.9 | `HEAVY_IN_FLIGHT` (fork#16, #105, #115) | 0 (0/0) | - / - | BSShader shaders & pools (part 11/11) |
| `AU-2D-3-1` | Tier 2 | `UNSCANNED` | 20 | 374.4 | NONE | 0 (0/0) | - / - | SpeedTree & TESShared/SpeedTree (part 1/5) |
| `AU-2D-3-2` | Tier 2 | `UNSCANNED` | 13 | 106.9 | NONE | 0 (0/0) | - / - | SpeedTree & TESShared/SpeedTree (part 2/5) |
| `AU-2D-3-3` | Tier 2 | `UNSCANNED` | 1 | 354.0 | NONE | 0 (0/0) | - / - | SpeedTree & TESShared/SpeedTree (part 3/5) |
| `AU-2D-3-4` | Tier 2 | `UNSCANNED` | 15 | 362.5 | NONE | 0 (0/0) | - / - | SpeedTree & TESShared/SpeedTree (part 4/5) |
| `AU-2D-3-5` | Tier 2 | `UNSCANNED` | 11 | 194.8 | NONE | 0 (0/0) | - / - | SpeedTree & TESShared/SpeedTree (part 5/5) |
| `AU-2E-1-1` | Tier 2 | `UNSCANNED` | 66 | 359.5 | NONE | 0 (0/0) | - / - | Remaining Oblivion/Magic & TESShared/Magic (part 1/3) |
| `AU-2E-1-2` | Tier 2 | `UNSCANNED` | 19 | 342.9 | NONE | 0 (0/0) | - / - | Remaining Oblivion/Magic & TESShared/Magic (part 2/3) |
| `AU-2E-1-3` | Tier 2 | `UNSCANNED` | 4 | 83.8 | NONE | 0 (0/0) | - / - | Remaining Oblivion/Magic & TESShared/Magic (part 3/3) |
| `AU-2F-1-1` | Tier 2 | `UNSCANNED` | 24 | 363.9 | NONE | 0 (0/0) | - / - | Promoted Gamebryo containers, streams & shader pools (part 1/2) |
| `AU-2F-1-2` | Tier 2 | `UNSCANNED` | 15 | 148.7 | `PARTIAL` (#153) | 0 (0/0) | - / - | Promoted Gamebryo containers, streams & shader pools (part 2/2) |
| `AU-3A-1` | Tier 3 | `UNSCANNED` | 16 | 376.3 | NONE | 0 (0/0) | - / - | Oblivion/Pathfinding (part 1/2) |
| `AU-3A-2` | Tier 3 | `UNSCANNED` | 8 | 63.8 | NONE | 0 (0/0) | - / - | Oblivion/Pathfinding (part 2/2) |
| `AU-3B-1` | Tier 3 | `UNSCANNED` | 4 | 293.4 | `PARTIAL` (fork#16, #147, #148, #152) | 0 (0/0) | - / - | Oblivion/Audio (part 1/2) |
| `AU-3B-2` | Tier 3 | `UNSCANNED` | 12 | 349.0 | NONE | 0 (0/0) | - / - | Oblivion/Audio (part 2/2) |
| `AU-3C-1` | Tier 3 | `UNSCANNED` | 28 | 308.3 | `HEAVY_IN_FLIGHT` (fork#16, #115, #147, #148) | 0 (0/0) | - / - | Oblivion/Dialogue, Misc, Profile & root (part 1/2) |
| `AU-3C-2` | Tier 3 | `UNSCANNED` | 4 | 106.6 | `HEAVY_IN_FLIGHT` (fork#16, #115) | 0 (0/0) | - / - | Oblivion/Dialogue, Misc, Profile & root (part 2/2) |
| `AU-3D-1` | Tier 3 | `UNSCANNED` | 42 | 291.5 | `PARTIAL` (#71) | 0 (0/0) | - / - | TESShared/Sky & RegionSystem (part 1/2) |
| `AU-3D-2` | Tier 3 | `UNSCANNED` | 10 | 171.9 | `PARTIAL` (#115) | 0 (0/0) | - / - | TESShared/Sky & RegionSystem (part 2/2) |
| `AU-3E-1` | Tier 3 | `UNSCANNED` | 28 | 370.0 | `HEAVY_IN_FLIGHT` (#71, #144, #146, #147 +1) | 0 (0/0) | - / - | TESShared/FileIO, Settings & TempEffects (part 1/2) |
| `AU-3E-2` | Tier 3 | `UNSCANNED` | 2 | 18.2 | NONE | 0 (0/0) | - / - | TESShared/FileIO, Settings & TempEffects (part 2/2) |
| `AU-3F-1` | Tier 3 | `UNSCANNED` | 6 | 360.1 | NONE | 0 (0/0) | - / - | Remaining TESShared (part 1/14) |
| `AU-3F-2` | Tier 3 | `UNSCANNED` | 38 | 311.6 | `PARTIAL` (#115) | 0 (0/0) | - / - | Remaining TESShared (part 2/14) |
| `AU-3F-3` | Tier 3 | `UNSCANNED` | 17 | 318.4 | `PARTIAL` (fork#42, #71) | 0 (0/0) | - / - | Remaining TESShared (part 3/14) |
| `AU-3F-4` | Tier 3 | `UNSCANNED` | 13 | 371.8 | `HEAVY_IN_FLIGHT` (#105, #115) | 0 (0/0) | - / - | Remaining TESShared (part 4/14) |
| `AU-3F-5` | Tier 3 | `UNSCANNED` | 11 | 373.5 | NONE | 0 (0/0) | - / - | Remaining TESShared (part 5/14) |
| `AU-3F-6` | Tier 3 | `UNSCANNED` | 30 | 373.8 | `PARTIAL` (fork#9, fork#10) | 0 (0/0) | - / - | Remaining TESShared (part 6/14) |
| `AU-3F-7` | Tier 3 | `UNSCANNED` | 28 | 337.5 | NONE | 0 (0/0) | - / - | Remaining TESShared (part 7/14) |
| `AU-3F-8` | Tier 3 | `UNSCANNED` | 25 | 358.5 | `PARTIAL` (#115) | 0 (0/0) | - / - | Remaining TESShared (part 8/14) |
| `AU-3F-9` | Tier 3 | `UNSCANNED` | 29 | 379.3 | `PARTIAL` (#115) | 0 (0/0) | - / - | Remaining TESShared (part 9/14) |
| `AU-3F-10` | Tier 3 | `UNSCANNED` | 30 | 371.1 | `PARTIAL` (#71, #115) | 0 (0/0) | - / - | Remaining TESShared (part 10/14) |
| `AU-3F-11` | Tier 3 | `UNSCANNED` | 35 | 355.6 | NONE | 0 (0/0) | - / - | Remaining TESShared (part 11/14) |
| `AU-3F-12` | Tier 3 | `UNSCANNED` | 29 | 377.1 | `HEAVY_IN_FLIGHT` (#71, #105) | 0 (0/0) | - / - | Remaining TESShared (part 12/14) |
| `AU-3F-13` | Tier 3 | `UNSCANNED` | 22 | 356.5 | `PARTIAL` (#71, #115) | 0 (0/0) | - / - | Remaining TESShared (part 13/14) |
| `AU-3F-14` | Tier 3 | `UNSCANNED` | 8 | 145.6 | `PARTIAL` (#71) | 0 (0/0) | - / - | Remaining TESShared (part 14/14) |
| `AU-3G` | Tier 3 | `UNSCANNED` | 39 | 222.8 | NONE | 0 (0/0) | - / - | BSShared |
| `AU-3H` | Tier 3 | `UNSCANNED` | 63 | 361.2 | `HEAVY_IN_FLIGHT` (fork#9, fork#16, #71, #146 +2) | 0 (0/0) | - / - | Port platform layers |
| `AU-3I-1` | Tier 3 | `UNSCANNED` | 24 | 379.5 | `PARTIAL` (fork#16, #115) | 0 (0/0) | - / - | Remaining SDK & src root (part 1/2) |
| `AU-3I-2` | Tier 3 | `UNSCANNED` | 8 | 151.1 | NONE | 0 (0/0) | - / - | Remaining SDK & src root (part 2/2) |
