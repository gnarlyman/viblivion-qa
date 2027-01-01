# The guide sent Urzara back to Ranarr-Jo with only half the work done

**Domain:** Harness / AI play (walkthrough data). Not a game bug.

**Seen:** incident #433, `batch1_knight_211`, turns 710-770. Quest "Everything In Its Place" (SE39) at stage 70. The guide said "Return to Ranarr-Jo". He said twice: "Did you wreck Cindanwe's place yet?"

**Cause:** stage 60 (house upset) and stage 70 (notebook) can come in any order, and both are needed before stage 80. Our entry took stage 70 for "60 is done as well". The game shows no journal line at 70 alone.

**Fix:** the two parts are marked `any_order`. At stage 70 alone the guide says: "Done: the notebook. Still to do: Upset Cindanwe's house: move or pick up 16 of the things in there." All other quests whose stages ask for each other (10) were compared with their entries: none has this fault.

**Still open:** the house is locked, and a lawful good character may well leave it at that.
