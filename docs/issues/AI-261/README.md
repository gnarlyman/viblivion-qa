# AI-261: Paid lessons only above a 3000 gold reserve; train in the world first

_Formerly H-457._

- **Domain:** Harness / QA Runner & Scripts / AI play development
- **Status:** Fixed in harness (uncommitted); live check pending.
- **Follows:** [AI-260](../AI-260/README.md) (free practice leads).

## Problem

AI-260 placed free practice next to every lesson lead. The lesson still looked like the goal.
DeepSeek v15ae (`20261218_133237_27b1`) chose to practice on Legacy Lost at t157. By t304 it was
back hopping between Fighters Guild halls to raise gold for a lesson. Leads like
`funding_gap.additional_gold_needed` turned a lesson into a fundraising target.

User decision (2026-12-18): the agents should see training in the world as the better option.
Paid lessons are for a character with a large amount of gold, and a few thousand gold should
always stay in reserve.

## Fix

`opportunities.LESSON_GOLD_RESERVE = 3000`. `lesson_ok(session, gold, price)` is true only
when `gold - price >= reserve`. An unknown purse never qualifies.

| Place | Below the reserve |
| --- | --- |
| `opportunities query lessons` / `lesson_budget` | `lessons: []`, `keep_in_reserve` and `free_practice` for up to three skills. It sets no `funding_gap` or gold target. The check says not to save up or hunt for gold. |
| `local_training` (nearby trainer) | No lesson lead. |
| Skill query options | `lessons_held_back` and `practice_free`. |
| Focus comparison lesson leads | Not listed. |
| Survey `known_lesson_prices` | "Not a lesson for now", practice by use. |
| `go_to` a trainer with a known price | Refused once, with `free_practice` (repeat to go anyway). |
| Open trainer menu | `free_practice` with `lesson_allowed: false`. |
| `menu_select` Training in a trainer menu | **Refused** (`_lesson_below_reserve`), with `free_practice`. |

`lesson_gold_reserve` on the session overrides the reserve. The older affordability tests set it
to 0. The driver prompt now says: train in the world first, always keep 3000 gold in reserve,
and never save up for a lesson or hunt for gold to afford one.

Tests: `tests/test_play_lesson_reserve.py`.

## Live check

1. DeepSeek v15ag (`20261218_141511_cd5b`) t195: the Endurance query showed `lessons_held_back`
   and `practice_free` for Block, Armorer and Heavy Armor. The same reply also showed past
   `paid lessons` (Block: 3 ranks in 3 saves) beside `guarding in combat` (2 in 6), which made
   the held-back lesson look like the better deal. Below the reserve, paid-lesson history is now
   left out of skill options and of the focus comparison's `prior_minor_work`.
2. Haiku v17j (`20261218_141511_ecf3`) t98-109 practiced Destruction by casting Flare at the
   Chorrol wall outside town, with no one in the line of fire. It spent no gold.

3. Haiku v17l (`20261218_144446_d317`) reached saved level 5 at t223 (`stop_reason: complete`)
   with no lessons: no trainer menu opened. It used Restoration casting and hour waits.
4. DeepSeek v15ai (`20261218_144446_6d71`) t79-90 circled the Chorrol guild hall looking for
   "safe" Endurance work. The Endurance query said how Block and Heavy Armor rise, but named no
   place. Its journal (Unfinished Business) already pointed to Fallen Rock Cave, a quest that is
   not in the job reference. `field_leads` now adds `field_practice` to skill and attribute
   queries, and to the below-reserve lessons answer, when combat skills have lessons held back.
   It lists held reference jobs, journal quests whose latest entry names a cave, fort, mine,
   ruin and similar, and the nearest mapped site from `outings`.

5. Root cause of the town loops: the `field_training` goal rules (`session.driver_rules`) said
   "Do not enter a cave, ruin, fort or enemy-held dungeon for practice. Prefer low-risk town
   work, training, gathering and alchemy". DeepSeek v15am (`20261218_152802_cf74`) quoted it as
   "without paid lessons or dungeon grinding" and went guild-hunting in Anvil instead of taking its
   held cave job. The rules now say to train in the field, not with paid lessons: walk the roads,
   fight what attacks you, and take held jobs outside town. Lessons wait for the 3000 gold reserve.
   Enter a cave, mine, ruin or fort when a held job sends you there and you carry a healing potion,
   and leave if the first fight goes badly (`tests/test_play_v3.py`).

Still pending: Look for no lesson purchases below 3000 gold left, no gold hunting aimed at a lesson,
and jobs or travel chosen for practice instead.
