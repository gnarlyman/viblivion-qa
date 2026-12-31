# After the lock menu closes, a locked door looked like an ordinary closed one

**Domain:** AI play (harness). **Seen:** `batch1_good_205` (Elara), model turns 440-448, incident #362, Moss Rock Cavern, door 0005B911 (Hard lock, Security 29, 5 lockpicks: one try in 23).

- At turn 440 the page said: "Hard lock ... Not worth it: find the key, or leave it."
- The lock menu was opened, Auto Attempt was refused, the menu was closed. For a moment the game does not show the word "Hard" again. `skills.no_lock_on` knows that and does not take the door for open, but the page then said nothing about a lock, only "shut: activate it once, then walk through".
- So the door was "activated" and its menu closed three times in a row (turns 441-447), until a walk ended as `locked_door`.

**Fix:** while the word is still missing, the page keeps the lock of that door as the game last named it, with the same advice.

**Not part of this:** 0005B911 bars the only way to Raelynn the Gravefinder, and no key was found for it. The character left for the city by itself at turn 452. The stop at Agarmir's locked house (turns 460-466) is AI-1101, fixed in #402; this session still runs older code.
