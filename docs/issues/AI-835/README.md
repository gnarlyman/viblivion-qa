**Class:** AI Play Issue. **Status:** fix written, tests under way, not yet live.

## Seen
`batch1_knight_055` (Urzara, build 397, Castle Bruma Dungeon), 2026-12-27, turns 287-309:

1. The way to Jorundr ends at a locked gate. The plan: ask the jailor; next step "fast travel Chorrol. If lawful access fails ...".
2. Turn 288: "Visit a prisoner" -> "What a bother. Don't be too long about it. I gotta stay with you ...". That is a yes.
3. The talk brought news, so a new plan was ordered at turn 289 ("the journal has moved on"). In the same turn the old plan's next step, meant for a refusal, was carried out.
4. The jailor's recorded positions show him at the gate about ten seconds later, and then going through it. She was on the stairs.
5. The new plan came after 10.8 s, in Chorrol: "The jailor granted permission. Let him unlock the gate, then ask Jorundr." She travelled back, the gate was locked again, and the quest was dropped for the time being.

AI-436 (wait for somebody on the way to a locked door) did not apply: it looks when a walk ends at the door, and she had been there before she asked.

## How often
All recorded sessions with a planner (7,682 plans): 90 fast travels were made while a new plan was being written. 13 of them belong to a plan that was ordered because this last step had begun, which is right. Of the other 77, the new plan began with something else than this trip in 41 (after news from the journal: 13 of 30). Some of those are harmless (brew first), others were trips in the wrong direction. Median time to write a plan: 9.9 s.

## Fix
`RtPilot._too_soon` (`src/vibqa/rt_play/pilot.py`): no fast travel while a new plan is being written. She stands by until it is there, for at most the patience that already applies (12 to 20 s), not with enemies near, and not when the plan was ordered because this trip had begun. Applies to the obvious next step and to a step that the decision model picks.

Test: `test_she_does_not_leave_town_while_the_plan_is_rewritten`.
