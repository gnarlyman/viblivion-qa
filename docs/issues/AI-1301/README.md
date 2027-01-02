**AI Play Issue.** A character who stands in a village and is told to go there leaves for a thing that only bears the village's name.

- Seen: `vanilla_new_good_074` (Brienne) steps 133-136 and 158-161. Plan step `travel "Fellmoor"`, standing 1,486 and 755 units from Fellmoor's marker. The search lists the village and seven "Fellmoor Red Wine" in The Fringe. Each time Brienne took the way to the other land for the wine.
- Cause: `onward._found` rightly leaves out a place at whose marker she already stands, but then takes whatever else contains the name. `onward.is_here` knows rooms and lands only, so a village never counts as reached.
- How often: 4 of 23,954 searches in the newest 180 sessions (three times this wine, once a "Bleak Mine Guard").
- Fix: when she stands in the place asked for, only a way further in (a door, a room) or something with exactly that name is an answer. If there is none, she is there and the step is done.
