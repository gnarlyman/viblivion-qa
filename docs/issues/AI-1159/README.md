**AI Play Issue.** Incidents #490 (`vanilla_new_evil_062`) and #496 (`vanilla_new_evil_063`).

Ocheeva gave Veyrala "Orders From Lucien Lachance" (`00035E03`). "Permanent Retirement" goes on only when that
letter is read. About 30 decisions in 062 and more in 063 went into `wear`, `cast`, `drop`, `travel` and opening
it on the ground. Nothing moved.

**Cause (harness, three parts)**
1. The letter's script runs `OnEquip` only, which the game calls when a book is opened **from the pack**. Opened on
   the ground it does nothing.
2. `books.py` knew only scripts with `setstage`/`startquest`/`addtopic`/`showmap`. This one sets a variable of the
   quest (`set Dark09RetirementFIN.orders to 1`), so the letter counted as a book that does nothing.
3. Books in the pack were opened only at the end of a search, never after somebody handed one over. `wear` refused
   a book, and a book opened on the ground counted as read.

**Fix**
- `books.py` recognises such scripts: also Traitor's Diary, The Path of Transcendence.
- `Book.from_pack`: opened on the ground it is not "read" (also Manual of Xedilian `000181E1`).
- `onward._read` opens an unread book that does something at once, when no enemy is near; once per book and session.
- `wear` with the name of such a book opens it.

**Checked in the game** (build 407, save `vanilla_new_evil_062_t05262`): the letter picked up, `wear` -> opened from
the pack -> "I have read the sealed orders from Lucien Lachance. I am to meet him at Fort Farragut".

**Seen live, 2027-01-01, `vanilla_new_evil_066`:** t32 `survey` told "You put it down yourself in Cheydinhal", the character went back and picked the letter up. t57 `wear` came by itself (`onward._read`), t60 "I have read the sealed orders ... Fort Farragut", t100 entered Fort Farragut.
