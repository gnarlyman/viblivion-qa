**Missing ability (AI play, combat).** Raw incidents 160 and 162, `batch1_knight_165`, The Fringe, build 408.

**Seen:** Urzara bought an Iron Bow, put on 20 Gatekeeper Bone Arrows and attacked the Gatekeeper three times. Each fight was fought with the Ebony Dagger (`fought_with`), 630 of 630 health left on the Gatekeeper, which heals back faster than a dagger hurts it.

**Cause:** nothing in the harness can shoot. The duel (`play/duel.py`) only knows blade, shield and spells, and changes a worn bow for the best blade. The planner is never told, so "wear the bow, then attack" looks like a good plan and cannot work.

**Who needs it:** every character with Marksman, whoever stands on a ledge out of reach, foes that must be weakened before they arrive, and quests that hand out special arrows.

**Wanted:**
1. A shooting way of fighting in the combat layer: draw, aim with the drop of the arrow and the movement of the foe, loose, back off, change to the blade when the foe is at arm's length.
2. It is chosen by numbers (damage per second of each weapon against this foe, arrows left, distance, whether it can reach her), not by the name of a foe.
3. Until it exists the planner has to be told that she cannot shoot.
