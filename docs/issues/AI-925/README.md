# The table of walking distances fitted no more once add-on doors were known: starts took 6 to 8 minutes

**Class:** Harness / AI Play. Owner: `play/nav/walks.py::load`.

**Seen:** 2026-12-29 19:07 to 19:17, all three careers, first start with #218. The sessions stood at "booting" while their games were parked. py-spy: `Walks.from_door` following the paths in Python, about 0.7 s for each of 834 doors of Tamriel.

**Cause:** the table was kept under the name of `Oblivion.esm` only. #218 brought the doors of the add-ons into the world, so the doors in the table were not the doors of the land, and the table was passed over in silence. The shim gives a game up after 900 s without a move, so a slower computer would have lost all three games.

**Fix:** the table is kept under the signature of all active game files and the version of the world index. Building it takes 78 s, once.

**Still to check:** `crossings`, `rooms`, `outside` and `byways` take the world too and are kept under the master file only. They hold no wrong data, but know nothing of the add-ons.
