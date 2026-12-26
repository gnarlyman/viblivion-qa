# AI-529: 75 decisions for turning pages of a pack that is too heavy

**AI Play / Inventory** · fixed, checked in the game

In `rt_shara_01` she took a ring that weighs 150 and could not walk. Then the decision model turned the pages of the pack for the rest of the
session, and dropped good things one by one. This is [AI-520](../AI-520/README.md) with a faster model.

Fixed: `drop` without an option drops the spare things that are worth least until she can walk again (`shed.lighten`). It is the first move
when she carries too much. In `rt_shara_02` it took one decision and 6 seconds.

Tests: `tests/test_play_shed.py`, `test_over_the_carry_limit_the_first_move_is_to_drop_the_least_in_one_action`.
