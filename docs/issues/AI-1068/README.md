**Class:** AI play issue (talking to people). Raw incident #281.

### What happened
`vanilla_new_good_020` (Brienne) went to the dungeon of Castle Bruma for "Two Sides of the Coin". The jailor let them in. Brienne stood 87 units from Jorundr, with the bars of the cell between them, and `ask` said five times: "The door 000937E8 on the only way there is locked." Brienne gave up.

One speaks to Jorundr through the bars. AI-837 (#107) had made that work: the crosshair looks between them. Since then a walk first asks whether a door that is known to be locked lies on the way, and ends before the first step (`levers.known_shut`).

### Fix
`reach.over_the_bars` answers whether somebody behind a locked door can be spoken to from before it: a living person, no enemy, within her reach of the door or of her. Then the walk goes on, and such a person is no longer marked as "no way".

### Checked in the game
- `lab_bars3`, from `vanilla_new_good_020_t35352` with the old code: `shut_gate`, twice.
- `lab_bars4`, the same save with the fix: Jorundr answers "Stolen Gold", and the quest moves on.
- `lab_bars6`, from the entrance of the dungeon: Jorundr answers.

### Still to see
Brienne goes back to Jorundr in the career.
