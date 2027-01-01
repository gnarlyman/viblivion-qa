# A box counts as out of reach although she stands before it

**Domain:** AI play (harness), `play/skills.py` `given_up`. Incident #573, `vanilla_new_evil_071`.

Veyrala looked for the Rotten Box below Old Bridge (`000191F4`, Broken Vows). Four walks ended on the deck of the bridge, 290 units above it (`wrong_floor`). Then she came up from the river bank and stood 57 units from the box, at its height. `loot` answered `target_given_up`: "Unreachable this session."

**Cause:** the count of failed walks did not ask where they had ended.

**Fix:** a walk that ended farther from the thing than she stands now (by more than 60 units) does not count. Only while the game tells of the thing here, so that the distance means something.

Open: `travel "Broken Vows"` led onto the deck of the bridge, not below it.
