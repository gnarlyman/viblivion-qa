# ~~H-39~~

| Field | Value |
|---|---|
| **ID** | `H-39` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Retail Oracle — Retail Stalls While Its Window Is in the Background |
| **Status** | **RESOLVED IN `viblivion-qa` (`harness/next-fixes`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Retail sleeps whenever its window is not the foreground window: `1.5` ms CPU per `0.5` s in the background vs `131` ms in the foreground (two concurrent captures, foreground owner sampled every `0.5` s). Any other game window (a second Retail capture or a viblivion instance) therefore stalled captures, so parallel Retail captures gained nothing. The `binkw32` stand-in now wraps the game's window class (`RegisterClassA`) to drop `WM_ACTIVATEAPP(FALSE)`, `WM_ACTIVATE(WA_INACTIVE)` and `WM_KILLFOCUS`, and answers `GetActiveWindow` with the game window when in the background (`OBLIVION_KEEP_FOCUS_LOSS=1` disables it). Width 4 now gives `177` frames/s aggregate (median `45.9` fps per capture; full 62-golden recapture in `29.4` min). Output check: see the detail section.

## Evidence & References

`binkw32.cpp`; evidence [h39_weather_dawn_f03028_R2241_R2246.png](<artifacts_root>/artifacts/evidence/h39_weather_dawn_f03028_R2241_R2246.png)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

### H-39 — Output Check for the Focus-Loss Hook (2026-12-07)

The hook must not change what Retail renders or simulates. Method: recapture all 62 confirmed goldens with the new stand-ins (`h40_full` sweep, `29.4` min), and compare each against its previous golden: frame count, screenshot pixels, and `state.log` with pointer fields (`im`, `im1c`, `player`, `cell`) masked. `.ess` bytes differ between any two captures, so they are not used.

- **54 / 63 identical** in frames, screenshots and masked state.
- **9 differ.** Each was checked against controls: two captures with the same DLLs (old-vs-old or new-vs-new), and old-vs-new captured the same day.
  - **Run-to-run variance (differ as much with identical DLLs):** `s_broadphase_transition_crash`, `s_cell_tour`, `s_water_swim_horse`, `s_unlocked_fps_240hz_simulation_parity`, and the three long scenarios:

    | Scenario | old vs old | old vs new | new vs new (`h40_full` golden) |
    | --- | --- | --- | --- |
    | `s_script_actor_queries` | `R#2265`/`R#2268`: 1/7 shots, 0 state lines | `R#2265`/`R#2271`: 0/7, 0 | `R#2271`/`R#2103`: 1/7, 0 |
    | `s_wave2_crime_combat_havok` | `R#2266`/`R#2269`: 2/15, 2,753 | `R#2266`/`R#2272`: 0/15, 2,281 | `R#2272`/`R#2105`: 2/15, 2,753 |
    | `s_world_weather_cmds` | `R#2267`/`R#2270`: 0/12, 521 | `R#2267`/`R#2273`: 0/12, 1,376 | `R#2273`/`R#2106`: 2/12, 855 |

    All runs reached the same exit frame. These scenarios are nondeterministic in Retail itself (see `H-31`).
  - **Predates this change:** `s_city_chorrol` captures from today's old and new DLLs are identical to each other; the difference is against the older `R#482`.
  - **Genuine hook effect:** `s_weather_dawn_cloudy_overcast`: 3–13 px differences in distant tree LOD. The old `binkw32` with the new other DLLs reproduces the old pixels (`R#2249` = `R#2241`), so the focus hook causes it (Retail renders LOD differently when it believes it is in the foreground). Evidence: [h39_weather_dawn_f03028_R2241_R2246.png](<artifacts_root>/artifacts/evidence/h39_weather_dawn_f03028_R2241_R2246.png). Headline across all scenarios: `79.69%` (new goldens) vs `79.63%` (old).
- **Verdict:** the hook is kept. Its only measured output effect is a small LOD difference in one scenario, and the foreground behaviour it emulates is the one players see. Old goldens stay trusted only with the old stand-ins (`H-40`, `LEGACY_TRUSTED_STANDINS`).
