**Classification:** AI Play Issue (`rt_play` commitment, Team 1).

**Seen:** `vanilla_new_knight_036`, raw incident #408. Seven planner reports from turn 499 to 621: the expedition lists doors of Castle Skingrad as untried ways while the character stands in Kvatch.

**What the record shows** (`situation/commitment.jsonl`, `situation/suspected_issues.jsonl`)
- The expedition of "Allies for Bruma" stayed on Castle Skingrad after Skingrad had pledged its aid and the character had gone on to Kvatch.
- At turn 665 it was on "Fighters Guild" (phase `dungeon`), still with the milestone "I closed the Oblivion Gate outside of Bravil. I should speak to the Count about sending".

**Likely cause (not proven):** the expedition is tied to the quest title. This quest has several places at once, so finishing one of them does not end the expedition.

**Harm:** the planner is told of doors in another county. It noticed that itself and reported it; no wrong walk because of it has been shown.

**Open:** cause to be confirmed and fixed in `rt_play/commitment.py` / `pilot.py`.

**Confirmed root cause & fix (`PR #430`, `efc17129`):**
- On branching/multi-target quests (*Allies for Bruma*, `MQ11`), `vision.where_it_goes_on` returned `[]`, so `afoot.goes_on_in` returned `None`. Castle Skingrad stayed open after Hassildor pledged (stage 23), unrelated town buildings (Chorrol Fighters Guild `000235DE`) falsely acquired the quest expedition on chore plans, pre-`#419` `region_cells` retained foreign cells across counties (`0004D600..000235DE`), and `milestone` stayed on highest-stage Bravil text (stage 43).
- `src/vibqa/rt_play/commitment.py`: added `quest_goes_on_in_site` (evaluating `QSTA` targets via `quest_targets`/`whereabouts`), `sanitize_expedition_region`, and `expedition_milestone` (preferring `quest_targets.how` `"It points at ..."` for branching quests).
- `src/vibqa/rt_play/pilot.py`: continuously closes non-Oblivion expeditions with `reason="site_done"` when local targets settle and `reason="invalid_site"` when `world.site(root_cell)` is empty, prunes foreign `region_cells`, guards `_expedition_here` candidates against `quest_goes_on_in_site is False` and unrelated `CHORE_GOALS` city interiors, and passes `exp.quest` to `_open_ways`.
- Verified: 4 new regression tests in `tests/test_rt_play_commitment.py`, targeted `345 passed`, `test_play_architecture_guard.py` + `test_rt_play_commitment.py` `51 passed` on `main`, Ruff clean, `replay-gate` `32/32 + 4/4`, `_CHECKED_BY` overlap `0`, full 370-file suite `8,694 passed, 6 skipped, 0 errors` (2 contention-sensitive tests passed `20/20` standalone).
