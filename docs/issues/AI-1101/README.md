# A door that speaks instead of opening counts as opened, and crouching before it ends the session as "stalled"

- **Domain:** Harness / AI play (`onward`, `told`, stall counter), all characters
- **Seen:** `batch1_good_204` (Elara), quest "Unfriendly Competition", door `0001CE2F` of Agarmir's House, turns 180â€“198. The session ended as "stalled" 28 s after they first got there.

## What happened
The door said "It appears that Agarmir is home, and the door is barred from the inside." (script `MS29AgarmirDoorScript`: shut while Agarmir is in the house).
1. `onward` took the closed message for a picked lock ("the lock is open", "the door opens") and used the door again. The lock prompt is not drawn yet right after a message box.
2. The planner read that Agarmir was home, but not when they go out, though their daily routine is known (`vision.day_of`).
3. Crouching and standing up again counted as "same action and result" four times: `stalled`. After that `onward` did nothing at the door, also not after the 12 hours of waiting.

## To do (rules, not this door)
- A message in place of the lock or of the way in is a refusal: the chain ends, the planner is asked.
- A refusal that names a person carries that person's day.
- Changing her stance is no try, and hours waited make old tries void.

The next session (205) met the same door once, and went on to another quest.
