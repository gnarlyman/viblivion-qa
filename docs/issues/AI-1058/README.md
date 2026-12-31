**Class:** AI play issue (missing ability). Not a game bug.

### What is missing
No character can open a lock with magic. `cast` is only accepted for the spells a quest itself asks for (`rt_play/pilot.py` checks `quest_uses.to_cast`). A carried "Open Average Lock" scroll, or an Open spell from Alteration, is never offered at a lock.

### Seen
`batch1_good_192`, 2026-12-31, before Agarmir's house (Average lock). The planner chose `cast "Open Average Lock"` as its first step. The step was dropped, and the next plans read "the scroll cannot be cast through the quest action".

### What it should do
At a lock that she may open (`locks.note`, `alignment.may_enter_or_pick`): offer a known Open spell or a carried Open scroll that is strong enough, next to picking and the key. Lockpicks first when the odds are good. A scroll is used up, so it is for locks that picks hardly open. Whether somebody looks on counts just as for picking.

The owner should be `play/locks.py`. `care.py` already selects and casts scrolls from the magic menu.

### Status
Not started. Not blocking: Elara had ten lockpicks, and what kept them out was AI-1057.
