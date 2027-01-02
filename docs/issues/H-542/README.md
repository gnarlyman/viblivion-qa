# A short stall on the host makes a session write raw pictures for the rest of its life

**Class:** Harness / QA Issue (`play/session.py`, `play/ipc/video.py`)

On 2027-01-02 at 08:32:44 and 08:33:05 (MST) all five sessions that were running left the shared picture memory and went over to BMP files on the drive (`mailbox_bmp0`). The host was busy: the whole test suite and a build of the path tables with eight workers ran at once (my doing, claude-lead).

**Cause.** `_act`: after three pictures in a row that did not come within 0.08 s, `_restore_bmp` parks the game for a moment and turns BMP capture on. Nothing turns it off again before the next session. Each step then writes a picture of 1-4 MB and reads it back.

**Idea.** Count by time, not by three looks (say 5 s without any picture), and go back to the shared memory once it gives pictures again.

**Until then.** Never run the suite beside another heavy job.
