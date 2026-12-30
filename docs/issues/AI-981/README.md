**AI Play Issue** (incident #126, `batch1_neutral_169`, Vitharn Keep)

With #276 and #277 Veyra uses the key and walks into the armory. Bat gro-Orkul's Ghost stands 116 units from Althel's Arrows. By the game's script he throws out whoever he notices within 512 units and locks the door again. Veyra walks in upright each time and is thrown out each time.

`loot._hide_at` crouches only when the thing is under the crosshair. The walk there, by `travel` or by `loot`, is upright and in full sight of the owner. A plan "open the door, drink invisibility, take the arrows" did not hold together over several decisions: the potion was drunk outside, one area away.

To do: whoever goes to take a thing unseen hides before the last stretch, with an invisibility potion if one is there and someone is near the thing. One action.
