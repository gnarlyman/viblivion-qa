# AI-404: "Put spares in a container", with nothing spare

**Status: FIXED on 2026-12-24.** Storing by kind is seen live, two copies of one thing in tests.

## Seen

- `onward_try_021` read on its card that spare weight was missing most (16 of 100), and on its goals that nothing was spare. It
  read its pack twelve times and went twice between Rasheda's shop and Undertow Cavern.
- `onward_try_022` had everything for Kvatch except the weight. Then the ingredients, tools and training gear go to the storage.
  She went to her crate for that, and "Keep Steel Mace. It is the best or the practice piece of its kind." ended it, four times.
  The rule that keeps training gear in the pack did not know about the last step.
- `onward_try_024` was 19 short with two clubs and two daggers in the pack. Five storing attempts ended as "unconfirmed", with
  nothing moved. Copies in different condition have a row each, and storing gave up at the second row.

## Fix

- Weight is on the card only when something can be stored or sold, or when it is the last thing missing
  (`preparation.view`).
- For the last step only what she wears stays in the pack (`market.stays`).
- Copies in different condition are stored one row at a time (`stash._move_stack`).

## Live

One `stash` of `onward_try_023` put away a mace, the light gear, the alchemy tools and the herbs. `onward_try_024` sold the
daggers, put the clubs in by hand, and was ready for Kvatch some 55 decisions later than it could have been.
