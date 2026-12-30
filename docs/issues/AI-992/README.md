**AI Play Issue.** Seen by the user: Urzara stood before a very easy lock and did not open it. `batch1_knight_164`, model turns 449, 542, 545, 572â€“578: gate `00018F2A` to the Gardens of Flesh and Bone, 52 lockpicks, Security 32.

**What happens.** She decides to pick the lock, the lock menu opens, and she closes it. In the last 57 sessions of the three long careers a lock was chosen 10 times and the menu closed again 6 times.

**Causes**
1. "Pick the lock" only opened the lock menu. Whether to pick it was then asked again, with options that said nothing of the decision before.
2. Every lock menu under the open sky carried the note "Shut for the night. Close this and use wait_hour", at a gate in the wilderness too.
3. A trip picks a lawful lock at the door it goes to, but stopped at the same lock in the middle of the way ("walking there again will fail the same way"). The planner then gave up the place.

**Fix**
1. Whoever has opened a lock to pick it picks it, when picks and skill will do. If it does not open, she may leave it.
2. The note about the night is only on a shop that is shut now, by its schedule.
3. A lawful lock on the way is picked like one at the end of it. One that would be a crime is left alone, as before.
