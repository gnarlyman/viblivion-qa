# G-128: Overexposed frames after a melee hit on build 162 (#16 `dadda4b`) vs build 143 (#113 alone)

| Field | Value |
|---|---|
| **ID** | `G-128` |
| **Domain** | Non-Issue candidate (originally: Game candidate / Rendering (exposure)) |
| **Status** | **NON-ISSUE candidate.** The bright frames are the light from a Heat Shell (fire shield) spell that the NPC sometimes casts in combat. Which spell she picks changes from build to build; no build renders the light differently. Also seen on `main` (`04cedf5`), so neither #113, #115 nor fork #16 causes it. |
| **Investigated** | 2026-12-16, builds 164 / 163 / 143 / 175 (+162), 60 and 240 FPS, 34 runs `V#9847`–`V#9886` |

## What was reported

V#9652 (build 162, fork #16 `dadda4b`) and V#9653 (build 143, #113 alone) ran the same `@repro` script (`decal.txt`, a blood-decal check: `coc WarehouseLock`, `tai`, place Earana `000224E2`, four sword swings, `s_repro_idle_long` host, shim 60 Hz). From `Repro_hit_0` on, build 162 looked much brighter and warmer.

| V#9652 (162) `hit_0` | V#9653 (143) `hit_0` |
|---|---|
| ![](orig_V9652_b162_hit0.png) | ![](orig_V9653_b143_hit0.png) |

Earana is casting in both runs, but a different spell in each. On 162 her hand carries a yellow flame, and on 143 a purple glow. Her leveled spell list (`LL2MageLvl100`, in `Oblivion.esm`) contains Shield and Fire Shield spells, including `StandardFireShield2Apprentice` "Heat Shell" `000A9806`. The fire-shield effect carries a light that brightens the whole storeroom for as long as the effect lasts.

## Tests

The scripts are in this folder. The metric is [`lum.py`](lum.py): mean Rec.709 luma and the share of clipped pixels (any channel ≥ 250), measured on the scene area with the HUD and sword cropped out. All runs used `--shim`, `s_repro_idle_long` and `General:sHarnessConsole=0.5:repro <script>`, with `@fps 60` + `--shim-fps 60` or `@fps 240` + `--shim-fps 240`.

### 1. Combat series ([`g128_combat_60.txt`](g128_combat_60.txt); the 240 variant only changes `@fps`)

The same setup as the report, with a screenshot every 200 ms from before the first swing to 3.4 s after the last (42 frames). **Lit** means the scene settles at Y ≈ 106–110 with about 10–12 % clipped pixels after the NPC casts Heat Shell. **Normal** means it settles at Y ≈ 60–62 with about 1–2 % clipped.

| Build | FPS | Runs | Result |
|---|---|---|---|
| 164 `main` `04cedf5` | 60 | V#9849, V#9852 | **Lit** (both) |
| 164 `main` | 240 | V#9858, V#9859 | normal (both) |
| 163 `main` + #115 | 60 | V#9850, V#9851 | **Lit** (both) |
| 163 | 240 | V#9860 / V#9861 | **Lit** / normal |
| 143 #113 alone | 60 | V#9853, V#9854 | normal (both) |
| 143 | 240 | V#9862, V#9863 | normal (both) |
| 175 #16 head `10386f2` | 60 | V#9848, V#9855 | normal (both) |
| 175 | 240 | V#9847 / V#9864 | normal / **Lit** |
| 162 #16 `dadda4b` | 60 | V#9856, V#9857 | normal (both) |

In every **Lit** run the NPC raises a yellow-flaming hand first, as in the original V#9652. The brightness then stays at that level until the end of the run, about 3 s or more. In the **Normal** runs she casts no fire shield.

| main 164 @60: NPC casts Heat Shell (V#9849 t18) | main 164 @60: room lit afterwards (V#9849 t35) |
|---|---|
| ![](V9849_b164main_60_npc_casts_heat_shell.png) | ![](V9849_b164main_60_lit_after.png) |

| 175 @240: same cast (V#9864 t29) | 175 @60: no fire shield (V#9848 t35) | 143 @60: no fire shield (V#9853 t35) |
|---|---|---|
| ![](V9864_b175_240_npc_casts_heat_shell.png) | ![](V9848_b175_60_no_cast.png) | ![](V9853_b143_60_no_cast.png) |

Each build gives exactly the same numbers in both runs at a given FPS, with one exception: build 163 and build 175 at 240 FPS each split one Lit, one normal. The spell choice is combat AI, so it changes with code layout and timing (see the G-90 note in `docs/repro/README.md`). Build 162 is Lit in V#9652 under the original script and normal under this one. The brightness depends on the spell the NPC picks, not on the build.

### 2. Deterministic control ([`g128_forced_cast_60.txt`](g128_forced_cast_60.txt)): no combat; the player casts Heat Shell on itself

| Build | 60 FPS runs | Peak Y / clip | 240 FPS runs | Peak Y / clip |
|---|---|---|---|---|
| 164 `main` | V#9867, V#9868 | 159 / 43.4 % | V#9869, V#9870 | 154 / 44.2 % |
| 163 `main`+#115 | V#9871, V#9872 | 159 / 43.3 % | V#9873, V#9874 | 160 / 50.9 % |
| 143 #113 | V#9875, V#9876 | 171 / 54.9 % | V#9881, V#9882 | 160 / 47.0 % |
| 175 #16 head | V#9883, V#9884 | 159 / 43.3 % | V#9885 / V#9886 | 163 / 53.2 % ; 160 / 50.9 % |

On every build the cast flash spans the same frames (c04–c11, about 1.4 s), and the scene returns to Y ≈ 61 at the same frame. At 60 FPS, builds 164, 163 and 175 match to within 1 luma step on every frame. Build 143 sits on an older base (`b624331`) and peaks a little higher at 60 FPS, the reverse of the report. At 240 FPS, builds 163 and 175 match frame for frame. The 60 vs 240 shapes differ by a few frames. No build shows extra brightness or a lingering overexposure.

| main 164 @60 forced cast (V#9867 c09) | 175 @60 forced cast (V#9883 c09) |
|---|---|
| ![](V9867_b164main_60_forced_cast.png) | ![](V9883_b175_60_forced_cast.png) |

## Verdict

- **Not a regression from #113, #115 or #16.** The bright frames appear on plain `main` (2 of 2 runs at 60 FPS). With a deterministic cast, the light renders the same on `main`, `main`+#115 and #16.
- **Cause:** an NPC combat-AI decision to cast Heat Shell, whose effect light brightens the room. The decision changes across builds and FPS, as other combat-AI timing does (G-90).
- **FPS-dependent?** Only the AI's spell choice changes with FPS. The brightness of the light itself does not.
- **Not tested:** `bPhysicsInterpolation=0` and `RenderThread=0`. No frame-rate-dependent exposure or adaptation showed up, so these were not run.

## Limitations

- **No Retail comparison.** Whether Heat Shell's light is as bright in Retail as in viblivion was not measured. A Retail check would need a new scenario (`player.cast 000A9806 player` after `coc WarehouseLock`). Any difference found there would be a `main` vanilla-parity question, not a #16 one.
- The combat series used `tai`, as the original script did, and Earana still casts spells.

## Proposed tracker status

`~~G-128~~ | Non-Issue (AI spell choice) | Bright frames after the melee hit are Earana's Heat Shell (fire-shield) light, cast by combat AI on some builds/FPS and not others; also on main 164 (V#9849/V#9852); forced-cast control identical on 164/163/175 at 60 and 240 FPS (V#9867–V#9886). Not caused by #113/#115/#16. Retail light-intensity parity unverified.`
