# G-143: the shock bolt's tail retracts at the frame rate, so lightning vanishes up to 4× sooner at 240 FPS

- **Domain:** Game Issue (`viblivion` High-FPS Parity; original-engine code) / Rendering / Magic (`BoltShaderProperty`). Present on `main` `04cedf5`.
- **Status** — **Covered by [#115](https://github.com/new-coke/viblivion/pull/115)** (`b6d8b94`). [fork #31](https://github.com/gnarlyman/viblivion/pull/31) closed. Shock bolts now update on simulation ticks. The closed fork restored 850 ms at 240 FPS. Bolt lifetime on #115 remains unverified.
- **What players see:** after a shock spell hits, the lightning bolt shrinks away over about 0.4 s at 60 FPS. At 240 FPS it flashes and is gone in about 0.1 s.

| `main` 60 FPS, 650 ms (V#11122) | `main` 240 FPS, 650 ms (V#11120) | fix 240 FPS, 650 ms (V#11127) |
|:---:|:---:|:---:|
| ![](bolt_main_60_650ms_v11122.png) | ![](bolt_main_240_650ms_v11120.png) | ![](bolt_fix_240_650ms_v11127.png) |

## Cause

- `BoltShaderProperty::UpdateBolt` (`src/BSShader/BoltShaderProperty.cpp:27-31`; Retail PC1.2.1 `0x007F3530` is the same) removes `max(1, (int)(dt * added / elapsed))` tail segments per frame.
- A shock bolt (2000 u/s, 32 u segments) adds about 62 segments per second, so the count truncates to 1 at any frame rate above 62.
- The tail therefore retracts 60, 144 or 240 segments per second.

## Fix

- Under `#ifdef VIBLIVION`, frames shorter than 15 ms remove segments in whole 1/60 s steps, each the count of one 60 FPS frame. Leftover time carries in the new member `fCleanupTime`.
- Frames of 15 ms or longer take the original path.

## Verification

- **Scripts:** [`bolt_60.txt`](bolt_60.txt), [`bolt_144.txt`](bolt_144.txt), [`bolt_240.txt`](bolt_240.txt). At night on Talos Bridge, a marker casts Low-Damage Shock (0004EFDE) at a bandit about 820 u away, with AI off. A screenshot is taken every 50 ms.
- **Metric:** [`bolt_metric.py`](bolt_metric.py) counts the bolt pixels. The table shows the time at which the bolt is gone.

| Build | 60 FPS | 144 FPS | 240 FPS |
|---|---|---|---|
| `main` 164 | 850 ms (V#11119, V#11122) | 632 ms (V#11131, V#11134) | **550 ms** (V#11120, V#11121) |
| fix 234 | 850 ms (V#11129, V#11132) | 826 ms (V#11130, V#11133) | 850 ms (V#11127, V#11128) |

- **60 FPS regression check:** `compare-builds 164 234` over 6 combat and magic scenarios. No regressions and no crashes.
  - Identical: `s_wave3_particles_magic_effects`, `s_spell_impact_light_decay_probe`, `s_fight`.
  - Closer to Retail with the fix: `s_combat_knockback_ragdoll_block` (+7.9 pp) and `s_spells_ranged_summon` (+1.1 pp).
  - `s_spell_cast` changed slightly (98.7%).
  - These differences come from combat AI timing noise (G-90); the 60 FPS code path is unchanged.
  - Run pairs: 11135/11136, 11137/11138, 11139/11140, 11141/11142, 11143/11144, 11145/11146.
- **Ruled out in the same pass:** `CombatController.cpp:5238` approach check. `HandleClose` only runs during the short walk-in, which already counts as "not closing" at 60 FPS. A bandit's approach was smooth at 60 and 240 FPS (V#11123, V#11126, V#11124, V#11125).
- Notes: `E:\ViblivionQA\scratch\fpsleads\NOTES.md` (local).