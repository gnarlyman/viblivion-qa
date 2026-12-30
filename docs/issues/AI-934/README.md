# {ID}: A lever that opens for good counts as a shut gate once she gets stuck near it

**Class:** AI Play / nav (harness), owner `play/levers.py`. Raw incident #49.

**Seen:** `batch1_good_104`, courtyard of Castle Kvatch. She pulled the Gate Lever (`000277E4`, turn 6378, "I've raised the gates into Castle Kvatch"), got stuck on the step beside it (turn 6409), and from turn 6434 the harness said "The Gate Lever is shut across the only way there" and refused fights beyond it.

**Cause:** `levers.met` notes a gate as shut when a walk ends stuck within reach of its path point, whatever is known. This script only ever opens the path. Nothing in the game shuts it again. The save does not help here: `levers._state` finds no variable for this gate, because the script has no branch that shuts it.

**Wanted:** the lever map says of a gate whose script never shuts it again that it stays open once it was opened. Being stuck near it is then no proof against it. Also open: today's code (`e9c14e87`) still behaves as recorded.
