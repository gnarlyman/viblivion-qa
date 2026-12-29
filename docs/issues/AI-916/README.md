# {ID}: Runs from fights in full health, and calls an enemy unbeatable that two can beat

**Class:** AI Play Issue (harness).

`batch1_neutral_120`, turns 63 and 64: with 488 of 488 health Veyra ran 16,000 units away from the Gatekeeper and left Jayred, who had come to shoot it. On the next try (turn 71) the two killed it, with 465 health left.

## Cause
- The note said "heals 20 health a second and you deal about 14: you cannot kill it". It counted her own blows only.
- Ways to run were offered whenever the forecast was not clearly good, for instance with two enemies in reach. In 47 of 71 recorded escapes she had 60% health or more and no end in sight within 30 s.

## Fix
- With somebody fighting beside her, the note says to fight it together. If they have failed together before, the old note stays.
- Running is offered when she is below 65% health, when an enemy cannot be beaten, or when the forecast has her dead within 20 s. Against three or more a doorway is still offered as a place to fight. On the recorded escapes 33 of 71 are no longer offered.
