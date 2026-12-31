# A place that killed the character twice may not be left: the quest check does not know the deaths

**Class:** AI play (harness), `rt_play/commitment.py` (`verify_leave`, `Expedition.deaths_at_level`), `rt_play/pilot.py`.
Seen in `vanilla_new_good_045`, 2026-12-31, build 415.

## What happens
Brienne died twice in Howling Cave (cell `00046016`) to the same two Dread Zombies, at level 21 (sessions 043 and 044,
see [AI-1083](../AI-1083/README.md)). In 045 the planner wanted to leave the cave for later and named the reason each time:

| Turn | Plan | Verdict |
|---|---|---|
| 10, 27 | "Leave Meridia for later; the Dread Zombies killed us twice", `leaves: too_strong` | - |
| 35 | on to "Paranoia" in Skingrad | `reject_leave`: "no verified lethal deficit, death at level, or healing exhaustion" |
| 48 | on to "Unfriendly Competition" | `reject_leave`, the same words |

After turn 35 the new plan went back to Howling Cave, and Brienne was in the cave again at turn 43. The career's own memory
(`career.told`) says the opposite about a place with two deaths: "Leave this place for later: do something else, and come
back stronger or by another way."

## Cause
1. The death is noted on the `Expedition` object (`note_death`). That expedition is closed right after ("died in this expedition
   at level 21", turn 1). The next one for the same quest starts with no deaths: `meridia:00027D57` (the guild house in
   Skingrad), then a new `meridia:00046016`. `verify_leave` asks only the present object.
2. `deaths_for(level)` wants the same level exactly. Brienne slept and became level 22, so the deaths at 21 would no longer
   count even on the same object. `career.told` and `career.deadly` count a death until the character is two levels higher.

The truth is already in the session: `session.opt.career["losses"]` has a row for each death with `cell`, `place`, `foes`, `level`
and `reason`.

## Fix wanted
`verify_leave("too_strong")` asks the career's losses, not a count of its own: a death (`reason` `dead` or `load_menu`, not `alive`) in
a cell of the expedition's region **or** at the place the quest points to, not outgrown by the rule of `career.deadly` (level
no more than one above). `deaths_at_level` and `note_death` can then go. A death inside the running session must be in
the same list or be added to it. `career.py` itself must not be edited (H-528).

`afoot._beaten` asks the same question with a third rule (level equal). One owner for "was she killed here, and is that still
true" would serve all three.

## How often
Three `too_strong` refusals in all recorded sessions: the two above, and `vanilla_new_evil_049` turn 230 (Benirus Manor), where the
character died later in the same session.
