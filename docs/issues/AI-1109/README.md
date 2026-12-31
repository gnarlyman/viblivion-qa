**AI Play Issue** (harness). Not a game bug: the game's trespass rule works as it should.

`vanilla_new_good_041` (Brienne, neutral good), Rythe Lythandas's House, turns 565-600, incident #369.

**What happened**
1. "A Brush with Death" was done. The plan waited two hours for Garrus **inside Rythe's home** (t569).
2. The household locked the front door `0003046C` for the night (level 50, `locked` 1 from step 23096). Every `travel` ended `no_route`. That was correct: at the character's Security a Hard lock opened with a chance of about one in four with all 38 picks.
3. Rythe said "I think you should leave." (step 23293) and "I'm warning you! Get out, or I'll call the guards!" (step 23399). Nothing in the code knew what that meant.
4. Rythe attacked (step 23509). The decision model chose `attack ... guarded` against 90 health: dead at step 23655. "Your killing has been observed by forces unknown." The plan at that moment said not to hurt Rythe.
5. Brienne left with the key from the body.

**Causes**
- `wait_hour` was done in somebody else's home.
- The words of the game's topics `Trespass` (0xE0) and `TrespassNoCrime` (0xEB) were treated as any other subtitle.
- Whoever becomes hostile counted as an enemy, except friends hit by a stray blow (AI-614).

**Fix** (`play/welcome.py`)
- Private homes and warnings are read from the game data, by the rule of `TESObjectCELL::CheckifTrespassing`.
- `wait_hour` in such a home goes outside first, unless a quest goes on in that room.
- After a warning: out at once. If locked in, all lockpicks are worth a try, on the door that leads out only.
- Whoever attacks after such a warning is no enemy to a good or neutral character: they yield (`truce`), and no attack is offered.

**Checked on the recording:** guest at step 23050, told to leave at 23293, peace offered at 23509.

**Open:** Brienne's current line of saves contains the murder.
