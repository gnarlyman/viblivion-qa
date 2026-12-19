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

## Cause found in the next run

Haiku v17bg (`20261219_020506_668b`, model turns 196-217) went back to the journal with the guard on. Its own reasons show it was in the water the whole time (`body.in_water` 1): the journal sits on a ledge about 48 units above it. Every activation came from the water, so the journal never opened. The guard refused correctly, but its hint did not mention the water, and the run stalled again.

Now, after one try that opened nothing while the player is in water, a non-door activate is refused with "You are swimming ... Get out first: go to dry ground next to it, or jump at a low edge, then stand by it and activate."

## Remaining question

Being in the water is the likely cause, but nobody has tested it. Before ruling this a Non-Issue, check on Retail `Oblivion.exe`, from the same save, that the journal does not open from the water but does open from the ledge. If it opens from the water on Retail but not on Viblivion, it is a game issue.

## Verification

`tests/test_play_retreat_chase.py::test_an_activation_that_never_does_anything_is_refused_after_three_tries`. Live check pending.
