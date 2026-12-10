# ~~H-68: QA Runner & Scripts — Shots Taken on RNG-Driven Content: Loading-Screen Tip and Post-`coc` Weather (`s_door_exit`, `s_broadphase_transition_crash`)~~

| Field | Value |
|---|---|
| **ID** | `H-68` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — Shots Taken on RNG-Driven Content: Loading-Screen Tip and Post-`coc` Weather (`s_door_exit`, `s_broadphase_transition_crash`) |
| **Status** | ~~**FIXED in `8a07495` — validated twice**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

(a) `s_door_exit` `f1353` is a loading screen: Retail always shows the tip "How people feel…" (`R#583`, `R#2158`, `R#2380`); viblivion mostly "Alteration magic…", varying by run (Blocking `V#1019`, Conjuration `V#2630`), capping the shot at ~43%. (b) `s_broadphase_transition_crash` `f3488` (~30% in every pair): after `coc ICImperialLegionHQExit01` viblivion picks a different weather per run (`0x38EF1` `V#2684`, `0x38EF2` `V#2907`/`V#2201`, `0x38EEF` `V#1039`, clear `V#1325`) until the next weather-sync pin restores `0x38EEE`; all 6 Retail goldens are clear there (Retail `state.log` has no weather, so its pick is unproven). Both engines run vanilla `Sky::SetCurrentClimate` → `ResetWeather` (`Sky.cpp:1510`, `:800`); likely RNG draw-count drift (see G-43). viblivion also always shows the "Imperial City Prison" place label there, Retail never (H-47(c)). **Fix:** move the `f1353` shot to after the load fade; pin weather right after the `coc` (or shoot after the pin). **Fixed (`8a07495`, worker w27):** broadphase has no `fw`; the harness pin lands on the W press after the post-`coc` shot, so the script now types `fw 00038EEE 1` itself (+130 from 2930). door_exit drops shot 1160 (RNG loading tip, G-43); shot 1200 is kept because it shows the H-47 load-timing difference. **Validated (two runs each):** broadphase 96.49 → 98.20 / 98.20 (`R#3147`), door_exit 91.17 → 93.75 / 93.75 (`R#2158`, script unchanged).
