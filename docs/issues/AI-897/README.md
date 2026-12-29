# {ID} — Walks out where a drawn-back bridge was: levers count as new after three days

**Domain:** AI Play Issue (navigation, `src/vibqa/play/levers.py`), not a game issue. Follow-up of AI-732.

## What was seen
`batch1_knight_102` (Urzara), turns 2677 to 2795, build 404. In the plane with The Anguish Keep and The Sorrow Keep, Urzara used the Geared Batten `0004D606`, went out of the upper door and waited 10 seconds for the bridge. There was no bridge. The fall was from 5,252 to 121: 352 health were 25.

## Cause
Urzara had been in this plane before, through another gate. In `batch1_knight_087` (turns 1557 and 1954, 24 game days earlier) both levers were used. The scripts of these levers work once and keep that (`bridgeExtend`), so the bridge between the towers was gone for good. The harness forgets what it knows of a switch after 72 hours, took both levers for new, and expected the bridge after the first one.

The game said it: "Bridges have been extended." comes only when the other lever was used too.

## Fix
- A lever of a drawn-back bridge stays used, however long ago that was. So does what is known of its bridges.
- When the game says "Bridges have been extended.", all levers of these bridges count as used.

Tests: `test_a_lever_of_a_bridge_stays_used`, `test_the_game_says_that_both_levers_were_used` (both fail without the fix).

## Open (as in AI-732)
Each of the two lower doors moves the bridges to the keep once. Whoever leaves by the second lower door later draws them back again. The harness does not know that.
