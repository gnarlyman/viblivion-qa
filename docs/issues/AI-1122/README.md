# A thing of the plan that is out of sight is never gone to, and the session stalls

**Class:** AI play (harness), `rt_play/pilot.py`. `batch1_knight_207`, stalled 2026-12-31 16:12.

## What happens
Urzara needed one more Flawless Pearl. The plan was `go_to 000A7ACE` (the last clam bed, seen 1,700 units away at
turns 758-761), then `loot 000A7ACE`. `rejoin_path` pulled Urzara 1,100 units off (turns 764, 765), and the clams
were no longer among the rows. From then on only `cast Buoyancy` and "there is nothing you can do right now" were
offered (turns 766-775, seven waits), until the session counted as stalled. The new plan of turn 774 had the same two steps
and changed nothing.

## Cause
`P.validate_reply` allows a `ref` only when it is in `nearby_refs`. A step that is not allowed is passed over
without a word: it does not fail, and the planner never hears of it. For people `_elsewhere` turns such a step into
`travel` (AI-545), for things it does not.

`World.search("000A7ACE", â€¦)` finds the clams by their number, so `travel` with that query works.

## Fix wanted
1. `_elsewhere` / `_moves`: a `go_to` whose `ref` is not at hand becomes `travel` with the number as the query.
2. A step that cannot be offered at all fails with the reason, so that the planner hears of it.

## Same end
`batch1_knight_203` also stalled in the water after `rejoin_path`, with six such waits (turns 261-269). Its plan
is not checked yet.
