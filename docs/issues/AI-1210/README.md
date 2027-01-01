# A lawful character who is asked into a house and locked in stays there until the session stalls

**Classification:** AI play issue (rule gap), not a game issue.

**Seen:** `vanilla_new_knight_053` (Mograsha, lawful good), 2027-01-01, t2292 to t2547. Ralsa Norvalo asks the character into Gilen Norvalo's House (Imperial City, Temple District). The street side of the door (`0002C3E4`) is open, the inner side (`0002C2CA`) is locked ("Hard"). Ralsa never leaves. Five long waits at all hours changed nothing, and the session ended as "stalled".

**Cause:** the only note at the lock was "To pick this lock is a crime. Look for its key, or for another way." The law could be set aside only when a quest goes on *behind* the door, or when somebody had told the character to leave (`welcome.lets_out`). Being locked in by a friendly host was neither. `levers.locked_in` did not speak up, as it leaves out doors that the character has the skill and picks to open.

**Fix:** `levers.only_by_force(session, door)` answers "does this door lead out, and does nothing but a picked lock let them out?" from the game's own lock states. `alignment.may_enter_or_pick` takes that as a reason, for every alignment. Somebody looking on still forbids it: the character waits and does it unseen. With no other use for them, all picks may be spent.

**Checked in labs** from `vanilla_new_knight_053_t02162` with the same steps:
- `lab_shut1`: the fault is reproduced.
- `lab_shut2`: the note now names the reason, at 01:00 the crouched character picks the lock (8 tries, 7 picks) and leaves with no bounty.
