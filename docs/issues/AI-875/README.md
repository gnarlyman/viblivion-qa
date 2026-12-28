# {ID}: Ten minutes in the inventory in a fight: two brews with one name

**Domain:** AI Play Issue (harness skill `shed`). Not a game bug.

## What happened
`batch1_knight_090` (Urzara, build 399), Sancre Tor, two Faded Wraiths close by. At step 5512 a hit drained Strength and the character was over-encumbered. The fight opened the inventory to put weight down (`shed.put_down`) and stayed in it for steps 5513-5874, about ten minutes, with the same four steps again and again: click "Restore Fatigue", set the number, set the number, cancel. The game stands still in the menu, so no health was lost, but nothing was gained either.

## Cause
The pack held two brews called "Restore Fatigue": `FF0042E5` x87 and `FF004642` x7.

1. The chore wanted to drop some of the 87 and looked for the row by name only. It got the row with 7.
2. The number could not be set (more than 7), so the menu was cancelled.
3. The chore tried again once for each potion wanted, with nothing to end it when a try brought nothing: 154 quantity steps in a row when first counted, about 86 rounds in all.

A second gap of the same kind: the quantity slider stopped after 64 taps, so dropping 5 of 87 would have failed even in the right row.

Selling has told such stacks apart since `nat_01_zy`; dropping had not learned it.

## Fix (PR #149)
- The row is found by the size of the stack too.
- Two clicks in a row that let nothing fall end the attempt.
- The number asked for is what is still to go, never more than the menu offers.
- The slider is moved as long as it comes nearer.

## How often
First occurrence in 96 `batch1_*` sessions (`_060` to `_096`): never more than 4 quantity steps in a row before.

## Checks
Tests in `tests/test_play_shed.py`, four of which fail without the fix. Live check pending.
