# {ID}: `attack` answers "killed" although the one that was asked for is alive

**Domain:** AI Play / Fighting. Not a game bug. Found in the review of the planner's reports on 2026-12-28.

- `batch1_good_076`, decision 85: `attack FF004427` => `killed`, while its health went from 147 to 114 and it stands in `hostiles_left`. The one that is gone is `FF004498`. With 230 health and three enemies left, "killed" is the wrong thing to hear.
- Same session, 77 to 79: three attacks on Dremora that lay dead already (`also_killed` of decision 76), each answered "killed".
- `batch1_knight_083`, decisions 58 to 64: archer `000CD4D9` at Kvatch, 0 swings, "killed", shown dead at 59, alive at full health at 62, in `also_killed` again at 64. Cause not known. The game revives Scamps of the southern plaza (`MS48PlazaCreatureScript`), but that script is not on this archer as far as checked.

Next: name the one that died, keep the outcome for the one asked for, refuse an attack on a body.
