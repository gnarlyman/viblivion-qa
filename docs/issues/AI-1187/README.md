# A trap door sunk in the floor is never under the crosshair from 88 units

**Class:** AI play (harness). **Seen:** `batch1_good_216` and `217` (Elara, Northwest Watch Barracks `00051050`), incident #584. 216 ended "stalled".

## What happened
`go_to 000511D9` (Trap Door) ended `arrived_no_target` again and again (the count of failed tries went up to 8), and "on to Itius Hayn" and "exits" with it. Each time Elara stood at (-4, 796), 88 units away, looked straight at the lid, and the game reported the tower floor `000511D8` (`ICTowerBottom02`).

## Cause
This trap door lies a little in the stones. In over 300 recorded moments from 88 units it was never hit, nor in the 12 from on top. It was hit from two spots, 50 and 68 units away, with the view on its near half. Other trap doors of the same model were hit from 100. `go_to` stops at 110 units and had no second try for doors.

## Fix
`skills._up_to_hatch`: when a door that lies in the floor was not seen, she steps to 60 units from its middle (up to it, or off it) and looks once more.
From there the fine search (`_comb`) covers the lid in rows too: a look 6 degrees flatter decided between a miss and a hit.

## Checked
Labs `lab_hat1`-`3` (build 407, real time) from Elara's saves: with the final code 4 of 4 tries ended at the door, from north-east, south-west and on top of it; one of them only by the new step, after a complete miss. Before the fine search was added 6 of 7 did; the seventh stood 43 units to the south-west.
