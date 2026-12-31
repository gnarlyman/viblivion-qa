**Class:** AI play issue (chase in a fight). Minor. Not a game bug.

### What happened
`batch1_good_193` (Elara), decision 277, Fort Bulwark: the attack on a conjurer 129 m away led straight into the area of the dart wall `NDBulwark02DartsDEADLY01` (trigger area 700 units wide, arms itself again). Health fell from 497 to 316 before they were out. They then left the fort. By its own record this character has died in this fort twice with no enemy near.

### What is known
- Planned walks already count such an area as costly (`hazards.prepare`, `mark_zone`).
- The chase inside a fight (`duel_chase`) does not ask. It stops only after the first hit (`nav/traps.firing`).

### How often
Five times in about 200 recorded sessions of the six careers, all in this one fort (`batch1_good_193`, `batch1_knight_187` three times, `batch1_neutral_183`). So this is logged and not worked on now.

### Direction
The question "does this step lead into an area that fires again and again?" belongs to `nav/traps`. The chase should ask it before stepping in after a foe that keeps its distance.
