# AI-7 Go Fish: Sonnet ran out of places to look once the only quest marker was on an already-looted fish

_Formerly H-196._

**Domain:** Harness / QA Runner (AI play senses and prompt). No `Oblivion64.exe` defect. **Status:** fixed (wider sight for live creatures, below).

## What happened

`S6_full_r3` (Sonnet 5.5, build 135, `weye_fish.ess`, the walker after AI-5) was one of 5 Sonnet Go Fish runs on the final walker; the other 4 passed (`S5_full_r1`, `S6_full_r1`, `r2`, `r4`).
- It collected 5 scales by turn 170.
- The compass then showed one marker (marker 0). Each time, `go_to {marker: 0}` ended `already_here` at a spawn point whose fish (`FF000901`) it had killed and looted at turns 167–170.
- For the next turns it alternated `look`, `move` and `go_to {marker: 0}`, and no live fish came within the 2000-unit `nearby` range.

The senses were correct: the dead fish near the marker were the ones it had looted (`FF0008FF`, then `FF000901`). Pathing was not involved: no `stuck` walks after turn 46.

## Why (confirmed from the raw observations)

- **SQ09 marks one spawn point at a time.** The stage goes up by 5 per scale (10 + 5 × scales). Each stage's script disables target N and enables target N+2, and each marker's condition is `GetStage SQ09 == <stage>`. A fish is spawned at each enabled target, for example `FF000901` at `SQ09RumareSlaughterfish` ref `0000A0CB` at (-1884, 76161).
- **Run 3 killed the next spawn point's fish early.** It killed and looted `FF000901`, the fish at `A0CB`, at turns 164–170, while the quest still marked `A0C7` (stage 30). That loot was the 5th scale, which set stage 35, and stage 35 marks `A0CB`, whose fish was already dead. The marker stayed on a looted corpse for the rest of the run.
  - In `S6_full_r2` the same fish was alive, 14 units from the `A0CB` marker, when stage 35 came.
- **The rest of the fish were out of sight.** The model's `nearby` stops at 2000 units, and the next live fish the shim saw (`FF000801`) was 3,900 units from the player. Sonnet's search was 3 s moves with small turns, circling the same stretch of water.

## Fix tried: prompt (`driver_v3.txt`)

The prompt now says:
- A marker can be spent: it may point at a creature you already killed.
- How to tell: `already_here` with only searched corpses nearby.
- What to do: search new ground in long legs on one heading, turning 90° or more between legs, and record the headings searched in the note.

This is generic text, with nothing specific to Go Fish. The exact situation can't be set up on demand, because it needs the next spawn's fish killed early, so the check is the pass rate over 5 new runs (`S7_full_r1..r5`).

**Result: 2/5.** The prompt worked as written: the model noted "Marker 0 spent" and swept in long legs. All 3 failures were the trap (`FF000901` killed at stage 30), and the live fish was out of sight in another direction. `S7_full_r2` and `r3` ran to 300 turns. `S7_full_r4` was stopped at 292.

## Fix: wider sight for live creatures (`protocol.nearby_of`)

The fix doesn't use the quest marker. Following the design rule that the model works from the real target, never the marker, the model now sees further:
- **Live creatures:** `nearby` lists them out to 4000 units (`NEARBY_HOSTILE_RADIUS`, which is the shim's own `kNearbyRadius`).
- **People:** listed that far only once hostile.
- **Everything else:** still within 2000.

The shim's `hostile` flag is 0 for a creature that isn't yet aware of the player; every far fish in `S7_full_r3` had 0. That's why the far rule covers any live creature.

The crosshair `target` now also carries `dead` for an actor, so every actor the model is shown says whether it is alive. The prompt says how far `nearby` reaches.

| Batch | Change | Passed | Turns (each) |
|---|---|---|---|
| S6 (`r1..r4`) | none | 3/4 | 176, 150, 201; r3 trapped |
| S7 (`r1..r5`) | search prompt | 2/5 | 147, 161; r2, r3 and r4 trapped |
| S8 (`r1..r5`) | + wider sight | **5/5** | 124, 115, 121, 156, 256 |
| S9 (`r1`) | + `dead` on the target | 1/1 | 143 |

`S8_full_r5` fell into the trap, with stage 35 marking a dead fish from turn 189, and still passed. Six markers in a row pointed at corpses, and each time it saw the next live fish 3,500–3,900 units off and went for it. That run took 256 turns against 115–156 for the rest.

Tests (`tests/test_play_senses.py`):
- `test_nearby_lists_live_creatures_farther_out`. Control, the 2000 radius: fails.
- `test_target_says_whether_an_actor_is_alive`.

Remaining limit: one gap between spawn points (targets 9 to 10) is 7,473 units, beyond what the shim reports. A trap that cascades that far would still need a search.

## Evidence

`E:\ViblivionQA\ai_sessions\S6_full_r3`: `turns.jsonl` turns 167–171 are the kill and loot of `FF000901`. From turn 171 on, `go_to {marker: 0}` ends `already_here`. The run still had 5 scales at turn 277, and I stopped it at turn 278 (`vibqa play stop`): verdict `failed`, $4.22, 1557 s. No game processes were left and the sandbox was removed.
