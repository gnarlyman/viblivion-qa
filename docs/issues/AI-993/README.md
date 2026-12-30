**AI Play Issue (harness).** The next session of a career should load its save inside the running game. When the session before ended on an open notice ("Quest completed â€¦ Continue", menu 1011), it did not, and the harness quit the game and started a new one.

**Seen:** `vanilla_new_good_003` to `_004`, build 408, game process 28884 to 11244. No crash of the game. Its last picture was the notice after the sewers; `loading.json` shows 55 waits on menu 1011. (agy has since reset that career at the user's request, so these folders are gone.)

**Cause.** The loader opened the pause menu over the notice and chose the save. The game asks "Are you sure", takes the "Yes", and goes back to the notice without loading.

**Fix.** The loader presses "Continue" on a notice first. The pretend game of the tests now does what the real one did.
