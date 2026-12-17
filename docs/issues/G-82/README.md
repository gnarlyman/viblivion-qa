# G-82: Frost-Impact Glow Fades Faster (Dimmer) on viblivion

| Field | Value |
|---|---|
| **ID** | `G-82` |
| **Domain** | Game Issue (candidate) — Rendering / magic effect lighting |
| **Category / Title** | Frost-Impact Glow Fades Faster (Dimmer) on viblivion |
| **Status** | **OPEN — brightness only (timing matches); cause untraced** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_spells_ranged_summon` f4131–f4785: after the frost bolt hits the far wall, all 24 viblivion runs since V3902 are darker than Retail at the impact glow (f4541 mean −8/−11/−15 to −35/−40/−47 RGB), none brighter; Retail R3886, R3923, R5528 identical; f4105 (before the hit) matches. Suspects (inferred): `Explosion` / `MagicFogProjectile` light or particle fade timing (a G-77-style double time accumulation), less likely Vulkan light culling. Next: `s_spell_impact_light_decay_probe`. Evidence: `scratchpad\h141rev\` `sp_4541_runs.png`, `sp2.png`. **2026-12-08 probe (verified):** `s_spell_impact_light_decay_probe` R5797 vs V5798 (shots every 6 frames): the Hail Storm frost glow's onset (3977) and end (~4229) match Retail; viblivion is 10–16 darker on the plateau and 24–33 darker in the fade-out (4139–4187); the Frost Bolt is 15–24 darker at 3742–3748; the cast flash (3959–3971) matches within 1.2. Darker on ceiling, walls and floor but brighter on faces under the roof beam (`scratchpad\g8182\p82_diffmap.png`) — an orientation-dependent mask, pointing at dynamic point-light shading (position, radius, falloff) or mist-particle lighting rather than a fade rate. Verified identical to Retail: `MagicLight::Update` (`MagicLight.cpp:66-98` vs `0x0069DDA0`), `MagicLight::Init` (`:38-62` vs `0x0069DED0`, radius 500), `ShadowSceneNode::AddLight` (`ShadowSceneNode.cpp:872` vs `0x007C6AE0`); the light record `SpellFrostDamage` (0003AB85) has no flicker/pulse flag; no `TES4_FPS_UNLOCK` block in `MagicBallProjectile` / `MagicProjectile::Process` / `MagicLight`. So G-77-style timing is ruled out. Next: how the Vulkan lighting shaders apply the radius-500 dynamic light (`ShadowLightShader.cpp:2438`, `Lighting30Shader.cpp:1325`), possibly together with G-80. Standalone repro (from the script): `coc` to an interior; `player.addspell 0003C3D6`; cast Hail Storm at a wall ~500 u away; the wall glow is dimmer than on Retail. **Not G-80 (2026-12-08, measured):** build 80 probe V#5847 and `s_spells_ranged_summon` V#5874 are pixel-identical (md5) to build 63 (V#5798, V#5605; all 93 / 26 shots). The scene is an interior with no sun, so the sun-only G-80 change never applies; the G-84 point-light mismatch would make Retail darker, the opposite direction. Glow shots 4085–4300 are 7.07 levels darker over the full frame (10.65 in the centre); the fade-out 18–30 darker. Cause still untraced; next: the `ShadowLightShader` point-light path (`:2438`).

**2026-12-16 re-investigation (open-items worker; notes `E:\ViblivionQA\scratch\openitems\NOTES.md`, local).** The point-light lead is ruled out, and the cause is still unproven.
- **Not HDR:** with HDR off on both sides, the f4253 mean is 79.7 on Retail (R#11264, R#11277, R#11285 identical) vs 54.3 on 164 (V#11270).
- **Not the light's timing:** with cdb on both engines (R#11277, V#11283), the Hail Storm light `0003AB85` fades the same (0.5 s in, then a 5.0 s fade-out in 300 updates), and so do the bolt lights. `MagicLight::Update` (0x69DDA0), `MagicBallProjectile::Update`/`::Collide` (0x695140, 0x695400) and `MagicFogProjectile::AdjustParticles` (0x69C9A0) match the source.
- **What differs is the `frostCloud.NIF` haze.** On Retail it fills the room for about 5 s; on dark runs it is gone after about 2 s.
- **Build 164 has two modes:** dark 59.0 (V#11141, V#11278, V#11283) and bright 81.1 (V#11286, which ran with cdb breakpoints). Retail with HDR on reads 95.2 (R#5797). The modes differ slightly even at f968, before the cast.
- **No commit is to blame yet:** an earlier one-run-per-build bisect (103/90 bright, 121/124/142 dark, 143 bright) is invalid because of the two modes.
- **Lead (unverified):** on Retail, cdb shows the cloud emitter's 1.833 s lifespan scaled by 2.5 to 4.58 s. Dark runs lose the haze at about 1.83 s, as if the scaled lifespan never reaches the drawn particles; possibly a race with background loading. Even bright runs stay about 14 below Retail.
- **Next:** log (no breakpoints) in `MagicFogProjectile::Init3D` / `AdjustParticles` and the per-frame emitter lifespan, over 6 or more runs of build 164.

**2026-12-16 follow-up (logging builds, no breakpoints; local branch `diag/g82-fog`, builds 253 and 255):**
- **Lifespan theory disproved.** In dark runs, `MagicFogProjectile::AdjustParticles` (`MagicFogProjectile.cpp:421`) does scale the drawn systems' lifespans from 1.83 to 4.58 s, and particles live about 4.7 s (V#11294 `FogDiag.log`).
- **The mode is set before the cast.** At f968 dark and bright differ in 7722 pixels, all warm light from the left candle area. Within a mode, runs are bit-identical (dark: V#8482, V#11141, V#11278, V#11283, V#11291; bright: V#11286, V#11293). The "haze" is the fog light on room surfaces, which bright and Retail show and dark lacks.
- **Bright is rare:** 1 of 15 runs (V#11293; dark V#11291-11296, V#11302-11304, V#11310-11312, V#11322, V#11325, V#11326).
- **The light log is deterministic within a mode:** V#11302 vs V#11303 show 0 differences in 530 entries. One bright `LightDiag.log` (build 255) diffed against a dark one (`E:\ViblivionQA\scratch\openitems\lightcmp.py`) should show which light assignment differs.
- **Lead (unproven):** light-to-object assignment depends on load order. Ties in `BSShaderLightingProperty::AttachLight` (about line 303) keep insertion order.
- **Neither mode matches Retail.** Dark is closer at f968, bright at f4253.
- **Parked:** too rare to chase cheaply. Images: `E:\ViblivionQA\scratch\openitems\g82_*.png` (local).