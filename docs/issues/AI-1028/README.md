**Class:** AI play issue (harness), walking. Incident 174, `batch1_neutral_189`, Shivering Isles, build 408.

## What happened
Seven walks to a Baliwog ended `fell` (model turns 446, 462, 481, 586, 607, 609, 610), each at 16 to 30 of 519 health at most. Turns 481 and 586 fell down the same hillside at (26640, 66900).

## Cause
1. Veyra was on the game's own trails all the time. They lead down there at a slope of 0.75 to 0.94. At a run (450 units a second) she takes off, flies for 1.2 to 1.4 seconds and lands hard. In 1,134 recorded flights from walks, those of up to 1.1 seconds did no harm.
2. A fall was remembered under the cell in which that leg of the walk began. Outdoors the next walk begins in another cell, so the note was never read.

## Fix
- `Walker._lets_go`: half a second in the air over a steep path, she lets go of the keys until she stands. In the records she drops straight down then.
- Falls are remembered for the whole land outdoors (`nav.memory.fall_place`), and a trip that goes on after a harmless one forgets only its own.
