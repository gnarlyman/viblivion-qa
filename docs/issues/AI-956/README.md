# The bridge of light to the Mace of the Crusader is on no map

**AI Play / navigation.** Seen in `batch1_good_145` (build 407), raw incident #82, session ended `stalled`.

Elara knelt at the tomb of Saint Kaladas in Leyawiin, wearing the Boots of the Crusader, and came to the vision: two
platforms with the bridge of light between them, in the same cell as the undercroft (`0003502F`), 6,400 units below.
The path grid of that cell covers only the undercroft. `travel` to the Mace went straight at it, into the wall of
the first platform, for 700 turns.

The collision map has the floors and the bridge. A line of points over them is now part of the cell's paths
(`play/nav/drawn.py`), measured on the collision models, with a test that there is a floor under every step.
