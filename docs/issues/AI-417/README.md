# AI-417: On the way to Kvatch she took everything out of her own sack again

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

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
- `life_01` starts for Kvatch again from `life_01_027_t00023`, beside the sack. The result will be added here.
