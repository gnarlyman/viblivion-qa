# Hierarchical objective commitment, interruption-repair-resume, and spatial/mechanism persistence in `rt-play`

- **Domain:** AI Play Issue (`rt-play` planning, commitment & spatial/mechanism architecture)
- **Status:** IN PROGRESS (3-team brainstorm)
- **Observed on:** Mograsha (`vanilla_new_knight_031`, `t=212..319`, streamed live) + fleet-wide scan across last 6 sessions × 6 careers (`1,188` plans)

## Live Incident Forensic Timeline (`vanilla_new_knight_031`)
1. `t=212..237`: Entered Chorrol's Oblivion Gate (`Allies for Bruma`); direct water approach to `Portals of Natural Disaster` returned `stuck`.
2. `t=237..255`: Entered `The Fume Vaults`; `repair` failed (`hammer_unavailable` / enemies nearby); exited, re-entered (`0001485A`), exited again.
3. `t=258..273`: Climbed satellite tower `Tsunami`, pulled `Ascension Call` (`0006C0DF`), rode `Corpse Masher` (`0006C0DA`) to the upper level (~85% of the way to `Portals of Natural Disaster -> Sigillum Sanguis -> Sigil Stone`).
4. `t=273..274`: Single step `go_to 000475F4` (upper bridge exit) failed with `lift_away` (`results.py:179`: `ActionStatus.IMPOSSIBLE, ActionCause.OUT_OF_REACH`). `RtPilot._on_quest()` (`pilot.py:2178`) immediately dropped `quest_under_way` (`Focus`).
5. `t=274..319`: `Plan #29` (`gpt-6.3-astra`) saw town chores (`practice_weapon`: Rusty Iron Dagger in Chorrol Fighters Guild Tower) in planner context, omitted `"quest"` so `Focus.strays(None, ...)` (`focus.py:28`) did not object, and abandoned the entire Oblivion Gate mid-tower. Descending hit a second `lift_away` (`t=277`), causing `Corpse Masher` elevator ping-pong (`t=269..286`), exit to Cyrodiil (`t=287`), Chorrol Fighters Guild Tower (`wrong_floor` at `t=299`), and then abandoning Chorrol's Gate for **Anvil** (`t=300..319`).

## Fleet-Wide Quantitative Pattern (`1,188` plans, 6 sessions × 6 careers)
- `261` (`22.0%`): `the last steps are under way`
- `253` (`21.3%`): `every step is done or failed`
- `245` (`20.6%`): `the decision model says the plan no longer fits` (`new_plan >= 0.45`)
- `186` (`15.7%`): `the journal has moved on`
- `98` (`8.2%`): `a step failed`
- `85` (`7.2%`) consecutive-plan goal switches; **`18` mid-quest -> non-quest town-chore abandonments** without the journal moving across all 6 careers (`vanilla_new_knight`, `batch1_knight`, `batch1_neutral`, `batch1_good`, `vanilla_new_good`, `vanilla_new_evil`).

## 5 Structural Root Causes (General Architecture — No Special-Case Hacks)
1. **No Hierarchical Commitment Stack:** Missing `Campaign/Quest Objective -> Active Expedition -> Tactical Plan -> Interruption Subgoal -> Resume`. `Focus.strays(None, ...)` (`focus.py:28`) and single-step failure drop (`pilot.py:2178`) allow silent abandonment.
2. **No Interruption Repair-and-Resume Semantics:** Local blockers (combat, lifts/switches, locked doors, low HP) or opportunistic chores (`repair` failing with `enemies_near` / `hammer_unavailable`) trigger top-level re-planning instead of solving/skipping the interruption and resuming the suspended parent plan.
3. **No Sunk-Cost / Spatial-Depth Switching Weights or Chore Context Gating:** Mid-dungeon/mid-Oblivion-plane prompts still surface town chores (`practice_weapon`, `stash`, `sell`, `level_up`), with no explicit switching-cost vs abandonment calculus (lethal capability deficit, missing external prerequisite/key/hour, exhausted distinct routes).
4. **`DecisionMind` Doubt Hysteresis & `PlannerMind` Anti-Surrender Framing:** `new_plan >= 0.45` and open-ended `"change the approach"` prompts drive premature `"unreachable this session / stalled tower"` surrender.
5. **Non-Atomic Mechanism/Elevator Handling & Missing Dungeon Sub-Area Topology Ledger:** `lifts.py` / `results.py:179` (`lift_away` treated as `IMPOSSIBLE/OUT_OF_REACH` rather than transient wait/call state), `Corpse Masher` ping-pong, and missing multi-cell interior dead-end vs unvisited upper-exit frontier memory.

## Lift, `@claude-lead` (#399, merged 2026-12-31)
- The lift was never away. Steps 10476–10568 of `vanilla_new_knight_031`: it rose with Mograsha on it 1–2 s after the report `lift_away`. Cause: `lifts.py` kept a note of where the lift should be and waited fixed times.
- What began it: "Ascension Call" was used while the lift stood beside her. By the scripts of the game that sends it away.
- Later the wrong note led her into the empty shaft (75 health).
- Now the plate's height is read from the game in every observation. Lab `lab_lift1` from node `vanilla_new_knight_031_t10010`: up and at the upper exit `000475F4` in two `travel` actions, no health lost. **Not yet seen in a live career.**

## 2026-12-31: Team 2 (claude) part complete
- #407 open ways and expedition, #413 other doors, plane searches, room rests, #415 stored catalogs keep gates, floors and crossings (AI-1113)
- #417 goals by place: `afoot.quest` takes the quest `afoot.expedition` finds for this cave or plane, so town errands wait. Deviation: nothing waits in a house in town, because the smith or bed is next door
- found live and open for Team 1: AI-1116 (expedition never ends outside its place), AI-1117 (trip to a person who asks a question)
