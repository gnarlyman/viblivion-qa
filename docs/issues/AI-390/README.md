# AI-390: a straight line over a cliff

**Status: FIXED on 2026-12-24 in tests and on recorded walks. Not yet met in a running game.**

## Seen

`life_01_021` wanted herbs 9,000 units away. The path network ended in a dead end at -57344, 6656, and from there the walk
was one straight line. It led down a slope of 54 to 66 degrees: 84 of her 182 health.

43 percent of the outdoor steps are taken more than 700 units from the next point of the network, and every one of them is on
such a line.

## Fix

- `ground.py` reads the height of the land from the master file (`LAND`, `VHGT`), one height every 128 units.
- It is used for the first leg of a walk, up to the network, and for the last, from its end to the goal. If the land on that
  line rises more than 45 degrees or falls more than 51, points are added that lead round the steep part.
- Only in Tamriel, only on the ground. On a bridge or a wall, in a city and indoors the network keeps its word.
- `VIBQA_GROUND=0` switches it off.

## Checked

| | |
|---|---|
| The heights are right | At 78,533 of 93,176 recorded outdoor steps she stood within 32 units of them |
| Recorded walks it would have changed | 2 of 489. One is the fall above: 30 percent longer, over the gentle side. The other became 5 percent longer |
| Time for one way | 0 ms for most, 52 ms at worst |

## What it does not know

Rocks, trees, houses and fences. Of 45 walks to a plant that got stuck, the land was in the way in 7. In the other 38 it was
mostly a rock. Those cost about six seconds each, and the plant is left.
