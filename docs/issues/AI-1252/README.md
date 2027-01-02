# Whoever ends the talk with a greeting is not asked again

**AI Play Issue.** Raw incident #708 (`batch1_neutral_229`, steps 458-507).

## What happened
Veyra had won an Arena match and asked Owyn for the next one (`ask`, topic "Ready for a Match"). Owyn paid out in
the greeting, and that greeting ends the talk, so the step ended `greeting_only` with nothing asked. Veyra took it
for "no new match", ran against the Red Room Gate (three walks `gate_refused`, two uses `says_the_same`), left for the
Dark Brotherhood Sanctuary in Cheydinhal, came back, and got the match at step 524, 279 s later.

## How often
Six careers, sessions of the last five days: 75 `ask` steps with a topic ended `greeting_only`. 13 of them were
winners in front of Owyn who got on with a later `ask`, after 37 to 279 s. When Elara asked again within 10 s
(`batch1_good_223`, steps 625 and 627) the next match was there at once.

## Fix
`talk._ask`: when the greeting alone has ended the talk, and a topic was asked for or the greeting brought gold,
they are spoken to once more, and only once.

## Seen beside it, not changed
- The black door of the Sanctuary asks for a password Veyra cannot have without a murder. Its only answer is to
  walk away. A refusing door is forgotten as soon as she leaves its place (`told._refusal_active`, same cell only), so
  she went to it twice in a row (steps 490 and 507). Seven uses in four sessions.

## Correction and state
The count above is 15 winners who got on with a later `ask`, not 13 (14 ended `closed`, 1 `done`; 37 to 279 s).
Merged as [#562](https://github.com/gnarlyman/viblivion-qa/pull/562), not yet seen in a live career.

## Seen live (2027-01-01, evening)
`batch1_knight_235`, step 432: one `ask` with "Ready for a Match". Owyn paid for the last match ("Here's your gold"), she
spoke to him again at once, and he gave the next match. The step took 6 s, both greetings are in the result.

**2027-01-02, raw incident #751 (`vanilla_new_good_068` steps 606-625):** the same place, no real loop. Two matches were won just before (steps 572, 594), and the next one went on at step 626. Between two plans (14 s) she took 18 steps that could lead nowhere: store spare gear at Frostcrag Spire (4 surveys, 5 `travel`) and "Corruption and Conscience" (4 surveys, 3 `travel`). Each `travel` said "every way out of here is locked: Door 00091B75". **Open (`rt_play/pilot.py`, agy):** once a `travel` has ended "no_route" because every way out is locked, no errand or quest that lies elsewhere should be offered until a door opens or a foe is dead.

**Raw incident #751 resolved (2027-01-02):** merged as [#582](https://github.com/gnarlyman/viblivion-qa/pull/582) (`dd209c1a`). Once an action ends `no_route` with `"every way out of here is locked: ..."`, `RtPilot` suppresses off-site `prepare_*` errands, off-site `stash_chore`, `gather_now` (with no local plants), off-site quest leads, and non-plan off-site `survey` rows until a door unlocks/opens, a foe dies, `levers.locked_in(session)` clears, `doors_off` shrinks, or the cell changes (tracking `last` signature so stale `no_route` results cannot re-arm after unlatching). Verified with `pytest -q tests/test_play_architecture_guard.py tests/test_rt_play*.py` (`530 passed`) and `ruff check` (`All checks passed!`).
