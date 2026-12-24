# AI-388: she left the battle for the castle to sell a spare cuirass

**Status: FIXED on 2026-12-24, seen live.** `shara_after_026`, decision 1: "The knight is at full health, and
finding the Count is the next step in the Battle for Castle Kvatch." She stayed for 32 decisions, through a lost fight in the
Great Hall, and killed the three Flame Atronachs one at a time.

## Seen

- `shara_after_025`, decision 26. She had raised the gate, won the courtyard and followed Savlian into the Great Hall of Castle
  Kvatch, with 219 of 219 health and sixteen hammers. There she turned round for Chorrol: "Castle Kvatch can wait. Selling spare gear
  in Chorrol frees pack space without risking the last major gain before Strength is ready."

## Cause

Two things on her card said so, and the quest was only third.

- The goal "Spare carry weight, 48/50" was open, with a list of what to sell. `ready_for_a_hard_fight` was false for the same two
  pounds.
- The card for the level: "This level is almost over. Do not fight with the sword or take hits in heavy armor before that."

The goals were ranked the same wherever she stood. Errands and the plan of a level are for the time between quests.

## Fix

- `play/afoot.py`: a quest is under way when its journal moved since she was last in a city, and she is still out there. It comes
  first then, with its entry. Whatever means a trip waits, and the card for the level tells her to fight as the quest needs.
- It ends in a city. It gives way when she died there at her present level, when shield or sword are broken with no hammer left, and
  after 50 decisions without a new entry.
- A quest that was only added out there does not count. Neither do the parts of the main quest that `career` plays by itself.
- Room in the pack is no longer part of being ready for a hard fight, once the siege is over.

## Checked

- Over the recorded sessions of three careers it names The Path of Dawn, The Siren's Deception, The Desolate Mine, Anvil
  Recommendation, A Rat Problem, The Unfortunate Shopkeeper and The Battle for Castle Kvatch, each from its first step in the field to
  the next city. In `shara_after_025` it would have named the battle from step 35 of 770 on.
