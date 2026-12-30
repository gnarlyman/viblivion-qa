# `drink` cannot eat an ingredient: the way into Dunroot Burrow stays shut

**Class:** AI Play Issue (harness), not a game issue. From planner report #69 (`ops.sqlite` `raw_incidents`).

**Seen:** `batch1_neutral_138` (Veyra) t24-52, quest Addiction. The Barrier Membrane `0001344F` before the Root Door of
Dunroot Burrow `00013166` opens only for somebody who has eaten Felldew and is within 500 of it (`SE04BarrierScript`:
`SE04.FelldewState == 1`). Veyra carried two Felldew (ingredient `00013186`), and walked into the membrane four times
(`stuck`, `same_blocked_route`). The planner knew what to do and wrote "Addiction remains deferred because drink cannot
consume Felldew ingredients".

**Cause:** `potions.find` looks only at potions (form type 40), and no other action eats an ingredient.

**Fix:** `drink` also eats an ingredient she carries, but only when its own name is asked for, never for what it does.

## Fixed by PR #244 (`13fbca9b`)

**Checked:** `lab947_a`, from `batch1_neutral_138_t01948`: Felldew eaten in 138 frames, membrane open, door reached in 66
frames, inside Dunroot Burrow. Still to see live: `batch1_neutral` taking up Addiction again.
