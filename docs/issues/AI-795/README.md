# AI-795: Kept from a balcony a hundred times, because the map had no floor there

**Type:** AI Play / Navigation. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), played. Found on 2026-12-27 in `fall_lab_4` and `fall_lab_5`, The Blood Feast (`0001D0C8`). Only in uncommitted code, no career ever ran with it.

**Seen:** two of three copies stood on the walkway at (-555, -379, 2994) and could not get to the Runed Portal `000C529F`, 230 units away. The edge guard stopped them 101 and 109 times.

**Cause:** the balcony before that portal (`CitadelBallconyStandard02Anim`) comes down once the Sigil Stone is taken. What can move is left out of the map on purpose, so there was no floor. The guard used to look 1,500 units down, found nothing there either, and took that for "not known". Since AI-789 it looks 10,000 units down, found the bottom 2,240 below, and took the balcony for an abyss.

**Fix, for every character:** the edge guard counts what can move where it stands until somebody uses it. The search for a way keeps its map without it. At the edge where `fall_lab_3` died nothing changes: 1,915 to 1,993 units, in the same directions.

**Played:** `fall_lab_7`, `_8` and `_9` walked over the balcony to the portal without a stop there.

**Code:** `nif.py`, `solid.py` (`rest`), `edges.py`. **Tests:** `tests/test_play_edges.py`.
