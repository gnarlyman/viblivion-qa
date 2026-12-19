# AI-268: The agent fights sword-only while its spells hit five times harder

_Formerly H-464._

- **Domain:** Harness / QA Runner & Scripts / AI play combat
- **Status:** Harness fix in place; live check pending.
- **Session:** Haiku v17w `20261218_165156_0854` (dead, t1112).

## Evidence

At t927, `attack` with style `guarded` against Timber Wolf `FF0012B2` (`hp_base` 60):

- About 30 steps, only 2 swings. Each swing took about 3.1 health (60 to 56.9 to 53.8).
- Six bites of about 13 HP landed, mostly during `close_in` steps while chasing the circling wolf.
- The result was 144 to 68 HP for 10% of the wolf.

Its spell book: Cold Touch (FRDG 15, touch), Shocking Touch (SHDG 10, touch), Flare (FIDG 6,
target), Absorb Health, and the Star of the West power. Style `guarded` never casts, and the
harness hints (`retreat_failing`, AI-264) recommended `guarded`.

## Change

`PlaySession._spells_hit_harder` runs after each attack with swings and no casts. It computes
`lost_fraction * hp_base / swings` and looks for a known damage spell (fire, frost, shock or damage
health, touch or target) of at least twice that. If it finds one, the result carries
`spells_hit_harder` with the sword's damage per swing, the spell and its damage, and the hint to
use style `auto`, which casts damage spells while magicka lasts.

Test: `tests/test_play_retreat_chase.py::test_v17w_sword_damage_is_compared_with_known_touch_spells`.

## Live check 1: Haiku v17y (`20261218_171711_2ea2`), partial

- t377: guarded exchange, 144 to 69 HP for about 15% of the wolf. `spells_hit_harder` reported the
  sword at 2.3 per swing against Cold Touch at 15.
- t432: Haiku switched to style `auto`. One Cold Touch took the wolf from 50.9 to 40.9 for 25 MP.
  Haiku lost 13 HP to a bite during the recovery step.
- But `fight_odds` still added up the sword losses (88 HP for 32%) and said "Break off now". Haiku
  went back to retreating. It later fought a second wolf guarded at 60 HP and died.

Follow-up change: the fight ledger now resets when the method changes (melee and magic are
judged separately). Test: `test_v17y_switching_to_spells_starts_a_fresh_fight_record`.
Timber Wolves (`hp_base` 60) around Bruma are hard for this character even with spells.

## Follow-up: guarded casts damage spells (DeepSeek v15bb)

DeepSeek v15bb (`20261218_185342_52e7` t69), at level 5 with 148 HP and 88 MP, fought a Timber
Wolf (health 60) with style guarded to train Block. In 10 seconds it got 3 swings with a Steel
Shortsword (3.6 damage each) and lost 52 HP for 18% of the wolf. It carried Cold Touch (15). It
fled toward Anvil and the wolf killed it at t96.

- `care.attack` prepares a damage spell for `guarded` as well as `auto`, and passes it with
  `guarded=True`.
- While a touch cast recovers, guarded holds the block (`touch_recover` with the right button),
  so Block still trains.
- Updated the `spells_hit_harder` hint and the driver prompt to say this.
- Test: `test_guarded_touch_casts_and_holds_block_while_the_next_cast_recovers`.
