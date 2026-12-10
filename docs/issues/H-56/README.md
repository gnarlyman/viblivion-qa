# ~~H-56: QA Shim / Retail Oracle — `s_guard_arrest_jail` Guard's Last Line Lasts 65 Frames Longer on Retail; Jail Load Then Not Load-Paused~~

| Field | Value |
|---|---|
| **ID** | `H-56` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Shim / Retail Oracle — `s_guard_arrest_jail` Guard's Last Line Lasts 65 Frames Longer on Retail; Jail Load Then Not Load-Paused |
| **Status** | ~~**FIXED by H-83 (QA Shim tick base)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User asked why the scenario desyncs after `f1833` (Opus subagent investigation, key points re-checked). `f1833` is world-relative frame `1091`, during the guard's line "Hope you rot, criminal scum." after "Go to Jail" (clicked at rel `1011` on both). viblivion closes that dialogue at rel `1136`, Retail at `1201`, in all 10 viblivion runs checked (builds `16`/`37` and older) and all 3 current Retail goldens (`R#589`, `R#2152`, `R#2385`). viblivion's jail load then starts at rel `1182`, 65 frames before Retail's load mark (`1247`), outside the shim's `kLoadMarkWindow = 15` (`tools/vib_shim/vib_sdl2_shim.cpp:294`, `:1775`), so the load is not paused: shim logs of `V#2698`, `V#2716`, `V#2215` all read `load_pause: skip f=… rel=1182 (no Retail load_mark within 15)`. viblivion is back in the world at rel `1210` vs Retail `1366`; shots `f1903..f2093` mismatch (SSIM ~0.3/0.1/0.4 in every pair) and realign at `f2193`. Dialogue closes when the voice sound stops playing (`DialogMenu.cpp:261-283`, `TESGameSound::IsPlaying`), so the 65 frames most likely come from when the audio backends report the voice finished: Retail stand-in `tools/retail_standins/dsound.cpp` vs viblivion OpenAL under the shim's virtual audio clock. Which matches real Retail is unknown. Also found: script line 28 holds mouse button 0 with no release; the Continue click (script `2070`) lands 16 frames before the tutorial popup appears, so the popup stays open at the end on both engines. `H-50`'s 6 cell mismatches are separate: `V#2716` alone opened the dialogue 8 frames early. Next: log voice play/stop frames on both engines (dsound stand-in log, shim `alSourcePlay`/stop) for one run each; consider matching load marks by order/cell instead of ±15 frames; fix the two script steps.

## Evidence & References

subagent report 2026-12-08; shim logs `V#2698`/`V#2716`/`V#2215` **Resolved (2026-12-08):** caused by H-83 (the guard's "Hope you rot" line was a `PlayAfter` voice that never started). In `V#3244` (build 53, fixed shim), the jail load starts at rel 1313 against Retail's mark 1314 and is load-paused; before the fix, `V#3105` started at rel 1249 and skipped it. Score 90.67 → 91.89. `s_wave4_prison_crime_stats_menus` also lost its jail skip (rel 4907 → 4971 against mark 4972, `V#3246`), but its score did not improve (78.07, one run).
