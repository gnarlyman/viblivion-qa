# AI-414: The potions she brewed had no name, so the storage refused them

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`life_01_026` had everything for Kvatch but 1.15 of spare weight. She put her tools, herbs and training gear in the sack at the guild. Then
she wanted to add six Fortify Health potions, and the answer was "Choose a known inventory or stash item". She tried to sell them to Sabine
Laul, who buys no potions, and then went looking for another way: 11 decisions.

## Cause

A home-made potion gets an ID of its own, and only the save knows its name. `consult` and `sell` looked there, the storage did not. The bulk
deposit before Kvatch also left out these potions, though she never drinks them.

## Fix

- The name of a brew comes from the save everywhere (`PlaySession.name_of`).
- The bulk deposit takes the brews she never drinks after the tools, herbs and training gear, until there is room enough. Healing
  and magicka potions and cures stay with her. So do two different brews of the same name, because the menu shows them alike.

`to_pack` in `src/vibqa/play/market.py`. Tests: `tests/test_play_market.py`.

## Checked

`life_01_027` put six Fortify Health potions in the sack in one action. With 105 of spare weight she was ready, and went on to Kvatch
after three decisions.
