# {ID}: Staffs are not recharged, and Azura's Star is not known as a filled gem

**Domain:** AI Play Issue (harness). Not a game bug. Asked for by the user after AI-900: whoever wants to use a staff should recharge it, with filled soul gems or Azura's Star.

## Before
AI-898 filled only the blade. A staff stayed empty for good, and was sold. A soul that the character had caught (Soul Trap, Azura's Star) looked like an empty gem, because the filled one has the same ID.

## Fix
- A carried staff is recharged when a shot does more than a blow of the best blade, or when it is in hand. The strongest staff comes first.
- The blade goes first, and the greatest soul stays for it.
- A staff that a soul in the pack is meant for is neither sold nor dropped.
- The save tells the souls in gems that the character filled (extra data `0x2F`), Azura's Star (`00000193`) among them. The Star is not used up.

## Evidence
Game lab `labstaff_1` (build 404, from `batch1_neutral_110_t04936`): Greater Staff of Fire 140 of 3,200, two souls of 800 used, the grand soul of 1,600 kept.

## Open
- Azura's Star and gems filled with Soul Trap are tested with made-up data only: no character has one yet.
- Nobody casts Soul Trap to fill gems, buys filled ones, or pays for recharging.
