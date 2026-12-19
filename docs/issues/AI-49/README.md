# ~~AI-49 — Loaded doors missing from destination searches~~

_Formerly H-239._

**Harness / QA Runner. Fixed locally, build 135 (`5a9f1a0`).** In `MQ03_halls_01` turn 463 Terra requested `path to Plane of Oblivion` from the [Corridors of Dark Salvation](corridors.png). The first result led back into The Blood Feast. Both direct exits already appeared in the loaded references. Their labels were simply Door. The destination was searchable in the master index, but the survey also removed all already loaded references from static results.

The [live search](../../../src/vibqa/play/vision.py) now checks door destinations. On explicit path queries inside a cell, compare the grid distances of identically named live exits to the same interior or exterior worldspace. Only the first eight results are considered. Ordinary searches and different destinations keep their ordering.

| Exit | Horizontal distance to landing | Estimated path length | Replay rank |
| --- | ---: | ---: | ---: |
| `00085FA5` | 2,941 | 3,897 | 1 |
| `00085FA6` | 2,015 | 11,875 | 2 |

These are offline results from the same observation and cached grid. In automatic recovery `20261215_204604_768f` the driver first pursued the second exit. It eventually used the first on turn 623 and verified the [bridge](bridge.png). This pass predates the search change. A grid connection alone never proves the door is usable.

[Controls](../../../tests/test_play_vision.py) cover duplicate names, other cells, the same exterior world, missing routes, base names that already include the destination, live references ahead of remote matches and non-path queries.
