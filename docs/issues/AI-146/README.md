# AI-146 · Guide reminders obscured earlier journal evidence

_Formerly H-340._

**Harness / QA Runner · fixed locally** in `play/quest_log.py`, `session.py` and the job reference. The journal query already supported history, but guide reminders showed only the latest entry. `L5_terra_47` tried to inspect a painting before finishing the interviews. Its recovery `20261216_064322_719d` returned to the tower. [Reaching the target](../AI-141/README.md) alone was insufficient.

The saved journal at `L5_terra_47_t03469` includes stage/item pairs 30/13, 22/12 and 20/5 for Orgnolf, Laythe and Chanel. Prior to this change the reminder showed only Orgnolf. It now also supplies the earlier evidence from the correct quest. This feature uses zero-based saved item ordinals, verifies each stage and bounds excerpts independently of the number of quests. The full history remains searchable. No new progress trigger.

For the separate guidance, quest `0003151E` in the QA master has five alternative witness entries each at stages 20, 22, 30, 32 and 35. The fifth explicitly directs the player to concentrate on physical clues. Quest `00023E85` has a distinct reunion entry at 25 before its closing entry. This sequencing belongs in `walkthroughs/jobs.json`. Tests in `test_play_new_game.py` and `test_play_quest_log.py` cover duplicates, mismatched ordinals, stale entries, ambiguous titles, unrelated quests, truncation and ordering.
