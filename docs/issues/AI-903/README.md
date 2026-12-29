# {ID}: The gate of Fort Grief is not on the list of gates, so its handle is found late

**Domain:** AI Play Issue (harness). Not a game bug. Noticed by the user on `batch1_neutral_115` (Veyra).

## What happened
- 20:47:46: the walk to The Hunter's Run began. It ended `stuck` at the shut gate `000CD4B9` at 20:48:33.
- A second walk was refused as the same blocked way, a step back to the path followed, and a walk to Aleron Loche behind the same gate got stuck again (20:48:52).
- The planner then named the Turn Handle `000CD4AF`, 435 units from the gate. Used at 20:49:10: "You have activated the gate to Fort Grief."

## Cause
`levers.load` knows which switch opens which gate, but only when the gate has a name, or the path data marks the points it closes. This gate has neither: no `FULL`, and its script (`MS08FGGateScript`) does not call `enableLinkedPathPoints`. To the route planner the way was open.

A search of the master file finds one other outdoor gate that says "opened elsewhere", has a switch above it and is not listed: `0009C294`, a War Gate.

## Idea
In `_walls`, also take outdoor gates that a named switch activates through its parent. Or, for every place: when a walk gets stuck with something under the crosshair that a switch works, offer that switch first.
