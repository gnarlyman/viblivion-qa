# AI-591: She stood still for 43 seconds to heal

**AI Play** · fixed · seen in `rt_shara_14`

After a fight she cast a heal of 7 health 17 times on the spot, from 174 to 287, with 121 to 124 of 124 magicka all the time. The fight with the Dremora Kynreeve in the Sigillum Sanguis cost 46 seconds the same way. Each cast took 2.5 seconds: 0.5 for the key, one second to look at her health, one second of rest.

**How the game does it** (`PlayerCharacter.cpp`): a cast key that is held counts like a new press, so the next cast begins as soon as the last one is over. Walking does not stop it.

**Fix**

- The key is held for half a second. Her health is looked at every sixth of a second, and the next cast follows at once. The second of rest stays for a lost key and for too little magicka.
- She heals on the way: the cast key is held during a walk, and while she waits for a move. Only with a healing spell ready, 90 percent of her magicka, no enemy within 1,200 units, and not while she sneaks or swims.
- After a fight she heals on the spot up to 80 percent of her health. The rest heals on the way, and "Heal yourself" is not offered for it.

Tests: `tests/test_play_care.py` (`test_the_next_cast_follows_as_soon_as_the_last_has_healed` and the five after it).
