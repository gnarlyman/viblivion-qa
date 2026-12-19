# AI-264: The guarded attack leaves the shield down while closing in; thin gear

_Formerly H-460._

- **Domain:** Harness / QA Runner & Scripts / AI play combat
- **Status:** Fixed in harness (uncommitted); live check pending.
- **Session:** Haiku v17p `20261218_150939_638e` t75-t102 (death; see [AI-263](../AI-263/README.md)).

## Evidence

The user's point: a level-5 Crusader that cannot beat a boar cannot handle the main quest.

| | Value |
| --- | --- |
| Boar (`FF00118E`, base `00097A17`) | `hp_base` 100 |
| Player | 144 HP, fatigue 190 to 144 (not exhausted) |
| Equipped | Fur Shield (base 2), Fur Helmet (2, hair slot), Arena Light Raiment (10, enchanted; torso, legs, hands, feet), Steel Shortsword. Base armor 14 in total, all light |
| First exchange (t75, `style: guarded`) | 450 frames, 24 steps: 3 swings, 4 blocks, 17 approach steps |
| Damage | 4 boar hits of about 18 HP (140 to 64); boar 100 to 89.6 |

Per guarded exchange after that: 2 swings / 2 blocks (93.9 to 53.7 HP, boar 89.6 to 82.4), 1 / 2
(53.7 to 18.0, boar to 78.7), 2 / 3 (54.0 to 18.7, boar to 71.3).

## Causes

1. **Harness combat:** `skills.attack(guarded=True)` alternates a 0.75 s block with a swing only when
   the target is lined up within `ATTACK_REACH` (140). A boar charges, hits and circles, so most
   steps were `close_in` with no block held, and the hits landed there.
2. **Gear:** every slot was covered (the raiment is a full suit), but weakly: 14 base armor in
   total, less than one Steel Cuirass (15). All of it is light armor, while Heavy Armor (45) is the
   Crusader's better armor skill. An earlier note said legs, feet and hands were bare; that was wrong.

## Fix (1)

`skills.GUARD_APPROACH = 2.5 * ATTACK_REACH`. In guarded mode, an approach step toward a live
hostile within that distance holds the right mouse button (block) for the whole step and does
not hold Run. Farther pursuit still runs at travel speed (`test_pursuit_uses_travel_speed_until_close`).

Tests: `tests/test_play_guarded_feedback.py::test_guarded_approach_keeps_the_shield_up_near_a_hostile`.

## Fix (2)

`apparel.Piece.heavy` reads the ARMO `BMDT` general flag `0x80` (checked: Iron, Steel and Dwarven
set it; Leather, Chainmail, Glass, Elven and Fur do not). `apparel.gaps` reports `bare_armor_slots`
(a helmet in the hair slot counts as head). When Heavy and Light Armor differ by 10 or more ranks
and fewer than half the worn pieces match the better one, it reports `armor_skill_unused` and
`base_armor_total`. It also lists `carried_pieces_for_bare_slots`. `field_leads` attaches it as
`gear`. On v17p's real inventory it reports Heavy Armor 45 unused across 3 light pieces
(`tests/test_play_apparel_gaps.py`).
