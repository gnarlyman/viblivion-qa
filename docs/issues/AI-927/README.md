# No way is known across the Shrine of the Crusader (and other places where the way opens as she walks)

**Class:** Harness / AI Play. Owner: `play/nav/plan.py::Reach`.

**Seen:** 2026-12-29, offline, while the tables of all active game files were checked (follow-up of AI-925). Not yet seen in a career. It will matter to the quest line of the Knights of the Nine.

**Facts:**
- The path data of the Shrine (`01001E1A`, `Knights.esp`) lie in ten pieces. She comes in on piece 0. The Helm is on piece 159, and nothing in the data joins the two.
- The gaps between the pieces are 108 to 392 units. The nearest piece from the entry is 245 units away and 110 higher. The floor map finds a few drops, all of them down towards the entry.
- The lower door `01001E29` and the upper doors `01001E27`/`01001E28` are on pieces she cannot come to either, so The Lost Catacombs (`010024BE`) have no way in.

**Not proven:** why the pieces are apart. The likely reason is that a script makes the floor there appear as she walks. Look at the scripts of the cell first.

**Before:** no paths of add-ons were known, so the whole Shrine counted as one place and she would have walked straight at the Helm. With the new tables the answer is "no way".

**Wanted:** a general answer for floors that a script brings, taken from the game data (what the trigger enables), not a rule for this one place. The main game has more places at whose border the way ends in the data.

**Check:** a way from the entry of the Shrine to the Helm, and a lab run that walks it.

## Also: the two inner floors of Fort Bulwark (2026-12-29)

The gate of the fort (`010026A0`) is opened by a script of `Knights.esp` and is known as a door since the tables of all active files were built. Two floors behind it (`01001CF2`, `01001432`) still have no way: their doors `01000FE0` and `01000FDE` stand on pieces of the paths (189, 215) that nothing leads to. Same question as in the Shrine.

## 2026-12-29, evening: the Shrine half is merged (#227)

- There is no scripted floor that appears in the Shrine. One has to jump.
- From Vanua only door `01001857` can be reached; it leads to part 0 of the Shrine. No way up to door `01001856` (upper level, part 199) was found; there is only a drop from there.
- The way: Vanua `01001857` -> Shrine part 0 -> jump up to 17 (rise 106 of at most 112 units) -> 39 -> 43 -> 127 -> `01001E29` -> Lost Catacombs, over the gap -> `01001E27` / `01001E28` -> down to the Helm.
- `play/nav/jumps.py` finds such jumps for every place whose paths lie in pieces: 65 places, 89 ways on the live load order.
- **Not yet seen in the game.** To watch: the first jump behind the entrance, and whether the rock `01001E1E` above it is in the way.
- Still open: Fort Bulwark (three plates in order, then a fourth; eight decoys) and the ring gate of the Priory (`levers.py`, Codex).

## 2026-12-29 · Offline routes resolved in #227 and #228

- ~~No route to the Helm or the inner floors of Fort Bulwark.~~ [#227](https://github.com/gnarlyman/viblivion-qa/pull/227) supplies the interior jumps. [#228](https://github.com/gnarlyman/viblivion-qa/pull/228) (`86ffc32c`) reads scripted gates and moving stairs. The ledge distances remain unchanged.
- Active load order `917afa6b9c0c89d624ebd913` passed the offline Atlas checks. Both Shrine entrances lead through `01001E29` and `010024BF` to the Helm and on to the exit. Use `01001857` from lower Vanua.
- Fort Bulwark now routes from `01000FDF` through `01000FDE` and `01001458` to the third floor. Gate `01000FD9` uses four plates in scripted order. Eight decoys reset progress. The return lever is on the far side.
- The Priory stairs require Sir Amiel's Ring when the inventory is known. The opened stairs remain traversable on return without the ring.
- 401 focused tests passed, including architecture and the installed DLC. Ruff passed. Replay passed 32/32 cases and 4/4 controls. The v3 ledge table and walking tables are warm.
- Live traversal remains unverified. Watch the uphill jump, plate contacts and activation of the Priory symbol on the next playthrough.

Seen live in batch1_good_134 (t2749-2757): Elara went by the broken edge, jumped down behind the entrance and through door 01001E29 into The Lost Catacombs, the first time for any character. The session before had lost the way by AI-940.

batch1_good_136 t564: Elara took the Helm of the Crusader. They went by the broken edge, down behind the entrance, through the Lost Catacombs (jump) and back into the Shrine.
