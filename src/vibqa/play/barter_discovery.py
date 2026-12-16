"""Recognize one confirmed, priced exchange between speaking to a merchant and saying goodbye."""

from __future__ import annotations

from pathlib import Path

from vibqa.play import discovery as D
from vibqa.play import v3
from vibqa.probe_saves import inventory_counts

_GOLD = "0000000F"
_TABS = {
    "Show container contents", "Show your inventory", "All items tab", "Weapons tab",
    "Armor and clothing tab", "Alchemy tab", "Miscellaneous tab",
}


def _delta(before: dict, after: dict) -> dict:
    return {k: d for k in before.keys() | after.keys() if (d := after.get(k, 0) - before.get(k, 0))}


def verify_payment(seed: Path, saved: Path, changes: dict, observation: dict) -> None:
    """Base inventory can include unchanged items absent from both save change lists."""
    before, after = inventory_counts(seed), inventory_counts(saved)
    seen = D._complete_inventory(observation)
    if (
        not seen or changes != _delta(before, after)
        or any(before.get(k, 0) != seen.get(k, 0) or after.get(k, 0) < 0 for k in changes)
    ):
        raise ValueError("saved inventory or payment did not match the exchange")


def _confirmation(menu: dict, choice: dict, before: dict, after: dict, quote: tuple) -> dict | None:
    sell, label, price = quote
    prefix = "Sell" if sell else "Buy"
    if choice["label"] != "Yes" or menu.get("text") != [f"{prefix} {label} for {price} gold?"]:
        return None
    delta = _delta(before, after)
    if len(delta) != 2 or delta.get(_GOLD) != (price if sell else -price):
        return None
    item = next(k for k in delta if k != _GOLD)
    if not item.startswith("00") or item == "00000000" or delta[item] != (-1 if sell else 1):
        return None
    return delta


def _click(turns: list[dict], j: int, previous: dict, offset: int) -> tuple | None:
    if j + 1 >= len(turns):
        return None
    click, decision = turns[j:j + 2]
    after = click.get("after") or {}
    option = decision["action"].get("option")
    if (
        click.get("actor") != "skill" or click.get("phase") != "menu_select"
        or click["action"].get("kind") != "click" or not D._physical_sample(click)
        or click["result"].get("stop_reason") not in ("completed", "menu_closed")
        or not D._sample_valid(after) or click["before"] != previous
        or after.get("cell_id") != previous.get("cell_id")
        or decision.get("actor") != "model" or decision.get("seq") is not None
        or decision["action"].get("type") != "menu_select" or type(option) is not int
        or decision["result"].get("skill_turns") != [j, j]
        or decision["result"].get("stop_reason") != "clicked"
        or decision.get("before") != previous or decision.get("after") != after
        or not (events := D._relative_click(click, offset))
    ):
        return None
    menu = v3.menu_of(previous, width=640, height=480, clean=True) or {}
    choices = [r for r in menu.get("options", []) if r["i"] == option]
    if len(choices) != 1:
        return None
    # A valid button press alone does not prove it reached the selected option.
    point, cursor = choices[0].get("_px"), previous.get("cursor")
    delivered = click["result"]["delivered"]
    if not D._pose(cursor, 2) or not D._pose(point, 2) or any(
        abs(cursor[k] + delivered.get(axis, 0) - point[k]) > 2
        for k, axis in enumerate(("mouse_dx", "mouse_dy"))
    ):
        return None
    return menu, choices[0], events


def _sheathed(row: dict, saved: dict) -> bool:
    return (
        row.get("actor") == "model" and row.get("action") == {"type": "press", "key": "ready"}
        and D._physical_sample(row) and row["before"] == saved and D._same_aim(row["after"], saved)
        and (saved.get("body") or {}).get("weapon_out") == 1
        and (row["after"].get("body") or {}).get("weapon_out") == 0
        and row["compiled"].splitlines()[3:-1] == ["0 key_down 0x21", "3 key_up 0x21"]
        and row["result"].get("delivered") == {**D._NO_INPUT, "key_down": 1, "key_up": 1}
        and D._complete_inventory(row["after"]) == D._complete_inventory(saved)
    )


def exchange(turns: list[dict], last: int, folder: Path) -> dict | None:
    saved = previous = turns[last]["after"]
    i = last + 1
    stowed = i < len(turns) and _sheathed(turns[i], saved)
    if stowed:
        previous = turns[i]["after"]
        i += 1
    while i < len(turns) and turns[i].get("seq") is None:
        row = turns[i]
        if (
            row.get("before") != previous or row.get("after") != previous
            or row["action"]["type"] != "consult"
        ):
            return None
        i += 1
    if i >= len(turns) or turns[i]["before"] != previous or not D._same_aim(previous, saved):
        return None
    case = D._activated_menu(turns, i, folder)
    if not case or case.get("kind") != "dialogue":
        return None
    held = D._complete_inventory(previous)
    previous = turns[i]["after"]
    if not held or held != D._complete_inventory(previous):
        return None
    inputs = (
        ["0 key_down 0x21", "3 key_up 0x21", "90 key_down 0x39", "93 key_up 0x39"]
        if stowed else list(case["inputs"])
    )
    quote = changes = None
    j = i + 1
    state = "greeting"
    offset = 690 if stowed else 600
    for count in range(10):
        while j < len(turns) and turns[j].get("phase") == "dialogue":
            row = turns[j]
            if (
                state not in ("greeting", "farewell") or row["actor"] != "skill"
                or not D._physical_sample(row) or row["before"] != previous
                or row["result"]["delivered"] != D._NO_INPUT or row["after"].get("top_menu") != 1009
                or row["after"].get("cell_id") != saved["cell_id"]
                or D._complete_inventory(row["after"]) != held
            ):
                return None
            previous = row["after"]
            j += 1
        if not (part := _click(turns, j, previous, offset)):
            return None
        menu, choice, events = part
        inputs.extend(events)
        after = turns[j]["after"]
        updated = D._complete_inventory(after)
        if not updated or (state != "confirm" and updated != held):
            return None
        kind, label = menu.get("kind"), choice["label"]
        top = after.get("top_menu")
        if state == "greeting" and kind == "dialogue" and label == "Barter" and top == 1008:
            state = "shop"
        elif state == "shop" and kind == "container" and menu.get("barter"):
            if menu["barter"].get("your_gold") != held.get(_GOLD, 0):
                return None
            if label == "Exit" and changes and top == 1009:
                state = "farewell"
            elif label in _TABS and top == 1008:
                pass
            elif changes is None and top == 1001 and menu.get("showing") in ("container", "inventory"):
                stats = choice.get("stats") or {}
                price = stats.get("value")
                if type(price) is not int or price <= 0 or stats.get("count", 1) != 1:
                    return None
                quote = (menu["showing"] == "inventory", label, price)
                state = "confirm"
            else:
                return None
        elif state == "confirm" and kind == "message" and quote and top == 1008:
            if not (changes := _confirmation(menu, choice, held, updated, quote)):
                return None
            state = "shop"
        elif state == "farewell" and kind == "dialogue" and label == "Goodbye":
            if count < 4 or after.get("mode") != 1 or top != 0 or int(inputs[-1].split()[0]) > 2300:
                return None
            return {
                **case, "kind": "barter", "inputs": inputs, "changes": changes, "_activation": i,
                "turn": j, "seq": turns[j]["seq"], "model_turn": turns[j + 1]["model_turn"],
            }
        else:
            return None
        previous, held = after, updated
        j += 2
        offset += 500 if state == "farewell" else 125
    return None
