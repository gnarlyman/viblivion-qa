## What happens
`vanilla_new_knight_056` ended by an error at step 834, in Fanacas, right after a won fight: `KeyError: '00000192'` in `recharge._Work.fill`. The career went back to the last checkpoint and lost about 290 turns.

## Cause
What she knows of her filled soul gems (`saved_souls`) is read anew from every save. It changed while the recharge menu was open, and the gem was no longer named. `fill` asked three times during one use, so the gem looked "used" and its worth was missing.

## Fix
`fill` reads the gems once, before it opens the list, and counts and values by that.
