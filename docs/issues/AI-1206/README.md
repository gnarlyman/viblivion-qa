# Nobody uses the cage at the start of the Tournament of Ten Bloods

| Field | Value |
| --- | --- |
| **Domain** | Harness / AI play, walking |
| **Seen** | `batch1_good_221` (t442-453) and `batch1_good_222` (t0-12), both ended "stalled"; `batch1_knight_220` lost a few steps |

## What happened

- Whoever goes into Boethia's realm stands in a Brood Cage (`0009AE2C`). Its script opens it when the player uses it, and asks for nothing.
- Elara's walks pushed at the bars and ended "stuck", with the cage under the crosshair. The steps in between were short waits. Nothing said that it opens to the hand.

## Fix

- The catalog of gates knows now what bars the way and opens to whoever uses it (`Levers.by_hand`): the script moves it for the player, asks for no key and no quest stage, nothing else works it, and a solid part of it moves. In the game data these are the cage and one thing of an add-on (`02010B35`).
- A walk that is held up by such a thing under the crosshair uses it once and goes on.
