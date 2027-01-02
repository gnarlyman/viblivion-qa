**AI Play Issue (harness).** At a locked door for which the game has no key, she is told to look for its key.

- **Seen:** `vanilla_new_knight_066` steps 260-444, the closet in the Commander's Quarters (`040019EB`, with the second Enchanted Bezoar, Sundercliff Watch). For 25 minutes she went in and out of the rooms around it, and searched for "Commander's Key", "Closet Key", "Key" and "Drothmeri Commander". Each answer at the door was "Look for its key or for another way out".
- **The data:** the lock (`XLOC`) names no key. It is a leveled lock: only lockpicks or a spell open it.
- **Fix:** `locks.keyless` (one owner: the lock and key tables of the game data). The answer at the door then says "No key for it exists. Look for more lockpicks or for another way, or leave it." The same for a spell that is too weak.
- **Also:** with the Skeleton Key in the pack nobody is told to come back with more lockpicks (seen in `lab_crn1`).
- **Old code:** the session had begun before #575. Since then the answer also says how many picks would do, and that Minor Latch Crack is too weak. So she was handed over at 01:32 MST, 2027-01-02.
- Related: AI-1267.
