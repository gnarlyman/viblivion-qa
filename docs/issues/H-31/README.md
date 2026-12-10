# H-31 (`P1`): viblivion `--shim` Run-to-Run Nondeterminism (Solo)

| Field | Value |
|---|---|
| **ID** | `H-31` |
| **Domain** | Harness / QA |
| **Category / Title** | viblivion `--shim` Run-to-Run Nondeterminism (Solo) |
| **Status** | **OPEN (`viblivion-qa` only)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Two back-to-back solo (width 1) sweeps of the same build (`16`), scenarios and cached Retail goldens gave different headlines in `20/24` scenarios (mean `4.44 pp`, `7/24` above `2 pp`). Examples: `s_lockpick_sneak` `87.92` vs `41.18` (`frames_run` `1757` vs `1763`), `s_wolf_death` `80.01` vs `66.27`, `s_dialogue_barter` `54.73` vs `39.82`, `s_swamp_telepe` `75.95` vs `63.84`. Only `s_fight`, `s_console_menu_race`, `s_look_around` and `s_facegen_racemenu_chargen` were stable within `0.05 pp` across all 6 passes. A single run is therefore not a reliable signal for small deltas or build-vs-build verdicts. Cause not yet isolated: the comparator is deterministic for identical inputs (`s_fight` gives `78.19` on every pass), so the variance comes from the viblivion run

## Evidence & References

`scratchpad` benchmark reports `report_w1.json` / `report_w1b.json`; runs `V#1078..V#1101` vs the control pass

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- **H-31 (`P1`): viblivion `--shim` Run-to-Run Nondeterminism (Solo)** — **OPEN (`viblivion-qa` only)**: see the backlog row and the `H-28` determinism table.
  - **Divergence analysis (2026-12-07; `s_lockpick_sneak` `V#1094` vs `V#1214`, same build 16, both solo, both against `R#588`):**
    1. **Inputs are identical.** Both shims delivered `473/473` events at the same frames relative to the world anchor (anchor frame `114` vs `113`), and the state tracks match exactly up to `world_frame 578` (apart from a `0.14u` z settle at `wf 7` that reconverges by `wf 10`).
    2. **The first real divergence is a `coc` load while the console is open.** The cell changes at `wf 580` in both runs, but the menu-close sequence (`mode 3 -> 5`) runs at `wf 589` in `V#1094` and at `wf 583` in `V#1214`. The game resumes (`mode 1`) at `607` vs `608`. From there the same frame-scheduled keys land in different game states: `V#1094` opens the lockpick menu at `wf 682`, `V#1214` at `wf 659`. `V#1214` executes the `GetStage` console line 3 times, and the end save gives `Game Saved` in `V#1214` but `You cannot save right now` in `V#1094`. Final position: `(1664, 1583)` vs `(1566, 2492)`.
    3. **This is common, not specific to lockpick.** Across the 24 scenarios of the two width-1 passes (`report_w1` / `report_w1b`), 19 have at least one non-game span (`mode != 1`: menus, console, loads) whose start or length differs by `1–3` frames between the passes. In 10 scenarios the player position later diverges by more than `5u`, and 8 of those 10 diverge *after* the first differing span (largest headline swings: `s_lockpick_sneak` `46.7 pp`, `s_dialogue_barter` `14.9`, `s_wolf_death` `13.7`, `s_swamp_telepe` `12.1`).
    4. **There is a second, smaller mechanism.** `s_coast_fort` (`2.5u` at `wf 766`) and `s_wolf_death` (`1.2u` at `wf 548`, player standing still) drift in `mode 1` with no differing span before them. That is consistent with AI / physics timing (for example an NPC pushing the player); it was not investigated further.
  - **Cause (mechanism 1):** the shim clock is virtual per presented frame, but load and menu transitions finish after a variable number of presents. This is consistent with asynchronous loading that runs on real time; I have not proven it at the thread level. Because script events are scheduled by frames since the world anchor, they don't wait for a load to finish, so a `1–6` frame load difference shifts every later input relative to game state.
  - **Fix:** this is the same mechanism `H-23` targets. The `H-23` Layer 1 load-paused script clock, with wait barriers, should remove mechanism 1 from both the run-to-run noise and the Retail-vs-viblivion drift. Mechanism 2 would remain.
  - **Until then:** verdicts need repeat runs (`AGENTS.md` §3).
  - **Remaining mechanism under `--load-pause` (2026-12-07): game-frame jitter at load start.**
    - **Evidence:** `s_wave2_services_progression_ui` paused runs `V#1645` (`43.26%`) and `V#1710` (`71.77%`); control `V#1458`/`V#1584` are identical at `39.67%`.
      - Both paused runs resume at script frame `2576`.
      - `V#1710` began the load one game frame earlier (`f=2688` vs `2689`).
      - Its `GetRandomPercent` sequence is `V#1645`'s shifted by three draws (`33 11 9 | 94 72 50 …` vs `94 72 50 …`): one extra NPC AI evaluation (`Procedure`/`GetIsCurrentPackage`). The AI then takes a different branch.
    - **Conclusion:** the RNG is deterministic. The pause aligns the script to the load end but cannot align the game's own frame count, so a `±1` frame load-start jitter becomes a different world state at the same script frame.
    - **Possible fix:** make loads take a fixed number of game frames, for example holding the game's virtual clock (not just the script clock) while loading. Not attempted: time-based fades inside the span could stall. Needs a guarded experiment.
  - **Update (2026-12-07):** part of the measured noise was a comparator artifact, a pair straddling a cell change (see `H-23` Progress). With the `v6` comparator, the same solo pair differs by `3.63 pp` mean instead of `4.44 pp`. The `46.7 pp` `s_lockpick_sneak` swing is real state divergence and is unchanged.
