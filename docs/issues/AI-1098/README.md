**AI Play Issue.** With an open plan in hand a character only waited, second after second, until the session ended as "stalled" (`batch1_knight_198`, turns 107-113).

### Cause
The plan began with a Water Breathing scroll that `cast` cannot use, so that step was dropped. The next one ("loot Fin Gleam", under water) was not possible either. The only move left was "Wait a second: there is nothing you can do right now". As the plan still had open steps, nobody asked for a new one until the session was judged stalled, three seconds before its end.

### Fix
Who can only wait asks for a new plan at once (`rt_play/pilot.py`, `_in_doubt`).

### Open
A carried scroll cannot be used outside of a fight or a quest that asks for the spell.
