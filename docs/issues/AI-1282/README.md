## AI Play Issue — surveys lead to things in rooms that nobody can enter

**Seen:** Elara (`batch1_good_235`, steps 480-481) asked for the "Crown of Lindai". The only answer was a copy in "Armor Warehouse", with `no_route`. Elara traveled there all the same and got `no_route`. Urzara did it with "Blind Watcher's Eye" in "The Waiting Room", Veyra with the crown of Nenalata, others with "TonyTestCell".

**How common (newest 50 sessions):** 7,194 surveys gave 191 rows in rooms that no door leads into, and for 61 rows nothing else was offered. 96 travels ended `no_route`; about half of them led to such a room. 31 more were the locked Arena (fixed in #582).

**Cause:** the game's data holds test rooms of its makers. Nothing in the survey tells them from real places.

**Idea:** leave out what stands in a room that no door leads into and that no script names. Real places that only a script opens (the Crypt of the Night Mother, dream worlds) must stay.
