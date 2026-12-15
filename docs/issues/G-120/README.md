# G-120 (Closed Non-Issue): NPC Hair Visible as Silhouette on Top of Fire Effect Shaders (`1.2.0416` Vanilla Parity)

> **Classification: NON-ISSUE (Vanilla 2006 Retail `1.2.0416` Parity — NOT a `viblivion` or [PR #113](https://github.com/new-coke/viblivion/pull/113) bug).**

| Field | Value |
|---|---|
| **ID** | `G-120` |
| **Domain** | Non-Issue / Rendering & Alpha Sorting (`1.2.0416` Vanilla Parity) |
| **Category / Title** | NPC Hair Renders as a Dark Silhouette on Top of Active Fire Effect Shaders (`MagicShaderHitEffect`) |
| **Status** | **CLOSED — NON-ISSUE (confirmed 1:1 Retail `1.2.0416` parity across 4-way visual check: Retail, `viblivion` `main`, PR #113 `RT=0`, PR #113 `RT=1`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | Audited during [`new-coke/viblivion#113`](https://github.com/new-coke/viblivion/pull/113) testing alongside [`G-118`](../G-118/README.md) and [`G-119`](../G-119/README.md) |

---

## Summary & Verification (`s_yellowtick_hair_fire_probe`, `YellowTickCave02`)

Investigated user report *"npc hair is visible through fire effects"* with a 4-way test in `YellowTickCave02` (`Earana` `000277F0`, unhooded haired mage) across:
1. **Retail 32-bit `Oblivion.exe` (`1.2.0416`)** (`run 36`)
2. **`viblivion` `origin/main` (`b624331c`)** (`run 37`)
3. **`viblivion` PR #113 `RenderThread=0`** (`run 38`)
4. **`viblivion` PR #113 `RenderThread=1`** (`run 39`)

Results:
- **Foreground world fire (`FireOpenLarge` `00067181` + campfire `0005E3EA`, `f02519`) and `CreatureAtronachFlame` (`0001E5EF`, `f02717`):** Flames render cleanly in front of NPC hair identically across Retail `1.2.0416` and all 3 `viblivion` builds.
- **Engulfing Fire Damage `MagicShaderHitEffect` (`pms 000852FE 6`, `f03501` & `f03546`):** All **4 engines — including Vanilla Retail `1.2.0416` — identically draw the NPC's dark hair silhouette cleanly on top of / cutting out the bright fire flames.**

---

## Technical Cause (Vanilla Engine Alpha-Sort Order)

1. Both `HairShader` (`D3DRS_ALPHABLENDENABLE = 1`, `D3DRS_ZWRITEENABLE = 1`, `src/BSShader/HairShader.cpp:570-575`) and `ParticleShader` (`D3DRS_ALPHABLENDENABLE = 1`, `D3DRS_ZWRITEENABLE = 0`, `src/BSShader/ParticleShader.cpp:479-489`) enter `kAboveWaterAlphaGeometry` (`BSShaderAccumulator.cpp:1778-1796`) and are sorted back-to-front by a single per-geometry `WorldBound().m_kCenter` depth (`NiAlphaAccumulator.cpp:120-146`).
2. For an attached `MagicShaderHitEffect` particle cloud (`spParticleNode` centered at the actor's root `WorldBound`), the NPC's hair mesh `m_kCenter` can lie closer to the camera along the view direction than the particle emitter's `m_kCenter`.
3. `NiAlphaAccumulator::Sort()` therefore draws all 120 fire particles first and draws `HairShader` afterward, blending the opaque/cutout dark hair directly on top of particles orbiting in front of the NPC's head — identically in 2006 Retail `Oblivion.exe` and `viblivion`.

### 4-Way Visual Proof (`YellowTickCave02`, Fire Damage EFSH `000852FE` on `Earana`, `f03501`)

| Retail `1.2.0416` (`run 36`) | `viblivion` `main` (`run 37`) | PR #113 `RT=1` (`run 39`) |
| :---: | :---: | :---: |
| ![Retail 1.2.0416](g120_efsh_fire_retail_f03501.png) | ![viblivion main](g120_efsh_fire_base_f03501.png) | ![PR113 RT=1](g120_efsh_fire_rt1_f03501.png) |
