# ~~H-122: `s_cell_tour` Wilderness02 Arrival Shot Came Before the Weather Pin~~

| Field | Value |
|---|---|
| **ID** | `H-122` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_cell_tour` Wilderness02 Arrival Shot Came Before the Weather Pin |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Shot f3790 came right after the Wilderness02 load, before weather sync's pin at the walk. Entering an exterior picks the weather at random (`stochastic_coc_weather`): Retail had a clear sky (38EEE), viblivion an overcast one (38EEC). Fix: the script types `fw 00038EEE 1` right after the load (frames 3260–3345). Weather sync then skips its own pin, so the walk and the last two shots move 130 frames earlier. New Retail golden R#3935. Before: 88.06 / 88.06 (V#3792/V#3723 vs R#2984). After: **89.47 / 89.47** (V#3936/V#3937), f3790 35.4 → 68.6. The rest of the loss is G-73 (grass) plus the known `.ess` one-dynamic-ref gap (163 vs 162, as in H-112). Also checked in `s_wave3_underwater_stealth_mounted` (88.87, V#3927/V#3930 pixel-identical): there is no scenario-side fix. The phase-1 sneak shots f2778–2868 (64–68) are random light flicker: `TESLight.cpp:654/667-669` draws from the RNG, and the two engines draw in a different order. The state track (75%) is G-35. Water waves at f5157/f7593 are uninvestigated.
