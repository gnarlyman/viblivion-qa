# {ID}: Nobody uses the sigil stones they carry

**Domain:** AI Play / Gear. Asked for by the user on 2026-12-28.

## What happens
Every closed Oblivion Gate gives a sigil stone. Used on a weapon or a piece of armor or clothing it enchants it for good, for nothing, and the more so the higher the level it was won at. No code knows of it. On 2026-12-28:

| Character | Stones in the pack |
| :--- | :--- |
| Urzara | 6: Transcendent `00041FFD`, `00042087`, `0004209A`, Ascendent `0004201A`, `00042050`, Latent `00041FFB` |
| Elara | 8: Transcendent `00042063`, `0004209B`, `00042051`, `00041FBB`, `00041FAF`, `00041FFD`, `0004201B`, Latent `0004206D` |
| Veyra | none at the moment |

## What the game does (`SigilStoneMenu.cpp`, `RepairMenu.cpp`)
- Each of the 150 stones has an effect for a weapon and one for what is worn.
- It takes only things without an enchantment. A name has to be typed.
- The piece is replaced by a new one of its own form, in full condition and not worn. The stone is gone.
- It does not open in combat or on a horse.

## Wanted
One action of the harness for every character and driver: choose stone and piece from the game's data, enchant, put the piece on again. What is made must stay known as armor or weapon: worn, repaired, never sold.
