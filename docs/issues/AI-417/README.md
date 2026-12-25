# AI-417: On the way to Kvatch she took everything out of her own sack again

**Status: FIXED on 2026-12-24 and seen live.**

## Seen

`life_01_027` put her alchemy tools, herbs, spare weapons and potions in the sack at the Fighters Guild of Chorrol, so that she had 100
of spare weight for Kvatch. The next part, `life_01_028`, began beside that sack. Its first walk to the door took all of it along:
"took on the way: Club, Steel War Axe, Novice Alembic, ... Fortify Health 6".

## Cause

What is hers, where she has searched, and what she could not reach is one record, kept with each save. It was only read, updated and saved
in the parts that prepare her, and in her own life. In a quest part (the amulet, Kvatch, Martin, Weynon Priory) there was no record, so the
sack was just another sack. The parts after that also began without one.

## Fix

The record is read, updated and saved in every part of a career: `stash.keeps`, used in `src/vibqa/play/session.py`.

## Checked

- `tests/test_stash.py`: in a quest part the sack counts as her own.
- `life_01_029` started for Kvatch again from `life_01_027_t00023`, beside the sack. It left the basement and the guild without taking
  anything, and stood at Kvatch after ten decisions.
- `onward_try` had lost its record the same way: three chests of her own (one with 153 things) and 336 searched places in the save
  `onward_try_024_t01405`, and nothing in the saves of the amulet part that followed.

## Restored by hand

`onward_try` got its old record back when its own life began: the `stash` block of `onward_try_024_t01405` was put into
`onward_try_032_t01136/node.json`, together with what was searched since. The file from before is beside it as `node.before_stash.json`.
