# A secret wall that no path runs through is not known as a gate

**Class:** AI Play Issue (levers). Not a game fault.
**Seen:** `batch1_neutral_162`, incident #110. Veyra tried five times to fetch the Dagger of Depletion (`00012D18`, for Hloval Dreth in "Ghosts of Vitharn") in Vitharn Keep and got stuck at the same spot each time.

## Cause
Between her and the dagger is a secret wall (`00053020`, `RuinsTRAPSecretWall`). The Push Button `00072C80` opens it. `levers._load` lists a nameless wall only when the path grid names points for it or a path runs through it. Neither is so here, so she ran against the wall and never thought of the button. Six walls in the game are worked by a button or plate and were missed this way (`00053020`, `00052C1B`, `00052C1E`, `00078F0C`, `0007EB34`, `0004B7F6`).

## Fix
A nameless wall that a named switch works is a gate, with or without paths. The rest was there already: who gets stuck at such a wall uses the switch in reach.
