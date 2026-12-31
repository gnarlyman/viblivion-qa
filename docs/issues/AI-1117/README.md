# A trip to a person who answers with a question never counts as done

**Domain:** Harness / AI play (`rt_play/pilot.py`, `_judge`; owner Team 1). Not a game issue.
**Found by:** reading `vanilla_new_good_043` (Brienne, Anvil), turns 75â€“98, next to incident #393.

## What happened
Plan step: `travel Velwyn Benirus`. Brienne reached Velwyn, `onward` asked, and Velwyn offered "Yes, let's continue." / "No, wait here a moment." The step stayed open, so the same walk and talk came again: six times in 24 turns. The first three answers were "Yes", the last three "No, wait here", which stops the escort.

## Cause
`travel` is in `FOLLOWED`, so `_judge` looks at the last end of the chain. That was `ask -> choice`. "choice" counts as done only when the step has a `topic`; otherwise it is `INTERRUPTED` and only raises `step.cut`.

## Proposed fix
In `_judge`: `end == "choice" and (step.action.get("topic") or step.action["type"] in GOES and self._spoke)` counts as done. The character has arrived and has spoken to them.
