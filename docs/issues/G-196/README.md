# G-196: the game froze once on the autosave of a wait

**Status: OPEN, candidate. Seen once; not reproduced; cause unknown.**

- **Build:** 357 (`main-786d007`), headless shim, session `nat_01_zzy`.
- **What happened (2026-12-23):** outdoors near Black Rock Caverns. An imp died, and the player opened the Wait menu and
  pressed Wait. "Autosaving..." appeared, and the game never drew another frame. The harness killed it after 180 s.
- **Known:** `autosave.ess` was written at that minute and has a normal size (1,312,743 bytes; the quicksave before it has
  1,314,317). The last call was turn 1583, in menu mode 2 (sleep/wait, 1012). Nothing in `vib_stdout.log`.
- **How rare:** the only freeze in play among all AI sessions on disk. Shara alone has waited and autosaved several
  hundred times.
- **Possibly related, not shown:** [S-67](../S-67/README.md), a retry hang in the save file name.
- **Next time:** the harness now writes `freeze.dmp` to the session folder before it kills a frozen game
  (`src/vibqa/runners/freeze_dump.py`). `cdb -z freeze.dmp`, then `~*k`, shows where every thread is.
