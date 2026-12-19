# ~~AI-42 — First menu click could miss and healing could stop on the closing fade~~

_Formerly H-232._

**Harness / QA Runner. Fixed locally, build 135 (`5a9f1a0`).** The play driver used relative mouse movement from an uninitialized sample. The first menu after a load could report `[0, 0]` while displaying the pointer in the center of a 640 × 480 frame.

## Evidence

* `MQ03_terra_04` records 341–342. The cursor was [visibly centered](before.png). The driver requested Cold Touch at (196, 127) and landed at [(516, 367)](miss.png). The spell did not change. At record 389, moving from a known cursor selected the [correct row](later.png). The separate operator control `QA_cursor_01` also reached [the intended row](control.png) from the visible center. It earned no quest credit.
* On the same campaign attempt, records 614, 618 and 623 ended healing at 66 HP. The samples on returning from the magic menu showed a fade lock and less magicka than the 15 needed for a cast. A brief transition repeatedly consumed model decisions.
* In `MQ03_terra_05` record 79 a one-count move with no click revealed (321, 241). Record 80 [selected Cold Touch](selected.png) at (196, 127), confirmed by the selected spell `000A97EF`. Record 104 shows 80 → 54.599 magicka. The driver defeated both scamps and reached Rending Halls. The trace does not isolate the effect of a single change on combat.

## Controls

[Menu selection](../../../src/vibqa/play/skills.py) checks that the sampled menu and row still match, including equipped state. [Tests](../../../tests/test_play_combat_magic.py) reject unresolved coordinates, changed menus and changed rows before clicking. [Recovery](../../../src/vibqa/play/care.py) gives the closing fade at most ten six-frame checks without input. [Tests](../../../tests/test_play_care.py) cover a clearing fade, persistent lock, danger and a different menu. The fade branch has synthetic coverage. The live retry exercised cursor resolution.
