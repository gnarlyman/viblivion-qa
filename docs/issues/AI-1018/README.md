# A walk to a door that somebody opens never ends

**Class:** harness issue (AI play). **Seen:** `batch1_knight_173`, turn 281, Cylarne, 2026-12-30 19:59 to 20:12.

**What happened:** Urzara wanted to ask Aurmazl Kaneh and stopped at a locked door (`00018DC7`). Chuna opened it. The session then computed at full load for 12 minutes without a single step, so the game stood still and nothing was written.

**Cause:** the words "Needs a key" stay on the screen for a moment after a door opens. `skills.locked_target` trusted them, although the game already gave the door as opening (`GetOpenState` 2). `trip.let_in` saw the open door and said "let in" without a step, the walk began again and ended at the same words, and so on. No frame of the game went by, so nothing changed and no limit was reached.

**Fix:** a door that the game gives as open or opening is not locked, whatever the screen says. And being let in at one door counts once per trip.

**Seen in** the stack and the local variables of the hanging process (`py-spy`), and in the last recorded turns 8862 to 8865.

**Seen since (2026-12-30, `batch1_knight_180`, turns 5 to 9):** Urzara came to the same door, opened it with the Cylarne Key and went through to Aurmazl Kaneh. The door being opened by somebody else at that very moment has not come up again.
