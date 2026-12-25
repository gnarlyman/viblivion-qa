# AI-506: her weapon broke and she fought on with bare hands

**AI Play / Fighting** · fixed in `src/vibqa/play/immunity.py`, `duel.py`, `loot.py`

## What happened

Gear at 0 percent falls off by itself. A fight only noticed that afterwards. In the 220 newest sessions six fights went on
without a weapon:

| Session | Looks bare-handed | Other weapons in the pack |
|---|---|---|
| `onward_try_023` | 1,596 | Silver Shortsword, Club |
| `life_01_048` | 792 | none |
| `onward_try_017` | 679 | Silver Shortsword, Steel Mace, Club |
| `life_01_019` | 116 | Silver Shortsword, Steel War Axe, Club |
| `life_01_025` | 29 | Silver Shortsword, Steel War Axe, Club |
| `shara_after_041` | 18 | her katana, Witsplinter, Steel War Axe, Club |

`life_01_048` struck 116 times at three zombies in Bleak Flats Cave and came out with 70 of 267 health.

## Fix

- The moment her hand is empty she draws the best whole weapon left, through the inventory, which stops time. Against a ghost or
  a wisp it has to be one that hurts them.
- With none left the fight ends with "Your weapon broke, and nothing else in your pack hurts this enemy", and she decides. One
  that a last blow would kill is still finished.
- With only one weapon she takes a second one-handed one from bodies and chests: up to 20 in weight, and at least 60 percent of
  the damage of hers. The selling rules already keep the best and the weakest of each kind.

## Checked in the game

In all six replays of that fight (`zomb_a1` to `zomb_c2`) the weapon broke in the end, and the fight stopped with the new message.
She had no other weapon there. Drawing another one was not seen in the game yet.

Tests: `tests/test_duel_chase.py`, `tests/test_play_immunity.py`, `tests/test_play_loot.py`.
