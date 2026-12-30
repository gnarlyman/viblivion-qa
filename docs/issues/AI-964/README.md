# A stuck character does not get new code: a requested hand-over waits for a save that does not come

**Class:** Harness / AI Play. Not a game issue.

**Seen:** `batch1_knight_143`. The hand-over with the fix for its own problem (AI-963) was asked for at 10:48:58 UTC. The next save came at 10:53:43, when Urzara had given the place up. In between, incident 100 was raised for the same loop.

**Cause:** `session._play` makes a routine save only while `progress.alert` is not set, and a character that goes round in circles has it set. The hand-over takes place at the next save (`_honour_control`).

**Fix:** a requested hand-over is a reason to save by itself, with or without the alert. The usual conditions for a quiet moment stay.
