**Harness issue.** After a session has fallen back to picture files in mid-play, none of its later saves can be used to go on.

- Seen 2027-01-02: `batch1_good_238` died at 08:47. `batch1_good_239`, `240` and `241` all ended with `ValueError: --from-node batch1_good_238_t16694: incomplete physical input sequence in New Game session`, and the career halted.
- Cause: `_restore_bmp` (H-542) parks the running game and takes it over again with a new mailbox. The step numbers start again at 0. `checkpoints._checkpoint_turns` expects them to go on, and refuses every save after that step.
- Reach: all five sessions that fell back at 08:32 have this break: good_238 (turn 13914), neutral_236 (16223), evil_129 (31816), good_074 (1580), knight_070 (2368). Each would have lost everything since then, and halted its career at its end.
- Fix: the check accepts numbers that start again at 0 once in a session, if the same game goes on: its frame counter continues within 600 frames (it took 11 to 13), in the same cell, within 300 units. Checked on real saves: good_238_t16694 and good_074_t04360 are accepted.
- Open: H-542, why one short stall is enough to fall back for good.
