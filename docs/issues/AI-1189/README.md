# After a death the old plan runs on until the new one is there, and leads straight back to the killer

**Class:** AI play (harness), `rt_play/pilot.py`. Not a game issue.

## What happens
A session that goes on after a death restores the plan of the saved moment and orders a new one ("she goes on from an earlier save. You died: ..."). The new plan takes 8 to 15 seconds. Meanwhile the old plan's next step is carried out, and that plan led to the death.

`vanilla_new_evil_074` is the clearest case. New plan, asked for at turn 0, taken over at turn 3 (11.8 s later):

> "Havilstein has killed us twice. Postpone the assassination until better protected and supplied. [...] Avoid the mountain until ready."

By then, turns 0 and 1 had been "NEXT STEP of the plan: travel Gnoll Mountain" and the map journey. Veyrala stood beside Havilstein and died eight decisions later: the third death to the same man (072, 073, 074).

## How often
All sessions of the six careers since 2026-12-31 that began after a death and whose files are complete: **43 of 43** took one to ten steps before the new plan came, most of them on the way back. Dead again soon after:

| session | killed before by | steps on the old plan | dead again after |
|---|---|---|---|
| `vanilla_new_evil_056` | Pale Pass Ogre Rocksmasher | travel "Lifting the Vale" | 9 |
| `vanilla_new_evil_065` | 2 Clannfear, Darkfathom Cave | travel "Whom Gods Annoy" | 20 |
| `vanilla_new_evil_070` | Fallen Rock Cave | travel "Unfinished Business" | 6 |
| `vanilla_new_evil_073`, `074` | Havilstein Hoar-Blood | travel "Gnoll Mountain" | 15, 8 |
| `vanilla_new_good_036` | 2 Clannfear, Chaos Stronghold | travel "Rending Halls" | 23 |
| `vanilla_new_good_040` | Brown Bear, Frostfire Cave | travel "Tears of the Savior" | 9 |
| `vanilla_new_good_044` | 2 Dread Zombies, Howling Cave | travel "Necromancer" | 25 |
| `vanilla_new_knight_023`, `025` | Test of Courage | travel "Element of Perception" / the same door | 27, 27 |

Repeated in a lab (`lab_prof1`, from `vanilla_new_evil_072_t03124`): the same old step, the same journey.

## Why #487 (AI-1182) does not catch it
`_steps_away_from_loss` needs the repeated-loss wording and compares the place of death with the step's target. Here the target is Gnoll Mountain and the deaths were "Near Fort Caractacus" and "Near Plundered Mine". Names cannot settle this. The new plan can, and it is only ten seconds away.

`_too_soon` is about the same question, but covers only the action `fast_travel`. These journeys are `travel` with a survey row, taken by `onward`.

## Proposal
After a loss the first plan is waited for, as `_await_news` already does for `MOVED_ON`: the game is held, nothing is lost, no new timer. One condition in `_news_to_come`: the wish that `restore` sets after a loss counts like `MOVED_ON`. The old plan stays as it is for the case that the planner fails.

## A second gap, seen in `vanilla_new_evil_076` (code with #487)
The restart said "You died: Near Gnoll Mountain [...]. That makes 2 times. Leave this place for later", so `_steps_away_from_loss` was asked. The step "travel Gnoll Mountain" stayed all the same, and was carried out at turn 1. `place_names` holds "near gnoll mountain", and that is not part of "travel Gnoll Mountain". The word "Near" is ours, added for places out of doors. It must go before the comparison.

## Fix (2027-01-01, PR #491, `94697abf`, unverified live)

Merged [PR #491](https://github.com/gnarlyman/viblivion-qa/pull/491) (`94697abf471f636cd2319fd212083b92872d4dbf`):
- `src/vibqa/rt_play/pilot.py`: added `AFTER_A_LOSS` / `_urgent_plan_reason(why)` and updated `_news_to_come` + `_await_news` so the game holds on turn 0 for the first replacement plan after a loss (falling back to the restored old plan on failure/timeout, no hold without a loss or with a menu open). Also stripped leading `"near "` in `_steps_away_from_loss` so `"Near Gnoll Mountain"` matches `"travel Gnoll Mountain"`.
- `tests/test_rt_play_commitment.py`: added 4 regression tests (post-loss hold, planner error/timeout fallback, no hold without loss/with menu open, `"Near "` prefix stripping).
- Verification: `ruff check src tests` passed; 8-file `test_rt_play*.py` suite `498 passed, 1 warning in 10.26s`.
- No games, WebUI, or chat services touched.
