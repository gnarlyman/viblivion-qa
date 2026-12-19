# ~~AI-39 — Missing outdoor paths after crossing a portal~~

_Formerly H-229._

**Harness / QA Runner. Fixed locally on build 135 (`5a9f1a0`).** The first outdoor map was the only exterior pathgrid available. A portal between two exterior maps also bypassed the interior transition check, so no arrival checkpoint was scheduled.

## Reproduction and control

Use the clean `find_heir` goal and Terra with no driver images. The player reached Kvatch by ordinary fast travel from `MQ02_terra_04_t00193`. Inside the Oblivion Gate, the tower survey in `MQ03_terra_01` turn 661 returned `path: unknown`. Direct movement repeatedly met the [War Gate](war-gate.png). Another approach entered [lava](lava.png) and the character died. Automatic recovery `20261215_191713_a784` hit the same obstacle from the latest save outside the portal. The operator stopped that attempt for the navigation retest.

## Retest

From the same `MQ03_terra_01_t00521` checkpoint, `MQ03_terra_02` created `MQ03_terra_02_t00010` inside the portal. Cache v3 contains Tamriel and 58 other graphs, including 1,304 points in worldspace `0001D0BC`. Turn 13 returned a route to The Blood Feast around the west side. After fighting and speaking with Ilend, the driver surveyed again. At turn 296 the player was [past the War Gate](island.png) at roughly (−4593, 4771, 102). No navigation coordinates, gate identifiers or quest markers were supplied to the driver as instructions.

The [graph tests](../../../tests/test_play_navgrid_interior.py) place identical coordinates in separate worlds and resolve a cross-cell link before and after caching. [Portal controls](../../../tests/test_play_world_map.py) exclude ordinary exterior cell crossings and unknown cells.

## Yielding during danger

In the original traversal, movement continued for 407 frames after a damaging fall. Replaying the physical samples through [the hazard check](../../../src/vibqa/play/danger.py) identifies a steep drop into swimming on row 740 at frame 13897, with 100 HP. The first loss followed 11 frames later. Walking toward either a reference or a position now yields on that transition or a sudden health loss. Ordinary wading and swimming remain available. The revised run also [reported damage outside melee range](../AI-32/README.md). This does not establish that an escape after falling into lava is possible.
