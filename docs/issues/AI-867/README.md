# Pushed off a tower ledge in a fight, then no way out of the pool at the bottom

**Classification:** AI Play Issue, low priority. Seen once: the first stall of this career in 44 sessions. Not a game bug as far as known.

`batch1_good_079`, The Anguish Keep (`0004D600`), build 398, 2026-12-28.

## What happened
1. Elara fought a Spider Daedra on the ledge at about z 1388. They stood on its sloping lip, at z 1364 (`turns`, seq 705 to 710).
2. After a blow at seq 711 they slid backwards off the lip. The duel pressed forward from seq 713, and that did not help.
3. They landed at the bottom of the tower with 346 of 427 health, and healed.
4. `go_to` towards the door to the Halls of Eternal Twilight led across the pool in the middle. They dropped in: floor at z -334, rim at about z -250.
5. The way out failed twice (`stuck`). A jump there gets to z -247 at most, barely over the rim, and the walk after it was never in time.
6. The session ended as stalled. The career went on from the save before, by itself.

## What could be better
- The duel should not stand on the sloping lip of a ledge while there is level floor beside it.
- A route on the bottom floor should go around the pool: the path grid lies on the rim (nodes at z -250).

Related: AI-862, AI-863.
