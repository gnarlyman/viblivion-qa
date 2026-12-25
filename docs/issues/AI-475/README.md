# AI-475: Nobody remembers what a quest costs

**Status: FIXED on 2026-12-24, seen live.**

## Seen

Velwyn Benirus sells his manor in Anvil for 5,000 gold. `onward_try` and `shara_after` went to him 17 times in nine sessions and never had
the money. Four times they said "Yes, here's 5,000 gold." all the same. `onward_try_043` answered "Not right now." at decision 82 and set
out for him again at decision 105.

## Cause

The journal goes on saying "I should question him further to see how much he wants for it". The price stands only in the answer she can
choose, and nothing kept it.

## Fix

The game's own script of an answer says how much gold it takes: 57 answers of 92 belong to a person with a name.

- The choice in the menu shows the price and what she carries.
- The price stays with the quest until it was paid. The goal and the journal show it, and a quest she cannot pay for goes to the end of the
  list.

Live: `onward_try_044`, decision 11. The choice said "5,000 gold. You carry 1,782, too little". She declined, and the manor went to the end
of the quest list.

`dialogue_gates.py`, `sought.py`, `tracker.py`, `session.py`. Tests: `tests/test_play_dialogue_gates.py`, `tests/test_play_sought.py`.
