# {ID}: Every session starts a new game process, so loading a save in a running game is never tested

**Domain:** AI Play / session life cycle (feature)

## What happens now
When a character dies, stalls or finishes a part, the session quits the game. The career controller (`play/career.py`) then starts a new session with a new `Oblivion64.exe` from the chosen save.

- 287 sessions of the three current careers, about 130 hours: median 15 to 20 minutes, longest 2.4 hours.
- 158 ended by a stop, 53 by a death, 31 by a stall, 4 by a crash in play.
- So neither a load in a running game nor many hours in one process is ever tested. Players do both all the time.

## What is wanted (user, 2026-12-28)
All careers go on in the same running game and load the last save there. The end goal is one game process from new game to the end of the main story without a crash.

## Plan
1. The shim can park: at the end of a session it holds the game still instead of quitting, and lets another session take it over.
2. The next session loads the save the career chose through the game's own Load menu, in a mailbox of its own, and then begins at turn 0 as before. Records, save lineage and lessons stay one per life.
3. A new build, a new shim or a crash still means a new process.
4. A crash while loading is reported like a crash in play.
5. Record how long each process has lived and how many loads it has seen.

## Not part of this
- Loading a save by choice in the middle of play, without a death. Players do it too; for later.
- Loading new harness code without closing the game. The same mechanism would allow it; for later.
