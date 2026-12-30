**Classification:** Harness / AI Play issue. Not a game bug. Raw incident 187.

## What happened (`batch1_good_178`, Knotty Bramble `00010A4F`, 2026-12-30 about 14:55)
Fleeing two Grummite Deathdealers (`FF009ACC`, `FF009ACD`) with the aquanostrum sample, Elara ended up in a niche beside the Pull Pod `00077508` and the Twisted Roots `0007750D`, around (1797, 3113, -907). That is about 80 units above the floor and 233 units from the nearest path point (2003, 3161, -1004).

From there for about 18 decisions:
- walks to the exit and to the Hatchery door ended `stuck` (3 unstuck tries, 4 replans each),
- `retreat` ended `danger` after 2 to 29 units,
- attacks ended `unreachable` or `stuck`, while the same Deathdealers kept hitting: 8 and 7 blows taken in the two longer fights.

Health fell from 393 to 146. A walk then got out to (2036, 3277, -998). In the next fight on open ground health rose again to 423 of 479, with one of them down to 272 health.

## What is wrong
1. A fight is called `unreachable` although the enemy is landing blows at 106 to 150 units.
2. Off the paths and above the floor, no walk finds the way back down, although open ground is about 200 units away.

## Not known yet
What Elara was standing on (the pod, the roots or the cave wall), and whether being knocked back put Elara there. To be tested in a lab from a save of this session once it has ended.

Related: AI-994 (same roots, another fault), AI-790 (hemmed in).

**Cause found and fixed (#304), not seen in play yet.** The rule that notices blows coming through a gate ignored a wound when another enemy could have dealt it. With two enemies behind the same gate, each was the excuse for the other, so the roots kept counting as shut and both fights were broken off. Now only an enemy on the character's own side of the gate is an excuse.

**The walks:** in a lab from `batch1_good_178_t22355`, a save in that very niche, the same `go_to` the Hatchery door arrived (`lab_carry39`, one unstuck try). So the map is fine. The likely reason that it failed in play is that the two enemies stood in the only way out. Not proven.
