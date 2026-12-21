# AI-284: Activating a quest journal did nothing, and the agent kept trying until the run stalled

**AI Play Issue / interaction.** Harness guard in place. Why the journal does not open is still unexplained.

## Problem

Haiku v17bf (`20261219_014722_fd11`, turns 2578-2597) was on the paid "Unfinished Business" contract in Fallen Rock Cave. It activated Brenus Astis' Journal (`00037A69`, BOOK) twelve times from 65 units away, with the journal under the crosshair.

- Each activation stopped after 1 frame as `menu_opened`. The harness then waited once for a pending fade.
- No book menu appeared (`top_menu` 0, frames `t2537`, `t2538`), and the journal stayed on the table.
- The driver saw only `{"action": "activate", "frames": 1}`, so it kept trying. The session ended `stalled`.
- The earlier run v17be (`20261219_012106_c8ca`, t2107-t2114) hit the same journal the same way.

Containers, doors and other books in these runs open normally after the same 1-frame `menu_opened` stop.

## Change

`PlaySession._inert_activation` (`src/vibqa/play/session.py`) refuses an activate when the same target was activated three times since it last worked, and each time:

- no menu opened,
- the target was still under the crosshair afterwards,
- the cell did not change.

The refusal says nothing happened, that trying again will not help, and what may block it: a harvested plant, a quest step, a script, or a companion. It asks the agent to check the journal, talk to the quest giver, or move on.

Replayed on the 25 most recent sessions, it fires only on true repeats:

- this journal (both runs),
- an occupied bed (`20261218_233931_0d79`, also caught by the bed guard),
- an already harvested Viper's Bugloss (`20261219_000153_6723` t326).

## Water: shallow, not the cause

Haiku v17bg (`20261219_020506_668b`) and v17bh (`20261219_021044_3919`) went back to the journal with the guard on. The cave floor there is shallow water. Along the walk, `body.in_water` switched between 0 and 1 while `swimming` and `underwater` stayed 0 (v17bf t2507-t2550). The player was wading, not swimming. The journal is about 47 units above the feet, the height of a slab or table.

A first version of the water hint ("You are swimming ... get out first") used `in_water`. It sent v17bh forward into the cave wall for 35 turns until the run stalled. The water hint now needs `swimming` or `underwater`. A wading agent gets the general refusal instead.

## Remaining question

Why the journal does not open is unknown. It may be a quest script that blocks activation until a later stage or until Maglir is present. It may also be a Viblivion defect. Classify it only after Retail `Oblivion.exe` is checked from the same save at the same journal.

## Game data check (2026-12-19)

In `Oblivion.esm`, the journal's base record `0002A577` is `FGD01BrenusAstisJournal`. It has no script (no `SCRI`), and its `DATA` flags are 0, so it can be taken. Nothing in the record blocks activation, so a Viblivion defect is now more likely than a quest script. The Retail check is still the deciding test.

Haiku v17bn (`20261219_041057_b0b4`, turns 1910-1934) reached the journal a third time. It was refused, then kept edging forward until the run stalled. After six failed tries, the refusal now tells the agent to stop, set the task aside in a plan, and do other paid work.
## Verification

`tests/test_play_retreat_chase.py::test_an_activation_that_never_does_anything_is_refused_after_three_tries`. Live check pending.
