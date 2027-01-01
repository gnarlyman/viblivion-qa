# Things under a cage: "wrong floor", and nobody presses the block

**Kind:** AI Play Issue (harness). Found in the lab after #432, on the way to the Ancient Elven Helm of Vahtacen Lorsel (incident #422).

## What happened
With the walls of AI-1129 open, the character ran past the wraiths to the helm twice, stood a step before it, and heard `wrong_floor`. The helm stands under a cage (`0000BB04`). Nobody can raise it by hand: its script only says "This cage is raised remotely". The Push Block `0000BB09` in the wall beside it does that. The code knew neither the cage nor the block.

## How common
30 cages in the game data: this one, and 29 over Varla Stones.

## Cause and rule
The lever code knew what opens a *way*. A cage bars no way, only the hand. New question with one owner, `play/nav/cages.py` and `Levers.cages`: "is this spot under a cage, and what raises it?" All from game data: the script raises it only for somebody other than the player, the shape of the model has something to take inside, and a switch outside is linked to it. Wards round a Sigil Stone and citadel gates move in the same way but have nothing under them, so they do not count.

A walk that ends at such a spot goes to the block, uses it, and goes back. The save tells which cages are up.

## Checked
Lab `lab_lors4` (`vanilla_new_good_046_t09924`, real planner): one `travel` stepped on the plate, went through the wall, used the stair switch `0004D48F`, pressed the block; then `loot` took the helm and the journal moved on. Tests: `tests/test_play_cages.py`.
