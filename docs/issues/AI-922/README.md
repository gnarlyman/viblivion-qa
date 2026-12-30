# A failed quest's Load menu costs the running game

**Class:** Harness / AI Play. Not a game issue: `PlayerCharacter::ForceReload` opens the Load menu with `abForceReload`, which hides the "Return" button on purpose.

**Seen:** `batch1_good_120` and `batch1_good_121` (build 406, 2026-12-29). At Bruma "Martin has been slain. All hope is now lost." opens the Load menu while Elara is alive.

**What went wrong:** `play/running.py::load_save` always closed an open list first, as its rows may be old. This list has no "Return", so it gave up (`CannotTakeOver: the Load menu has no way back`), the game was quit and a new process started. One long-running process was lost each time.

**Fix:** choose the save's row in that list. `TESSaveLoadGame::PrepForLoadSave` opens the file afresh by the row's name, so the age of the list does not matter.

**Checked:** both recorded screens give the right row; tests with a fake Load menu without "Return". Not yet seen in a running game.
