# ~~G-70: "Autosaving..." After Map Fast Travel Shows on Retail Only~~

| Field | Value |
|---|---|
| **ID** | `G-70` |
| **Domain** | Game Issue (candidate, unverified) / UI / HUD or SaveLoad |
| **Category / Title** | "Autosaving..." After Map Fast Travel Shows on Retail Only |
| **Status** | ~~**NON-ISSUE (game) → Harness H-108**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_wave3_persuasion_alchemy_crafting` f10203 / f10343: Retail shows "Autosaving..." after the fast travel in both captures (`R#3440` / `R#3451`); viblivion never shows it. The sandbox INI has `bSaveOnTravel=1`, and `FastTravel` calls `Autosave()` (`PlayerCharacter.cpp:7801`). Unknown whether viblivion skips the autosave or only its HUD message (check for an autosave file in the viblivion run's save folder). **Resolved (2026-12-08, worker aca0):** both engines write `autosave.ess` in Weye (game days 1.5934) before the travel (`R#3490` / `V#3491`, `--keep-sandbox`). On viblivion the notice lasts as long as on Retail: `s_g70_fast_travel_autosave_probe` `R#3539` vs `V#3542`, 11 shots every 15 frames each (viblivion f2264–f2414, Retail f2354–f2504; strip `scratchpad\g70_strip2.png`). The scripted shot misses it because the fast-travel load is not paused on viblivion (H-108). Confirmed after the H-108 fix (`V#3548`, `V#3549`).
