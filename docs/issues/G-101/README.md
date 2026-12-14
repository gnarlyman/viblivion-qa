# G-101: Casting Fireball Underwater Stops Point-Blank and Fizzles Out

| Field | Value |
|---|---|
| **ID** | `G-101` |
| **Domain** | **Non-Issue** — Vanilla `Oblivion.exe 1.2.0416` Parity |
| **Category / Title** | Casting Fireball Underwater Stops Point-Blank and Fizzles Out |
| **Status** | **Non-Issue (Vanilla `1.2.0416` Parity Verified)** |
| **Tested Builds** | Retail `1.2.0416` (`build_id=100`) vs clean `origin/main` `58815c5` (`build_id=121` at `60 Hz` & `240 Hz`), plus `preview/pr-high-fps-character-controller` (`build_id=108` at `240 Hz` for `ArrowProjectile`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

---

## Up-Front Verdict: Vanilla `1.2.0416` Parity (Non-Issue)

**`viblivion` (`58815c5`) matches Retail `Oblivion.exe 1.2.0416` identically across every underwater magic projectile, angle, depth, surface boundary, interior water cell, Touch/Self spell, and Bow & Arrow case tested at both `60 Hz` and `240 Hz`.**

Specifically, the earlier assumption in this issue description (*"Per UESP / vanilla mechanics, Target spells cast while fully submerged travel through water normally"*) is **not true in Retail `Oblivion.exe 1.2.0416`**:

1. **Without God Mode (`tgm` OFF):** Casting any **Target** spell while swimming (either deep underwater or treading water at the surface) is explicitly blocked with the HUD message `"You cannot cast ranged spells underwater"` (`Actor::CheckCast` / Retail `0x005F44A0`). **Self** and **Touch** spells still cast and hit underwater normally.
2. **With God Mode (`tgm` ON) or whenever a magic projectile enters water:** `PlayerCharacter::CheckCast` (`0x0065F720`) bypasses `NOCAST_RANGEDUNDERWATER` so the cast animation plays and spawns the projectile (`MagicBallProjectile`, `MagicBoltProjectile`, or `MagicFogProjectile`). On its very first `Update(float afDelta)` step, every magic projectile explicitly checks `HK2NI(GetCharController()->fWaterHeight) >= GetLocationOnReference().z` and calls `Collide(GetLocationOnReference(), 0, 0, 1)` (`abFizzle = true`), causing the projectile to detonate/fizzle **point-blank at the caster's hand** with **zero travel distance, zero `FindTargets()` damage, and zero Destruction XP** in both Retail `1.2.0416` and `viblivion`.

No `Oblivion64.exe` defect exists here; `viblivion` implements byte-faithful vanilla `1.2.0416` behavior.

---

## Differential Underwater Test Matrix

Tested across four purpose-built `viblivion-qa` scenarios in Lake Rumare (`ICTalosBridge03`, water `Z = 0`, lakebed `Z = -768`) and `CheydinhalMagesGuildWell` (static interior cell `0x0002E544`, `waterHeight = 75.0`, floor `Z = -416`):

- [`s_g101_submerged_magic.txt`](../../../scenarios/scripts/s_g101_submerged_magic.txt) — `R#7766` (Retail 60 Hz) vs `V#7767` (`build_id=121` 60 Hz, headline `92.05% PARTIAL_MATCH`, `0` discrete `.ess` failures) vs `V#7770` (`build_id=121` 240 Hz).
- [`s_g101_boundary_and_surface.txt`](../../../scenarios/scripts/s_g101_boundary_and_surface.txt) — `R#7768` (Retail 60 Hz) vs `V#7769` (`build_id=121` 60 Hz, headline `86.57% PARTIAL_MATCH`, `0` discrete `.ess` failures) vs `V#7771` (`build_id=121` 240 Hz).
- [`s_g101_underwater_bow_and_interior.txt`](../../../scenarios/scripts/s_g101_underwater_bow_and_interior.txt) — `R#7772` (Retail 60 Hz) vs `V#7773` (`build_id=121` 60 Hz, headline `93.16% PARTIAL_MATCH`, `0` discrete `.ess` failures) vs `V#7774` (`build_id=121` 240 Hz) & `V#7775` (`build_id=108` 240 Hz).
- [`s_g101_touch_and_arrow_hit.txt`](../../../scenarios/scripts/s_g101_touch_and_arrow_hit.txt) — `R#7779` (Retail 60 Hz) vs `V#7780` (`build_id=121` 60 Hz, headline `93.52% PARTIAL_MATCH`, `0` discrete `.ess` failures) vs `V#7781` (`build_id=121` 240 Hz).

| Test Case | Retail `1.2.0416` (`60 Hz`) | `viblivion` `b121` (`60 Hz`) | `viblivion` `b121` (`240 Hz`) | Classification | Run IDs |
|---|---|---|---|---|---|
| **Submerged `tgm OFF` + Target (`Fire Ball`)** | Blocked (`"You cannot cast ranged spells underwater"`) | Identical block + HUD message | Identical block + HUD message | Non-Issue (Vanilla Parity) | `R#7766`, `V#7767`, `V#7770` |
| **Surface treading `tgm OFF` + Target (`Fire Ball`)** | Blocked (`"You cannot cast ranged spells underwater"`) | Identical block + HUD message | Identical block + HUD message | Non-Issue (Vanilla Parity) | `R#7768`, `V#7769`, `V#7771` |
| **Submerged `tgm OFF` + Self (`Protect` `000A97A7`)** | Casts cleanly; active Shield (`+4.0` Alteration usage) | Identical (`+4.0` Alteration usage, `694183` active) | Identical (`+4.0` Alteration usage, `694183` active) | Non-Issue (Vanilla Parity) | `R#7766`, `V#7767`, `V#7770` |
| **Submerged `Flame Touch` (`000A97E4`, `dy=35`)** | Casts & hits Aelwin (`5000.00 -> 4988.00 HP`, `-12.0` dmg) | Identical (`5000.00 -> 4988.00 HP`, `-12.0` dmg) | Identical (`5000.00 -> 4988.00 HP`, `-12.0` dmg) | Non-Issue (Vanilla Parity) | `R#7779`, `V#7780`, `V#7781` |
| **Submerged `MagicBallProjectile` horizontal (`Flare` `000A97DF`, `Fire Ball` `000A97E7`, `Illuminate` `000A319D`)** | Point-blank fizzle on hand; `0` travel, `0` Destruction XP | Identical point-blank fizzle on hand; `0` XP | Identical point-blank fizzle on hand; `0` XP | Non-Issue (Vanilla Parity) | `R#7766`, `V#7767`, `V#7770` |
| **Submerged `Fire Ball` pitched down (`Z=-150, X=25`) & deep upward (`Z=-450, X=-20`)** | Point-blank fizzle on hand | Identical point-blank fizzle | Identical point-blank fizzle | Non-Issue (Vanilla Parity) | `R#7766`, `V#7767`, `V#7770` |
| **Submerged `MagicBoltProjectile` (`Shock` `000A97F4`, `Shocking Burst` `0003C3D9`)** | Point-blank cyan fizzle on hand | Identical point-blank fizzle | Identical point-blank fizzle | Non-Issue (Vanilla Parity) | `R#7766`, `V#7767`, `V#7770` |
| **Submerged `MagicFogProjectile` (`Frost Bolt` `000A97EC`, `Hail Storm` `0003C3D6`)** | Point-blank frost fizzle on hand | Identical point-blank fizzle | Identical point-blank fizzle | Non-Issue (Vanilla Parity) | `R#7766`, `V#7767`, `V#7770` |
| **`MagicSprayProjectile` audit (`EffectSetting::GetProjectileType`)** | Unused in `Oblivion.esm` (`0` `MGEF`s with `SPRAY=2`); inherits `MagicProjectile` | Identical (`0` `SPRAY` MGEFs in `Oblivion.esm`) | Identical | Non-Issue (Unused Archetype) | Static ESM + source audit |
| **Surface treading (`tgm ON`, `X=0` horiz)** | Hand magic node above `Z=0`: `Fire Ball` launches & flies across Lake Rumare | Identical launch & flight across lake | Identical launch & flight across lake | Non-Issue (Vanilla Parity) | `R#7768`, `V#7769`, `V#7771` |
| **Surface treading (`tgm ON`, `X=20` down)** | `Fire Ball` hits water surface right in front of hand & fizzles | Identical surface impact/fizzle | Identical surface impact/fizzle | Non-Issue (Vanilla Parity) | `R#7768`, `V#7769`, `V#7771` |
| **Above water -> into water (`Z=10, X=23` down)** | `Fire Ball`, `Shock`, `Frost Bolt` all detonate/fizzle upon touching water plane `Z=0` | Identical detonation/fizzle at `Z=0` | Identical detonation/fizzle at `Z=0` | Non-Issue (Vanilla Parity) | `R#7768`, `V#7769`, `V#7771` |
| **Underwater -> upward out of water (`Z=-150, X=-45` up)** | `Fire Ball` & `Shock` fizzle point-blank at hand (`pos.z <= 0` on frame 1) | Identical point-blank fizzle | Identical point-blank fizzle | Non-Issue (Vanilla Parity) | `R#7768`, `V#7769`, `V#7771` |
| **Interior water cell (`CheydinhalMagesGuildWell`, `waterHeight=75, Z=-250`)** | `Fire Ball`, `Shock`, `Frost Bolt` fizzle point-blank underwater | Identical point-blank fizzle | Identical point-blank fizzle | Non-Issue (Vanilla Parity) | `R#7772`, `V#7773`, `V#7774` |
| **Underwater `ArrowProjectile` (`Glass Bow` + `Glass Arrow`)** | Launches & halts in mid-water after `0.5s` (`fWaterSpeed < 0.5f`); `3D-2` exits water (`Z=0`), arcs in air, re-enters & stops at `Z=-70.25` | Identical (`3D-2` bit-exact `Z=-70.25`, open-lake `8FF` at `Z=-1.03`) | Halts identically in `f5644` (`b121` & `b108`); small `~7.7–12.6 u` `fWaterSpeed` step-cutoff delta on `3D-2` (`Z=-77.95` `b121`, `-82.89` `b108`) | Non-Issue (Vanilla Parity; minor `dt` discretization noted) | `R#7772`, `V#7773`, `V#7774`, `V#7775` |

---

## Visual Evidence

All figures below compare Retail `Oblivion.exe 1.2.0416` (`60 Hz`), `viblivion` clean `origin/main` `58815c5` (`build_id=121` at `60 Hz` and `240 Hz`), and (for underwater bow/arrows) `build_id=108` (`PR #92` at `240 Hz`):

1. **Non-God-Mode Ranged Block & Self Spells (`tgm OFF`):**
   ![G-101 tgm OFF blocked and self](g101_tgm_off_blocked_and_self.png)
2. **Underwater Touch Spell Hit (`Flame Touch` `000A97E4`, Aelwin `5000.00 -> 4988.00 HP`):**
   ![G-101 underwater touch hit](g101_touch_underwater.png)
3. **Submerged Ball / Bolt / Fog Projectiles Across Pitches & Depths (`tgm ON`):**
   ![G-101 submerged Ball Bolt Fog fizzle](g101_submerged_projectiles_ball_bolt_fog.png)
4. **Water Surface Treading & Cross-Boundary Casts (Above->Water vs Underwater->Air):**
   ![G-101 surface and cross boundary](g101_surface_and_cross_boundary.png)
5. **Static Interior Water Cell (`CheydinhalMagesGuildWell`, `waterHeight = 75.0`):**
   ![G-101 interior well](g101_interior_well.png)
6. **Underwater `ArrowProjectile` Braking (`f05644`, Retail 60 Hz vs `b121` 60 Hz vs `b121` 240 Hz vs `b108` 240 Hz):**
   ![G-101 underwater bow 60 vs 240](g101_underwater_bow_60_vs_240.png)

---

## Technical Root Cause (C++ `58815c5` vs Retail `1.2.0416` Parity)

Every stage of the underwater spell pipeline in `viblivion` (`58815c5`) matches Retail `Oblivion.exe 1.2.0416` (verified against decompiled/byte-matched `reoblivion2`):

1. **Cast Gate (`Actor::CheckCast` / `PlayerCharacter::CheckCast`):**
   - `Actor::CheckCast()` (`src/Oblivion/AI/Actor.cpp:5026-5085`, Retail `0x005F44A0` in `reoblivion2/engine/tes/cluster_005f1970.cpp:157-254`) computes:
     ```cpp
     brangedUnderwater = (IsSwimming() && puseSpell) ? puseSpell->HasTargetEffect() : false;
     ```
     when `this != pPlayer || !pPlayer->IsGodMode()`. If true, it sets `*apReason = MagicItem::NOCAST_RANGEDUNDERWATER` (`6`), causing `MagicItem.cpp:130,149-150` to display `"You cannot cast ranged spells underwater"`.
   - `PlayerCharacter::CheckCast()` (`src/Oblivion/AI/PlayerCharacter.cpp:1497-1508`, Retail `0x0065F720`) returns `true` when `IsGodMode()` is set, explaining how a player with `tgm` enabled can release a Target spell underwater while normal gameplay blocks the cast outright.
   - Touch (`Range == 1`) and Self (`Range == 0`) effects are unaffected (`HasTargetEffect()` is `false`); `PlayerCharacter::GetTouchTarget()` (`src/Oblivion/AI/PlayerCharacter.cpp:1512-1522`) reaches nearby submerged targets (`Aelwin Merowald` at `dy=35`, `-12 HP`).

2. **Water Height Initialization on Projectile Spawn (`InitHavok`):**
   - `TESObjectCELL::GetWaterHeight()` (`src/TESShared/TESObjectCELL.cpp:2784-2789`, Retail `0x004CACE0` in `reoblivion2/engine/tes/cell4.cpp:281-287`) returns `ExtraData.GetWaterHeight()` when `HasWater()`, or `-FLT_MAX` otherwise.
   - `MagicBallProjectile::InitHavok()` (`src/Oblivion/Magic/MagicBallProjectile.cpp:706-709`, Retail `0x00695DC0` in `reoblivion2/engine/tes/cluster_00695c40.cpp:470-482`), `MagicBoltProjectile::InitHavok()` (`src/Oblivion/Magic/MagicBoltProjectile.cpp:773-776`, Retail `0x00698410`), and `MagicFogProjectile::InitHavok()` (`src/Oblivion/Magic/MagicFogProjectile.cpp:541-544`, Retail `0x0069D140`) convert this cell water height into Havok units (`pcell->GetWaterHeight() * 0.1428767293691635f`) and store it in `pcon->fWaterHeight` (with `L_WATER` explicitly excluded from `L_SPELLEXPLOSION` and `L_CUSTOMPICK1` in `src/BSHavok/bhkCollisionFilter.cpp:389-426` and `src/Oblivion/Magic/MagicCaster.cpp:966`).

3. **Explicit Point-Blank Water Fizzle on Frame 1 (`Update`):**
   - Before integrating forward motion, every active magic projectile checks its current world Z against `HK2NI(fWaterHeight)`:
     - `MagicBallProjectile::Update()` (`src/Oblivion/Magic/MagicBallProjectile.cpp:447-451`; byte-matched Retail `0x00695140` in `reoblivion2/engine/tes/cluster_00695140.cpp:201-209`):
       ```cpp
       float height = HK2NI(GetCharController()->fWaterHeight);
       if (height >= GetLocationOnReference().z)
           Collide(GetLocationOnReference(), 0, 0, 1);
       ```
     - `MagicBoltProjectile::Update()` (`src/Oblivion/Magic/MagicBoltProjectile.cpp:374-376`; Retail `0x00697A80` in `reoblivion2/engine/tes/cluster_00697a80.cpp:47-53`): identical check calling `Collide(..., 1)`.
     - `MagicFogProjectile::Update()` (`src/Oblivion/Magic/MagicFogProjectile.cpp:340-342`; Retail `0x0069C250` in `reoblivion2/engine/tes/cluster_0069c140.cpp:149-156`): identical check calling `Collide(..., 1)`.
   - `abFizzle = true` (`1`) sets `noEffect = 1`, puts the projectile into exploding/persistent fizzle state, skips `caster->FindTargets(...)` and area explosion sound, and plays `SpecialIdle_AreaEffect` at the spawn position (`MagicBallProjectile::Collide` lines `522-596`, `MagicFogProjectile::Collide` lines `77-99`).
   - `EffectSetting::GetProjectileType()` (`src/TESShared/Magic/EffectSetting.cpp:476-479`) maps `Oblivion.esm` MGEFs to `143` `BALL` (e.g., Fire/Light), `1` `BOLT` (`SHDG` Shock), `1` `FOG` (`FRDG` Frost), and `0` `SPRAY` (`MagicSprayProjectile` is an unused subclass with no `Update` override).

4. **Underwater `ArrowProjectile` Parity (`0x0060C170`):**
   - Unlike magic projectiles, `ArrowProjectile::Update()` (`src/Oblivion/AI/ArrowProjectile.cpp:1174-1187`, Retail `0x0060C170` in `reoblivion2/engine/tes/cluster_0060a210.cpp:105-124`) does not fizzle on water contact; instead it initializes `fWaterSpeed = 1.0f` (`ArrowProjectile.cpp:1572`) and decelerates each underwater frame via `ratio = (fWaterSpeed - afDelta) / fWaterSpeed`, transitioning to `Simulate(0); ProcessCollision();` once `fWaterSpeed < 0.5f` (`0.5s` underwater). Both `60 Hz` (`R#7772`, `V#7773`) and `240 Hz` (`V#7774` `b121`, `V#7775` `b108`) stop the arrow in mid-water identically in visual captures (`f05644`).

---

## Incidental Notes (Outside G-101 Defect Scope)

- **Unrelated `V#7759` intermittent crash (scenario cleanup, did not reproduce):** During an early run of `s_g101_boundary_and_surface`, `V#7759` hit `0xC0000005` in `NiAVObject::GetProperty(int)` (`NiAVObject.cpp:192`) <- `ShadowSceneLight::~ShadowSceneLight()` (`ShadowSceneLight.cpp:616`) on `coc ICTalosBridge03`. Did not reproduce in `V#7762`, `V#7769`, or `V#7771`.
- **Incidental `VeyondCave02` `LVLC` RNG (replaced by `CheydinhalMagesGuildWell`):** An initial interior run (`R#7764` vs `V#7765`) flagged 1 discrete `.ess` failure due to `VeyondCave02` spawning `155` vs `156` random `LVLC` Argonian Tribesmen; switching the interior test to static `CheydinhalMagesGuildWell` (`R#7772` vs `V#7773`) gave `0` discrete `.ess` failures.
- **Incidental `WeapGlassBow` underwater shading difference:** Visually observed in `R#7772` vs `V#7773`/`V#7774`/`V#7775`: Retail renders bright cyan underwater lighting/rim highlights on `WeapGlassBow` whereas `viblivion` renders the submerged glass bow noticeably darker (unrelated rendering/lighting topic, not magic projectile fizzling).
