# AI-420: Two small wastes: many short waits while people talk, and one heal in two decisions

**Status: FIXED on 2026-12-24 and seen live.**

## Seen

- `onward_try_032`, decisions 43 to 53, at Cloud Ruler Temple: six waits of 5 seconds while Jauffre and Martin met the Blades. Then
  one `listen` covered the rest. `onward_try_034`, decisions 17 to 22: four such waits on a stool beside Baurus.
- `life_01_029`, decisions 69 and 70: 84 health to restore, and the heal ended after 8 casts of 7 health with half the magicka left.

In 7,370 decisions of the three careers, 16 could have been saved in the first way and about 6 in the second.

## Cause and fix

- The list of actions named `listen` without a word on what it does. It now says so: while people talk or act out a scene, up to a minute
  in one decision. The hint after sitting down names it too (`situation_v1/context.py`, `seats.py`).
- A heal stops after `MAX_CASTS`. It was 8, and is 20 now. Each cast looks for enemies first, so the limit protects nothing (`care.py`).

## Seen live

`life_01_031`, decision 20: one `heal` from 157 to 219 health, nine casts' worth, where it took two decisions before. The better text for
`listen` was not enough: `life_01_032` still waited twelve times for one scene. [AI-425](../AI-425/README.md) settles that in the harness.
