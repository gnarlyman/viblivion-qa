**Domain:** Harness / QA Issue, AI play.

**Seen:** `vanilla_new_good_005`, turns 256-276, Cheydinhal Castle Barracks, quest "Corruption and Conscience" (raw incident #195). Brienne stood before the Suspicious Letter (`0003C37F`), read it, and left without it. The plan then gave the quest up. Pictures: `frames/t3022`-`t3032` (letter open, closed by Exit), `t3140`-`t3160` (facing a wall).

**Causes**
1. `loot._only_look`: someone else's book is opened and left where it lies. The rule did not ask whether a quest waits for this very book and the character would take it for that (`to_steal`). `loot` on the letter only read it.
2. `quest_things.rows` said "only once its quest has got that far" of a thing that lay before the character, because the game data has it switched off at the start. The pilot listened for it to come, three times.
3. Open: after leaving the room by the self-closing door `00016455`, `travel` and `go_to` ended 77 units from the letter with the room's wall between (`39,-98,-218`; letter at `100,-66,-138`): "arrived", nothing under the crosshair, and after four tries the target was given up for the session. Before that, from `148,34,-220`, the letter was in reach.

**Fix:** 1 and 2 are in the pull request. 3 stays open here: a walk to a thing must end on its side of the wall.

Causes 1 and 2 merged in #309, not yet seen live. Cause 3 (a walk ends behind the wall) is open. See also AI-821, the same room.
