**Harness / AI play issue.** Raw incident #307, `vanilla_new_evil_039`, decisions 247â€“280, The Path of Dawn.

The Sponsor in the Sunken Sewers comes once she sits on the chair. One of the two doors into that room opens onto a balcony above it. From there `sit` answered "No free seat is known here", although the chair is 9 m away and she can walk down to it. She then searched for keys, switches and tables, and left the quest for later.

`vanilla_new_good_015` lost about 40 decisions in the same place (275â€“315), until it tried from the lower door. `batch1_knight_027` came in above as well, but went by `travel` and `activate` and was seated in three decisions.

**Cause:** `seats.free` compared heights: only seats within 90 units of her feet counted. Whether she can walk there was never asked.

**Fix:** `nav/ask.way` answers it, as for all other walks. A seat counts if a walk without a door leads to it. Seats on the floor of whoever asked come first. Without a map the old height rule stays.

**Checks:** on the real map the chair is now found from all six places where the two stood; behind the bars the bench there is found instead. `lab_seat1` from `vanilla_new_knight_015_t06011` (upper door): `sit` = seated, then the Sponsor and the guards came.
