# AI-541: She went in and out of a shop for a plan that was already carried out

**AI Play / `rt-play`** · fixed in code and tests

`rt_shara_06`, 297 s to 344 s: Shara stood in Borba's shop and had sold what Borba buys. The plan's next steps were "travel to Borba's"
and "sell". She talked to Borba again (nothing new), went out, came back in, and did that three times. Decision 2 was 41 to 48 percent
sure each time, so the rule for doubt (35 percent) did not call Sonnet.

Fixed (`rt_play/pilot.py`, `play/market.py`):

- "Travel to X" is done when she is in X.
- "Sell" is done when nothing is left to sell. Otherwise, out in the shop, it means a talk with somebody near who buys such things now
  and has not refused them (`market.takers`).
- A talk that brought nothing new is settled after one time.
- A door used twice lately leaves the list for a while. The plan and the quests can still lead through it.
- "Gather" indoors walks out first and gathers there. The step was judged by its first end, "the ground is outside".

Tests: `test_a_step_with_nothing_left_to_do_is_closed`, `test_a_door_used_back_and_forth_leaves_the_list`,
`test_a_talk_with_nothing_new_is_not_offered_again`, `test_who_near_her_buys_what_she_has_to_sell`.
