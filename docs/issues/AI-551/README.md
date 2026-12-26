# AI-551: Errands that made no sense around the smith

**AI Play / Gear, `rt-play`** · fixed. The smith is checked in the game, the plan steps in tests only

Found by going through `rt_shara_07` second by second.

- **Hammers for an enchanted sword.** The run began with "repair, the worst at 13 percent". That was Northwind, which no hammer of hers mends. It clicked
  for 18 seconds, found nothing, and was sent to do it again later. "Repair" is now offered only for what hammers can mend.
- **The smith did not mend it either.** With hammers in the pack she paid a smith for cheap pieces only, so he left Northwind at 13 percent for 140 of her
  4,203 gold. For an enchanted piece she now pays up to a third of her gold when it is badly worn. The same goes for her best sword when it is in pieces.
  In `smith_lab_1` one talk with Varel Morvayn mended all four pieces.
- **The smith was always in Chorrol.** The card sent her to Rasheda there, also from the street in front of the smith in Anvil. It is the nearest one now.
- **Steps done in another way stayed open.** The sword was mended by hand, and "repair" was still the next step of the plan. She also asked Thaurron twice
  within a minute. A step is now closed when what it is for has happened: nothing left to mend, the thing is bought, or the person has told all they had
  and the journal has not moved since.
- **She left the shop while its plan was being written.** Sonnet wrote "buy the Dwarven Greaves", and she closed the shop meanwhile. Then she went out of
  the city, back in and across it to the smith again, 30 seconds for nothing. With better armor for sale she now waits for the plan before she goes, 12 seconds
  at most. The game stands still in a shop anyway.

Tests: `tests/test_rt_play_life.py`, `tests/test_play_shop.py`, `tests/test_play_world.py`.
