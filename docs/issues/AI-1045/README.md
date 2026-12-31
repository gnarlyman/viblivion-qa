**AI Play issue** (harness, `play/skills.py`). Found through watchdog incident #239, `batch1_knight_187`, Fort Bulwark.

**What happened.** Four times `go_to`/`travel` ended "arrived" at the last Turn Handle (`01001440`, one pull left) with the handle under the crosshair. Six frames later the crosshair was on the stone behind it (`0100157A`), so nothing was pulled. After four such visits the handle was "given up" for the session and the plan was to leave the fort.

**Cause.** `_aim` searches with looks that stop when the target changes (`stop_on_target`). The game picks what is under the crosshair one frame late, so by the time the look stops the view has turned one frame further. On something thin (a lever bar, the edge of an Oblivion Gate) that is past it again.

**How often.** In 15 sessions the target was gone at the next look in 16 of 33 arrivals that ended on a stopped look, against 3 of 40 that ended on a look that ran to its end (there the character was still moving or falling). Urzara's repeated "arrived" at the Oblivion Gate `0002756E` in the siege of Bruma (knight_185, 186) was the same thing.

**Fix.** After a stopped look, wait four frames; if the thing is gone, take back the last frame of the look, up to three frames, until it stays.

**Checked.** Lab `lab_aim3` from node `batch1_knight_185_t00209`: the look stopped on `0002756E`, the crosshair was empty four frames later, one frame taken back, and it stayed there for the rest of the lab.
