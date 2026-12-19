# AI-266: The model cannot tell how tough a hostile is before engaging

_Formerly H-462._

- **Domain:** Harness / QA Runner & Scripts / AI play combat
- **Status:** Harness fix in place; live check pending.
- **Session:** DeepSeek v15aq `20261218_160217_8aed`, stop_reason `dead` at turn 271.

## What happened

- On the road it had killed several wolves (`hp_base` 20) for 14-30 HP each.
- Near Weatherleah, travel stopped with `hostile_near` on a Redguard Valley Ogre Groundling (base
  `00094076`, `hp_base` 60). The model attacked it. The first exchange cost 34 HP for 19% of the
  ogre, and `fight_odds` said losing.
- Two more ogres joined. It fled through the Weatherleah door (`0003F280`), but the ogres followed
  inside, so it went back out (`0002B755`) and repeated that about ten times.
- Every `heal` was refused as `unsafe` (hostiles near). `retreat` with healing gave about 7 HP per
  cast against about 9 per ogre hit. It had no healing potion and drank magicka potions instead.
  It died at turn 271.

## Cause

Nearby actors show the model only `health_pct`. A 60-health ogre at 100% looks the same as a
20-health wolf at 100%, so the model had no warning before its first swing.

## Change

- `_watch_fight` records each kind of foe killed (`beaten`: name, `hp_base`, HP it cost).
- `_compare_to_beaten` adds `tougher_than_beaten` to each living hostile with at least 1.5x the
  `hp_base` of the toughest foe beaten this session. The note gives the ratio, names the reference
  foe and its cost, and says to avoid the fight unless at full health with a way to heal.
- Test: `tests/test_play_retreat_chase.py::test_v15aq_ogre_is_marked_tougher_than_the_wolves_already_beaten`.

## Not changed

`care.risk` still refuses a plain `heal` with hostiles near. `retreat` with healing is the
in-combat route, and here the heal could not outpace the damage anyway.

## Follow-up: fight memory across restarts

DeepSeek v15aw (`20261218_174911_ece1`) restarted near Whitmond Farm, beside the same ogres, with an
empty `too_strong` and `beaten`, and died to two Ogre Groundlings at t40. Manual `press cast` heals
spent no magicka (see AI-267).

- `Progress._remember_fight` now replays parent `attack` records: a `fight_odds` verdict goes into
  `too_strong`, a `killed` result into `beaten`. `PlaySession` shares both dicts, as it already
  does for `failed_targets`.
- A living hostile whose kind is in `too_strong` gets `beat_you_before` (what it cost, and to keep
  distance and leave).
- Tests: `test_parents_fight_verdicts_and_kills_carry_into_a_continued_session` and
  `test_a_hostile_of_a_kind_that_beat_you_is_marked_even_without_kills`.

## Follow-up: per-model fight memory (death memory)

Haiku v17ad (`20261218_182127_17c1`) heeded `beat_you_before` for 87 turns, but still died at
Weatherleah (t97). Each restart from a node before the first ogre loss walked back in knowing
nothing, because parent replay only covers that node's own lineage.

- `PlaySession._save_fight_memory` writes every new `too_strong` verdict to
  `<sessions_root>/fight_memory.json`, keyed `driver/model`, with the character level and session.
- `_load_fight_memory` (after the node load) seeds `too_strong` from that driver and model's own
  entries only. Like a player reloading after a death, they don't share with the other model. An
  entry stops applying `FIGHT_MEMORY_LEVELS` (3) levels after the fight.
- Backfilled from past session records (`fight_odds` attack results).
- Test: `test_fight_memory_seeds_same_model_only`.

### Live check v17ae: memory loaded, death anyway; place warnings added

Haiku v17ae (`20261218_184113_6555`, from `20261218_175900_0106_t00203`) loaded the ogre memory.
The first ogre it saw, 380 away at t3, carried `beat_you_before`. But its own saved note said
"Legacy Lost job at Weatherleah", so it had already surveyed and travelled there. It then went back
and forth through the farmhouse door with ogres on both sides, and died at t72.

- Memory entries now keep `cells`: where the losing fight happened, plus each cell where that kind
  is later seen (`_note_danger_cell`, at most 8).
- `_flag_dangerous_places` adds `danger` to survey rows in those cells. The warning comes before
  the trip, not when the ogres are already 380 away.
- Cells were backfilled from past sightings. The Timber Wolf's cells were cleared: wolves roam
  every road.
- Test: `test_survey_rows_into_a_place_that_beat_you_are_flagged`. Restarted as DeepSeek v15bb
  `20261218_185342_52e7` and Haiku v17af `20261218_185342_cbf2`.
