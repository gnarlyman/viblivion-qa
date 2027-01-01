**Domain:** AI Play Issue (`viblivion-qa`)
**Found in:** `vanilla_new_good_063` (Brienne), Fort Bulwark, raw incident #680

## What happened
Brienne ran against the secret wall `0100144C` while it was still shut (turn 33754). Then all four statues were turned the right way, and the quest script `ND05QuestScript` opened the wall (saved: `ND05` `01002D3C`, variable `doonce` = 1). Afterwards every trip to the door `01001458` behind it led away from the statues and round the whole fort (18,750 units instead of 2,955), to an edge where there is no way. 18 decisions and about 5 minutes went there.

## Cause
The link of the path grid through the wall, (4787,3422,80) to (4786,3675,80), is one of those that are only supposed. `NavGrid.block` takes such a link out at the first stumble, for the rest of the session. Nothing ever gave it back. No list of gates names this wall, because a quest script moves it and no switch.

## Fix
`NavGrid.try_again` puts every link back as it was before `block`. `levers.observe` asks for that whenever a switch has been used in that place. If the wall is still shut, it costs one more stumble.
