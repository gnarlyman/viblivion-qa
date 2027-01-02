## AI Play Issue — "this weapon cannot kill it" after a fight in which three of that kind fell

**Seen:** Veyra (`batch1_neutral_232`, step 772, Bruma Mages Guild, raw incident #758). Four Faded Wraiths attacked. Veyra went for `FF0128A7`, killed the three others with Goldbrand on the way, and never got to the fourth, which stood on the upper floor. The result said: "Hopeless with this weapon: the Faded Wraith heals back ... 17 swings, it lost only 0% net".

**Effect:** the kind was remembered as one that cannot be killed (also in `fight_memory.json`). After that came 30 steps of retreats, broken walks and door changes, although the wraiths took under 30 of Veyra's 518 health.

**Cause:** `duel` reports the swings and the healing of *all* foes of a fight, and `session._regenerates` laid both to the one foe that was named.

**Fix:**
- `opponent_recovered_hp` in the result is now what this one foe healed back.
- A kind of which another one fell in the same fight is never called unbeatable.

**How common:** 4 "hopeless" verdicts in the newest 50 sessions, this one of them wrong. Rare, but it stays in the memory for later sessions.

**2027-01-02:** merged as #588. Whole suite green. Not yet seen in a live career.
