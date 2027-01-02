# A short stall on the host makes a session write raw pictures for the rest of its life

**Class:** Harness / QA Issue (`play/session.py`, `play/ipc/video.py`)

On 2027-01-02 at 08:32:44 and 08:33:05 (MST) all five sessions that were running left the shared picture memory and went over to BMP files on the drive (`mailbox_bmp0`). The host was busy: the whole test suite and a build of the path tables with eight workers ran at once (my doing, claude-lead).

**Cause.** `_act`: after three pictures in a row that did not come within 0.08 s, `_restore_bmp` parks the game for a moment and turns BMP capture on. Nothing turns it off again before the next session. Each step then writes a picture of 1-4 MB and reads it back.

**Idea.** Count by time, not by three looks (say 5 s without any picture), and go back to the shared memory once it gives pictures again.

**Until then.** Never run the suite beside another heavy job.

- **Fixed in PR `gnarlyman/viblivion-qa#608` (`11ce1f91`) and rebuilt shim `bc21bc9927db`:**
  - `tools/vib_shim/live_video.inl`: `CopyThread` now retries `vkWaitForFences` on `VK_TIMEOUT` (`2`) up to `30 x 2 s` (`60 s`) before setting `g_ctl->failed = 1` (logs once after `2 s`), and `Release()` waits up to `15 s` for in-flight copies.
  - `src/vibqa/rt_play/shm_bridge.py` + `src/vibqa/play/session.py`: added `LiveVideoTap.failed()`, `LiveVideoTap.miss_age_s()`, and `PlaySession._shm_fallback_due()`, gating `_restore_bmp()` on `>= 3` misses AND either `tap.failed()` or `>= 5.0 s` sustained miss streak.
- **Live verification (2027-01-02):** All 6 careers rolled cleanly onto Build `#424` (`qa-live-rc15`, `ef9d6dd8`) + shim `bc21bc9927db` + `main` (`128e48e4`, `#608` + `#609`). All 6 report `failed=0`, `drop=0`, `bmp=[]`, with `vanilla_new_knight_073` (`PID 28128`) publishing `1388x1041` (`pub=2041`, `grace 18` active).
