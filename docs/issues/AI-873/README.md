# Goes back and forth through a door although the enemies follow each time

**Classification:** AI Play Issue / Tactics. Not a game issue. Seen on build 399.

## What was seen
`batch1_knight_087`, decisions 114 to 130 (The Brooding Fortress and Corridors of Dark Salvation, Oblivion Gate near Skingrad). Two Spider Daedra and their Spiderlings came through the door after Urzara every time. Urzara went back through it at once, five crossings in 17 decisions, with small steps back in between. Health was 163 of 358 after the first fight and 149 when Urzara stood and fought. That fight killed one Spider Daedra and cost about 1 health, with a healing potion and a heal in it. Magicka was full (188) from decision 116 to 129, and no heal was cast.

## How often (all `batch1_*` sessions)
- Crossings with an enemy within 700 units: 236. In 144 at least one of them was there again within three decisions, in 92 none was.
- Two or more such crossings in a row, with the same enemies: 38 times. Mean loss 47 health from the first crossing to three decisions after the last. Two ended in death within those three decisions (`batch1_knight_046`, `batch1_neutral_042`).

This is a count, not a comparison: what standing and fighting would have cost in the same places is not known.

## Likely cause
"Approach P1 (door) to funnel or disengage" (`situation_v1/options.py`) is offered whether or not the enemies near have already followed through a door. The fight code knows who has (`duel._followed`), the list of moves does not use it.

## Next
Say on the move, or drop it, when those near have followed through a door before, and offer the heal first when they are a moment away. Test on the 38 recorded cases before it is merged.

Script: counts from `events.jsonl` (place change with a living hostile within 700 units, the same reference near again within three decisions, crossings at most six decisions apart).
