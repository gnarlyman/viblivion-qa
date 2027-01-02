"""What each answer to a guard's arrest costs.

The menu shows three bare labels. vanilla_new_evil_122 was caught in Castle Bruma for 40 gold, and chose
"Resist Arrest": the Countess, her bodyguard and four guards killed it. All three sessions that answered so
ended like that.
"""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import commerce, dialogue_gates

PAY, JAIL, RESIST = "pay gold", "go to jail", "resist arrest"
_GOLD = 0xF
_FINE = re.compile(r"current bounty:\s*(\d[\d,]*)", re.IGNORECASE)


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """Say it on the answers themselves, in place of what the gates say about the guard's disposition."""
    options = {" ".join(str(o.get("label") or "").split()).casefold(): o
               for o in (visible.get("menu") or {}).get("options") or ()}
    if RESIST not in options or not options.keys() & {PAY, JAIL}:
        return
    fine = next((int(hit[1].replace(",", "")) for line in visible.get("heard") or ()
                 if (hit := _FINE.search(str(line)))), None)
    pack = dialogue_gates.carried((getattr(session, "cur", None) or {}).get("possessions"))
    purse = None if pack is None else pack.get(_GOLD, 0)
    loot = " They take the stolen goods you carry." if commerce.stolen_items(session) else ""
    amount = "the fine" if fine is None else f"{fine:,} gold"
    costs = {
        PAY: f"{amount[0].upper()}{amount[1:]}" + ("" if purse is None else f" of your {purse:,}") + (
            ", too little to pay it." if None not in (fine, purse) and purse < fine else
            f", and you go free at once.{loot}"),
        JAIL: f"No gold. Days in a cell, and skills can drop there.{loot}",
        RESIST: "Every guard here fights you to the death, and more come. "
                f"You still owe {amount}, and more with each blow you land.",
    }
    for label, cost in costs.items():
        if option := options.get(label):
            option.pop("lowers_disposition", None)
            option["costs"] = cost
