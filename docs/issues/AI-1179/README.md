**Classification:** AI play issue, minor

`vanilla_new_knight_048`, turns 765 to 815 ("Unfriendly Competition"). Agarmir's door stays barred while he is at home. Mograsha waited before it at 12:00, 00:00 and 09:00, and got in at 17:00.

His packages (Oblivion.esm): Saturday and Sunday 08:00 to 20:00 out, weekdays only 16:00 to 20:00 out. `world.schedule` marks a package with a weekday as `conditional`, and the planner reads "(on some days)". It is not told which days, nor what day it is now, so it tried the weekend hours on a weekday.

## Idea
Keep the weekday of a package (`PSDT`) apart from its conditions, say "on Saturday and Sunday", and leave it out when today's weekday is known and does not fit. Needs the weekday of the running game (GameDaysPassed or the calendar in the save).

Cost here: three waits, about 90 seconds of play. The quest went on.

## Seen beside it: `batch1_knight_234`, secret entrance of Xaselm
At that door, which opens only with its key, the hint told Urzara to wait until 23:00 and then until 0:00.
- `vision._leaves` takes a place marked "on some days" for sure.
- At 23:52 it took "The Fringe (on some days)" for where the person is now, though `who_is_in` is about the place
  behind the door.

Eleven game hours, under a minute of real time. Not changed.
