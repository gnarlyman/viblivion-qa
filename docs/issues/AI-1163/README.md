# Basis-gated quest resting, stale focus clear, and fresh-leads-first steering in `rt-play`

**Domain:** AI Play Issue (`viblivion-qa`)

## Summary
In `batch1_neutral_214` (`900` decisions, `140` `plans.jsonl` rows, `0` quests advanced), the planner rotated ~20 times between blocked side quests (*Taxonomy of Obsession*, *Information Gathering*, *Restoration Training*, *The Antipodean Hammer*, *Understanding Madness*, *The Museum of Oddities*, *Canvas the Castle*) and re-picked each one later with nothing changed in between.

Additionally, `plan_state.jsonl` retained stale `focus` values when a plan switched to an unstarted lead or non-quest chore (`t=3359`, `t=17375`, `t=24104`, `t=26297`), allowing `_sync_expedition` to acquire an expedition under the wrong quest.

## Root Cause
1. `Focus`/`Expedition` guarded *leaving* an active quest, and `quest_spots.silent` only rested a quest after `160` decisions on it, but nothing in `rt_play` remembered *why* a quest was put aside or prevented re-picking it before its blocking basis changed (item/gold, hour, disposition/speech/charm, level/weapon/heal, key/lockpick/security, or journal move).
2. `_leads_on()` did not exclude rested quests or `quest_news.stuck(s, title)`.
3. `_strays()` kept stale `self.focus` when an accepted plan resolved to `None` (unstarted lead or chore).
4. Unstarted leads that failed to start when tried were not rested on switch, and `fresh_leads_first` did not filter out prerequisite-gated leads (`After <Quest>, ...`).

## Plan
- Add `RestedQuest`, basis snapshots, deterministic wake predicates, `fresh_lead_cards`, deadlock-free `active_rested_quests`, and optional `rested_quests` lineage persistence in `src/vibqa/rt_play/commitment.py`.
- Wire `quests_on_hold` / `fresh_leads_first`, `rested_quest_refused`, stale `focus` clearing, `_lead_attempt` tracking, and `plan_state.jsonl` save/restore in `src/vibqa/rt_play/pilot.py` and `src/vibqa/rt_play/minds.py`.
- Add 6 regression tests in `tests/test_rt_play_commitment.py` modeling the `batch1_neutral_214` failure modes.
