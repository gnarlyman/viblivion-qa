"""Whether a heal or a blow gets her further in a fight.

Both take about the same time. A blow brings the end nearer, and each point of an enemy's health costs
her some of her own, at the exchange of this fight so far. So a blow is worth what it spares her, and a
heal what it gives.

Measured in 2,968 recorded fights, by her health and the enemy's four seconds later: the smallest heal
is worth 7, the blows of the same fights 13 to 18. With magicka for no other, one character cast five of
them at a Daedroth that three blows would have ended, and lost.

A strong heal is worth 24, and blows are worth more than that in some fights. But below 30 % health those
who struck came near death in 61 % of them, and those who healed in 9 %. So only the smallest heal is
asked this.
"""

from __future__ import annotations

from typing import Any

PRIOR = 1.0  # health dealt per health lost before a fight shows its own
WEIGHT = 40.0  # health lost that the prior counts as
LEAST = 0.2


def exchange(dealt: float, lost: float) -> float:
    """Health this fight takes off the enemy for each point of hers."""
    return max((dealt + PRIOR * WEIGHT) / (lost + WEIGHT), LEAST)


def outweighed(gain: float, per_blow: float, dealt: float, lost: float) -> bool:
    """Whether a blow, which takes `per_blow` on average, is worth more than a heal that gives `gain`."""
    return per_blow / exchange(dealt, lost) > gain


def base_cost(effects: Any) -> float:
    """Magicka of a cast at no skill, as the game works it out for restored health."""
    return float(sum((e.get("magnitude") or 0) ** 1.28 * max(1, e.get("duration") or 0)
                     for e in effects or ()))


def ease(skill: Any) -> float:
    """What her rank makes of that cost."""
    return 1.4 - 0.012 * min(100.0, float(skill)) if isinstance(skill, (int, float)) else 1.4
