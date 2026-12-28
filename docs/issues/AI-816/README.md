**Class:** AI play / harness issue. Not a game issue.

## What happened

Veyra (`batch1_neutral_041`, build 393) met three enemies in Fort Blueblood Halls. At turn 713 she was offered:

> Tactical (...) on Black Bear (199u, Smith #1) **[ISOLATED 1v1 - finish this foe now before reinforcements arrive]** (costs about 13 health)

An Ogre stood 456 units away and a Spriggan 594. The decision model took it at 0.76.

| | |
| --- | --- |
| Foes in the fight, on average | 3.0 |
| Swings | 17 in 7,304 frames (2 minutes) |
| Blows taken | 61 |
| Restore Health potions drunk | 20 (1,120 health) |
| Health | 272 to 83.7, "cornered" |

She killed the bear, had nothing left for the Ogre, and died to it at turn 735.

## Cause

`src/vibqa/play/situation_v1/options.py`:

```python
spatially_isolated = len(hostiles) >= 2 and (
    (primary.dist <= 240.0 and min_other_dist >= 380.0)
    or (state.player.hp_ratio >= 0.55 and (min_other_dist - primary.dist) >= 280.0)
)
```

A gap of 280 units counts as alone. She runs 5.4 to 7 units a frame (`swings.PACES`), so somebody at that pace closes it in about a second. Whether the others are already coming is not asked.

The label then does three things:

1. It says "1v1" to the decision model, which cannot know better.
2. It raises the progress score to 0.94.
3. It leaves out the `OVER BUDGET` warning about several foes (`if over_budget and not isolated_1v1`) and the choice of a guarded fight.

## How often

In the six `batch1_*` sessions 039 to 042 played on build 393 that were checked, the label was on 26 chosen attacks. In **13** of them another living enemy was in view within 1,300 units. Where the fight reported its foes, the average was between 1.1 and 3.0.

| Session, turn | Others in view | Health |
| --- | --- | --- |
| `neutral_041` 334 | Skeleton Guardian 847 | 322 to 123 |
| `neutral_041` 460 to 473 (6 fights) | Spider Daedra 714 to 1,073 | up to 107 lost in one |
| `neutral_041` 675 | Marauder 535 | 330 to 235 |
| `neutral_041` 696 | Marauder Archer 940 | 322 to 297 |
| `neutral_041` 713 | Ogre 456, Spriggan 594 | 272 to 84 |
| `knight_039` 156 | Ruma Camoran 554 | no loss |
| `knight_040` 6 | Black Bear 695 | 308 to 169 (with AI-811) |
| `knight_040` 10 | Spriggan 873 | 152 to 83 (with AI-811) |

Most of these fights were won. The label is wrong as a fact, and it costs most when she is hurt or the others are strong. Whether she would have lived at turn 713 with the true picture is not known: she was already hurt and had tried to get away.

## Possible fix (not tried)

Call a foe isolated only when the others need clearly longer to arrive than the fight takes, or do not come (the shim reports whom an enemy is after and whether it has a way to her, AI-369). Until then say how many others there are and how far, and keep the budget warning.

`tests/test_situation_v1.py` (about line 1456) expects the label in a split of this kind and would have to change with it.

## Evidence

`E:\ViblivionQA\ai_sessions\batch1_neutral_041`: `events.jsonl` turns 709 to 735, `situation\choices.jsonl` turn 713.

Related: AI-360, AI-369, AI-811.

## Seen again: she died in the very fight that was called a 1v1

Urzara, `batch1_knight_042` (build 393), Serpent's Trail:

| Turn | Label | Others in view | Result |
| --- | --- | --- | --- |
| 712 | "ISOLATED 1v1" on a Mountain Lion, 690 units | Pale Pass Ogre Stonewrecker 1,062 | 2.3 foes on average, 283 to 216 health |
| 721 | "ISOLATED 1v1" on a Timber Wolf, 207 units | Black Bear 616, Spriggan 750 | 2.4 foes on average, 72 blows taken, 5 potions, **dead** from 248 health |

At turn 721 the gap was 409 units, so both parts of the rule held (`primary.dist <= 240 and min_other_dist >= 380`, and a gap of 280 or more with 78 percent health). She had just retreated twice from the same three foes to pull them apart, and the label told her that this had worked.

## Second part: enemies behind the door (2026-12-27)

`batch1_knight_046` (build 397, with PR #90 loaded) died of the same mistake in another form. At turn 58 Urzara went through the Stone Door into Serpent's Trail with a Minotaur 69 units and a Will-o-the-Wisp 282 units behind her. At turn 59 the only enemy in view was a Black Bear, and the choice read "ISOLATED 1v1 PURSUER, finish now instead of cycling back into pack". The others came after her, the fight counted 3.7 opponents, and she went from 182 health to 0.

In 183 recorded door passages with enemies about, 42 of 66 within 150 units came after her, and 43 of 84 between 150 and 300.

PR #95: the card names who was behind her and is not here yet. Within 300 units they take away the "ISOLATED" label and count in the budget.

The first part has been seen at work in live play twice: "NOT ALONE: Rat 754u" and "NOT ALONE: Pale Pass Ogre Rocksmasher 368u".
