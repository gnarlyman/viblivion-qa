**Harness issue (AI play).** `batch1_neutral_177`, Cutter's Weapons, build 408.

**Seen:** after "Repair all" the smith's list stayed open. "Close this menu" was chosen five times, which pressed Tab, and nothing happened. The session ended as `stalled`.

**Cause:** the choice "Close this menu" always pressed Tab. The game does not close every menu by Tab.

**Measured** over 114 recorded chapters (three careers, sessions 140 to 179): Tab never closed the list of a smith (0 of 5), a lock (0 of 11) or a book (0 of 1), and always closed a chest or a shop (14 of 14). The menu's own button (`Exit`, `Close`) worked every time (14 of 14).

**Fix:** the choice clicks the menu's own button, and presses Tab only where there is none. The button is no longer listed a second time as an ordinary option.
