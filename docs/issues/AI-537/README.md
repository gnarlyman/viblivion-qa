# AI-537: Waiting for a plan ended the session

**AI Play / rt-play planning** · fixed in code and tests

With nothing worth doing, an `rt-play` character stands by for a second at a time until Sonnet's plan is there. The rule against doing the
same thing over and over counted those seconds, and `rt_shara_04` ended as stalled while the plan was being written.

Fixed: a second of standing by for a plan does not count. With no plan on its way the rule is as before.

Test: `test_waiting_for_a_plan_is_not_a_stall`.
