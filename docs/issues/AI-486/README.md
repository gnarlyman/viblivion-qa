# AI-486: Charm scrolls are not used

**Status: FIXED on 2026-12-24 in code and tests, seen in a replay.**

## Seen

Kud-Ei gave `life_01_038` scrolls of Beguile (Charm 30 points for 20 seconds) for Soris Arenim. It chose `charm` three times (decisions 325,
345 and 369) and heard "unavailable". It paid him instead.

## Fix

With no charm spell or power ready, `charm` takes the strongest charm scroll in the pack. What costs nothing still comes first. A chosen
scroll takes the place of the selected spell, and the list of spells then counts as incomplete, so `charm` selects the old spell again
afterwards.

## Replay

`charm_lab_3`, from the save before the talk with Soris Arenim (`life_01_038_t07893`): `cast`, 4 scrolls before and 3 after, the healing
spell selected again, and his answer was "As much as I like you, friend". The two runs before it (`charm_lab_1`, `charm_lab_2`) had stopped
at "selection_changed", which led to the second part of the fix.

`care.py` (`_charm_scroll`). Tests: `tests/test_play_care.py`.
