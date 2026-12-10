# H-65: Retail Oracle — Retail Workers Run `sched` (One Round per Present); viblivion's Run Free

| Field | Value |
|---|---|
| **ID** | `H-65` |
| **Domain** | Harness / QA |
| **Category / Title** | Retail Oracle — Retail Workers Run `sched` (One Round per Present); viblivion's Run Free |
| **Status** | **OPEN — worker-reported, effect unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w4: Retail is captured with `OBLIVION_THREAD_MODE=sched` (binkw32 stand-in, `tools/retail_standins/binkw32.cpp:57-89`), so a `coc` load lasts 112 frames on Retail vs 20 on viblivion (`s_exotic_creatures_weapons` R#2123 world 373→485 vs V#2668 372→392). Spawned actors may get collision later on Retail as a result, which would bias spawn/AI scenarios (`s_creature_brawl` first divergence is the first gameplay frame after `placeatme`). Test: capture `s_creature_brawl` twice with `"retail_thread_mode": "free"` (already supported per scenario). **Addendum (2026-12-08, worker a022):** the `placeatme` landing spot of the `s_creature_brawl` mud crab depends on thread timing: Retail `R#3278` (-43.76, -38.99), viblivion `V#3286` / `V#3288` (-19.61, -76.30), viblivion `--thread-sched` `V#3287` (-111.50, 65.70). `PlaceAtMeFunction` (`TESScriptFunctions.cpp:9822-9971`) only pulls back along a pick ray, and these sideways offsets are not on that ray, so the shift happens later when the actor is set up (code not read).
