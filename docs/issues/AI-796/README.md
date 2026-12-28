# AI-796: Stood at the altar with the staff in the pack, and could not put it down

**Type:** AI Play / Quests. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), played. Found on 2026-12-27 in `batch1_knight_020` and `_021`, quest "Whom Gods Annoy" (`MS43`, stage 60).

**Seen:** four Everscamps follow whoever carries the Staff of the Everscamp (`0004F790`), until it lies at the altar in Darkfathom Cave. The planner wrote "drop the staff at the altar" for hours. Urzara went into the cave and out again, and to a door into the Shivering Isles that failed seven times.

**Causes:**
1. No step could put one named thing down. `drop` only made the pack lighter.
2. Standing at the altar once counted as having been there. From then on nothing led back to it. A search for "Sheogorath" found the Strange Door in Niben Bay instead.
3. The journal lookup said "not in your pack: Staff" while the staff was in the pack, because some other thing is just called "Staff".

**Fix, for every character:**
- `drop` takes the name of a thing.
- Places where a quest waits for a thing to leave the pack are read from the quest scripts (`GetDistance` and `GetItemCount == 0` over one `SetStage`). The game has one. The quest leads there as long as the thing is carried, and the thing is put down on arrival without asking a model.
- One plain word in the journal counts for a carried thing whose name contains it.
- What was put down on purpose is not picked up again in that room. `brew_lab_2` went for the staff right away, and the game refused.

**Played:** `brew_lab_2` (from `batch1_knight_021_t02910`): staff put down at the altar, stage 70, the scamps stay behind. That run had the `drop` step. Being led back there and dropping it without a model are newer and only checked in tests.

**Code:** `shed.py` (`lay_down`), `quest_spots.py` (`leaves`, `to_leave`), `onward.py` (`_leave_it`), `errands.py` (`in_the_pack`), `loot.py` (`laid_down`), `session.py`, `v3.py`, `rt_play/minds.py`, `rt_play/pilot.py`. **Tests:** `test_play_shed.py`, `test_play_quest_spots.py`, `test_play_errands.py`.

## Seen again 2026-12-27, by name only (`batch1_neutral_041`, incident #1)
`survey "Shrine to Sheogorath"` in Darkfathom Cave found Sheogorath's Palace in the Shivering Isles and the Daedric shrine 69,000 units away, but not the altar in the cave she stood in. Twice she walked out of the cave for it (turns 120 and 126). The title of the quest led to the right spot (turn 128 on), and the quest was finished later. So the quest's own way works. What is left is the search by the name the journal uses. Low.
