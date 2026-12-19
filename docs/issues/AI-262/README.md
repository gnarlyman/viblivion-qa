# AI-262: AI play retries Armorer repairs on enchanted gear below Journeyman

_Formerly H-458._

- **Domain:** Harness / QA Runner & Scripts / AI play development
- **Status:** Fixed in harness (uncommitted); live check pending.

## Problem

DeepSeek's only worn gear was the enchanted Arena Light Raiment, at 95% condition. It opened
the personal Repair list (`item_selection`, text `["Repair"]`) and picked the raiment as Armorer
practice. The game answered "Only a journeyman armorer or higher may repair magic items." It
did this again in later intervals: v15ag `20261218_141511_cd5b` t53-55, and v15ah
`20261218_143218_4f15` t131-138, with saved Armorer at 16. Nothing in the list said which items
were enchanted, and the Endurance query listed the raiment under Armorer `worn_at_save`.

## Fix

- `opportunities.mark_magic_repairs` (called with `repair_choice`): when saved Armorer is
  below 50, an option whose label matches only enchanted carried gear (`training.durability`)
  gets `repairable: false` and a `why`.
- `PlaySession._unrepairable_pick` refuses a `menu_select` on such an option with that reason.
- The skill query adds `nothing_to_repair` to Armorer when only enchanted gear is worn.

Tests: `tests/test_play_lesson_reserve.py::test_enchanted_gear_is_marked_unrepairable_below_journeyman_and_the_click_refused`.
