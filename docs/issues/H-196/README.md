# H-196 Go Fish: Sonnet ran out of places to look once the only quest marker was on an already-looted fish

**Domain:** Harness / QA Runner (AI play senses and prompt). No `Oblivion64.exe` defect. **Status:** open.

## What happened

`S6_full_r3` (Sonnet 5.5, build 135, `weye_fish.ess`, the walker after H-194) was one of 5 Sonnet Go Fish runs on the final walker; the other 4 passed (`S5_full_r1`, `S6_full_r1`, `r2`, `r4`).
- It collected 5 scales by turn 170.
- The compass then showed one marker (marker 0). Each time, `go_to {marker: 0}` ended `already_here` at a spawn point whose fish (`FF000901`) it had killed and looted at turns 167–170.
- For the next turns it alternated `look`, `move` and `go_to {marker: 0}`, and no live fish came within the 2000-unit `nearby` range.

The senses were correct: the dead fish near the marker were the ones it had looted (`FF0008FF`, then `FF000901`). Pathing was not involved: no `stuck` walks after turn 46.

## Why (likely)

- The quest marks the spawn targets (`SQ09SlaughterfishTarget01..12`, spec F5), not the fish. A fish that swam off is not marked, and the marker that is shown may be a spent spawn point.
- The model has no memory of where it has searched. Its sweeps (3 s forward, then turn) circled the same stretch of the lake.

## Options (not built)

1. **Searched places.** List the areas already swept in the observation, as the player would remember them, so the model can head for water it hasn't seen.
2. **Prompt.** Say that a marker you are standing on with no live fish nearby is spent, and to search open water away from it.
3. **Searched corpses.** Mark the dead creatures the player has looted (harness memory of its own `Take All`), so "already looted" is a fact rather than the model's guess.

## Evidence

`E:\ViblivionQA\ai_sessions\S6_full_r3`: `turns.jsonl` turns 167–171 are the kill and loot of `FF000901`. From turn 171 on, `go_to {marker: 0}` ends `already_here`. The run still had 5 scales at turn 277, and I stopped it at turn 278 (`vibqa play stop`): verdict `failed`, $4.22, 1557 s. No game processes were left and the sandbox was removed.
