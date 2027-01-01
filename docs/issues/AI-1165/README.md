**AI Play Issue** (search, gathering). Seen in `batch1_knight_216`, t83-t108; the same pattern in `batch1_neutral_215` (20+ `gather` steps "for Sinderion" that found nothing).

**What happened:** Urzara needs 25 more Nirnroots. They picked one (t82), searched again and was offered the same plant, 59 units away. Then they walked to and fro between it and another one 421 m off that had been picked long ago (t84, t86, t88, t92, t94, t107), one Nirnroot in 26 decisions.

**Causes**
1. A picked Nirnroot is switched off by its script, so it leaves the live list. The search then adds it again from the game files. `gather` and the wayside picking know `gathered_plants`; the search did not, a plain `activate` did not write to it, and nothing came over from earlier sessions.
2. With plenty of potions, `gather` looks only for the quest's plants close by. With none there it answered "leave foraging alone", though the quest wants 25 more.

**Fix**
- `whereabouts.saved` reads from the save which plants are switched off (into the existing `gathered_plants`) and which are picked bare (`bare_plants`, they grow back). `whereabouts.picked` is the one answer, and the search asks it. A harvest by `activate` counts too.
- `gather` names the next place where the quest's plant grows and says that gathering by its name walks there.

**Checked:** Urzara's save: 167 plants off, 557 bare; both picked Nirnroots gone from the search. In Veyra's save the second still stands and is still offered. All 17 recorded harvests of two sessions with harvests carry the mark in the save. 0.07 s per new save.
**Open:** how soon a plant picked bare has grown back is not worked out; it is offered again once the save no longer marks it.
