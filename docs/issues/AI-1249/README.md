**Class:** AI Play issue (harness, `rt_play/moves.py` and `play/session.py`).

**Seen:** `vanilla_new_knight_061` (raw incident #698), The Fringe. `travel` to Jayred Ice-Veins was offered as "costs about 102 health on the run". The order that was sent had no `past_enemies`, so the walk stopped at the Gatekeeper with `hostile_near`, four times. `past_enemies` came only at step 51, with the Gatekeeper already in the way. Mograsha died at 18:37:55.

**Cause:** the offer prices a run past the enemy (`_door_chase_cost`), but the action behind it is an ordinary walk, and an ordinary walk ends at the first enemy.

**How often:** in the six careers over the last three days (570 sessions) 46 chosen steps carried such a price. 41 were sent without `past_enemies`: 6 of them arrived. 5 were sent with it: 4 arrived.

**Needed:** whoever offers a way "on the run" must send the run. One owner for both: the text and the flag.

**Also seen there**
- The save `vanilla_new_knight_061_t01499` was made beside the Gatekeeper and then used as a start; 062 began in the same trap and died.
- The plan led to a locked gate behind the Gatekeeper.
