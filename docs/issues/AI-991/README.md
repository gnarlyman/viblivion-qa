**AI Play Issue. Every new character gets stuck in The Sanctum at the end of the tutorial** (raw incidents 134, 135, 137, 148: `vanilla_new_good_001`, `vanilla_new_knight_001`, `vanilla_new_evil_001`).

**What happens.** After the emperor's death the way out leads through a secret wall that an assassin opened. The character looks for a way for dozens of decisions, and every trip to the exit ends `no_route`.

**Cause.** The map had no way through that wall.
- The path data stops on the sill behind the wall (point 182) and begins again 237 units on and 50 below (point 116).
- The wall `000531C1` has no name and no switch. Its own script opens it for somebody else (`playgroup forward`, `set open to 1`), so it was not known as a thing that opens.
- Older characters came out by accident: they ran at the barred iron gate `0003F1B3`, were stopped, and the next plan happened to lead over the gap. Since the gate is known as locked from the start, nobody tries that any more.

**Fix.**
- A nameless wall whose own script opens it once and for good is a hidden door now. Whether it is open comes from its variable in the save; not in the save means nobody has opened it.
- A path that ends right behind such a wall goes on to the next point straight ahead.
- All places of the game compared before and after: three walls are new (`000531C1`, `000943B5`, `0800EFC4`), and two links. Nothing else changed.

**Checked.** The saves of all three stuck characters say that the wall is open, and with the iron gate locked the exit is reachable for them. Not yet seen in a live game.

**Seen live, 2026-12-30:** with #287 `vanilla_new_good_003` and `vanilla_new_knight_003` left the Sanctum through the secret wall within two minutes and finished the tutorial; `vanilla_new_evil_003` left it too.
