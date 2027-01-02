# The answers to an arrest say nothing about what they cost

**Domain:** Harness / AI play (dialogue options). Not a game bug.

## Seen
`vanilla_new_evil_122`, step 699: caught in the Lords Manor of Castle Bruma with a fine of **40 gold**. Of "Go to Jail",
"Resist Arrest" and "Pay Gold" the decision model took "Resist Arrest" (55 %). The Countess, her bodyguard and four guards
killed Veyrala at step 709. Over the last 160 sessions: five times "Resist Arrest", in three sessions (`vanilla_new_evil_068`,
`071`, `122`), and all three ended dead. A death for a bad reason.

## Cause
The menu shows three bare labels. The only note on them was that "Resist Arrest" can lower the guard's disposition by 10.

## Fix
New `play/arrest.py` says on each answer what it costs: the fine and the purse, that stolen goods are taken, that skills can
drop in jail, and that every guard fights to the death. The choice stays with the character.

## Measured
The real decision model on a short form of this scene: "Resist Arrest" 26 % -> 13 %, "Pay Gold" 58 % -> 77 %.
For a plain chaotic evil fighter: 40 % -> 29 %, and 48 % -> 62 %.

**2027-01-02:** merged as #585. The decision model on a short version of the scene: resist 26 % -> 13 %, pay 58 % -> 77 %. Not yet seen in a live career.
