# The pillar of Vahtacen: a cheap spell did not count, and a failed row of four was called done

**Domain:** AI play (harness). Not a game fault.

`batch1_neutral_230` (Veyra), steps 829-861, incidents #722 and #725. "Vahtacen's Secret" stands at stage 37; the pillar `0004CDE9` opens to fire, frost, damage magicka and fortify magicka, in this order. A wrong one sets its count back to 0 (`MG10GiantColumnSCRIPT`).

## What happened
1. The Flare left the hand (`act` 2), but its magicka was back at 250 before the look 120 frames later. `quest_uses.throw` said `cast_unconfirmed` and the row ended after the first spell. This happened on each of the first tries.
2. On the last try the first Flare was not counted either, and a second one followed. The pillar took the second as wrong and went back to 0, so the other three were wrong as well.
3. The harness looked only for lost health. None was lost, so it reported `cast`, and `quest_things_used` kept the pillar as done. The save made three minutes later still has stage 37.
4. Three single-use scrolls were spent: `000888E8`, `00088884` (2 left), `00008874`.

## Fix
- A spell that is seen to leave the hand counts as cast, whatever the magicka says.
- While the game shows where the quest stands, that decides whether the thing is done, not the stored note. After a row that moved nothing the outcome is `cast_unconfirmed` and says that all of them have to strike again.

## Open
- Veyra needs new scrolls or spells for frost damage and fortify magicka. Whether the reliquary `00099B2C`, behind the hidden door `00099B1D`, still has some is not checked.

## Seen live
Veyra, `batch1_neutral_231` step 306: one `cast` gave the pillar Flare, Winter's Grasp, Major Sever Magicka and Elevate Magicka; step 307 shows "I've solved the puzzle of the pillar, opening up more of the ruins of Vahtacen." Three sessions had failed there before.
