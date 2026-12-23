# AI-371: she retreated from fights she would win

**Status: FIXED, live check passed (`shara_kv_p2`, `shara_kv_p3`).**

- **Seen:** `shara_kv_a1`. Seven times at full health she led one Clannfear back to the entry door, without a swing.
- **Cause:** a plan from the time of a weaker character: lead an attacker away while others are about. "Others" included
  idle ones: not hostile, after nobody. The user: "are they hostile? are they targeting us? That should be what drives
  kiting."
- **What the records say.** 1,470 fights from 139 sessions, same enemy, company and health compared:

  | | Stand and fight | Retreat first |
  |---|---:|---:|
  | Killed more | 7 of 9 groups | 1 of 9 |
  | Cost less health | 8 of 9 groups | 1 of 9 |
  | Was the last fight before a death (weaker character) | 27 of 813 | 26 of 331 |

  Retreats may have been chosen in harder fights. Comparing the same enemy, company and health band reduces that, and does
  not remove it.
- **Fix:** nothing is led away before a fight any more: not back along the trail, not through a door, and no waiting at a
  ramp for idle guards. A losing fight is still left. `VIBQA_DUEL_RETREAT_FIRST=1` brings the old plans back.
- **Live check:** the same Clannfear died in 7 swings. From there to the Sigil Stone she never fell below 122 of 219.
- **Next:** other tactics in `duel.py` date from the same weaker character. Check each against the records, and remove
  those that do not earn their place.
