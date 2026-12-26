# AI-543: Plans that no longer fitted the hour, the journey or the journal

**AI Play / `rt-play`** · fixed in code and tests

Found in `rt_shara_06`:

| What happened | Cost | Fix |
| --- | --- | --- |
| "Wait until six" was written at three at night and carried out at nine: she waited 21 hours. Once more at half past six. | two game days | An hour that began less than four hours ago is not waited for (`RtPilot._just_past`). |
| `travelled` (the map took her there) counted as a failed step. | a new plan after each journey | `fast_travel` is done then. `travel` goes on from where the map put her. |
| The journal had moved on, but the rest of six seconds between two plans held Sonnet back. She walked to Glarthir's locked house in the meantime. | 25 s | News in the journal brings a plan at once, unless the last call failed. |
| Sonnet is asked during the last step. A step left open earlier in the plan kept that from happening. | 13 s of standing by | The last open step counts. |
| At the start of the Skingrad Recommendation she waited three times to see whether somebody comes. That rule is for a game that stands still while she thinks. | 52 s | Once, when the game runs on (`onward._linger`). |
| Chests and sacks she had searched were offered one by one, and each said "already searched". | 3 decisions | They are not on the list (`loot.emptied`). |
| Brewing ran at the pace of the game, 58 frames a second, other menus at 190. | about 40 s | Brewing is one of the fast menus (`session.PAGES`). |

Tests: `test_an_hour_that_has_just_begun_is_not_waited_for`, `test_the_map_took_her_there`, `test_news_in_the_journal_brings_a_plan_at_once`,
`test_the_next_plan_is_made_during_the_last_step`, `test_what_she_has_searched_is_not_offered`.
