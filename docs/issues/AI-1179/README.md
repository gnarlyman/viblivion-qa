**Classification:** AI play issue, minor

`vanilla_new_knight_048`, turns 765 to 815 ("Unfriendly Competition"). Agarmir's door stays barred while he is at home. Mograsha waited before it at 12:00, 00:00 and 09:00, and got in at 17:00.

His packages (Oblivion.esm): Saturday and Sunday 08:00 to 20:00 out, weekdays only 16:00 to 20:00 out. `world.schedule` marks a package with a weekday as `conditional`, and the planner reads "(on some days)". It is not told which days, nor what day it is now, so it tried the weekend hours on a weekday.

## Idea
Keep the weekday of a package (`PSDT`) apart from its conditions, say "on Saturday and Sunday", and leave it out when today's weekday is known and does not fit. Needs the weekday of the running game (GameDaysPassed or the calendar in the save).

Cost here: three waits, about 90 seconds of play. The quest went on.
