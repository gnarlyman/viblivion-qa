"""Small, on-demand answers from one live inventory and spell snapshot."""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P

_PAGE_SIZE = 6
_KINDS = {
    "WEAP": "weapon",
    "ARMO": "armor",
    "ALCH": "alchemy",
    "KEYM": "key",
    "CLOT": "clothing",
    "AMMO": "ammunition",
    "BOOK": "book",
    "INGR": "ingredient",
    "LIGH": "light",
    "MISC": "misc",
}


def unarmed_choices(source: dict[str, Any], name_of: Any) -> list[str] | None:
    """A short reminder only when the entire worn state is known, even if the HUD is hidden."""
    if source.get("items_complete") is not True or "items" not in source:
        return None
    choices = []
    for row in source.get("items", []):
        if P.FORM_TYPES.get(row.get("ft")) != "WEAP" or row.get("count", 0) <= 0:
            continue
        if row.get("equipped") is not False:
            return None
        if len(choices) < 3 and (fid := P.fmt_id(P.parse_hex_id(row.get("id")))):
            choices.append(name_of(None, fid) or fid)
    return choices


def annotate_unarmed(view: dict[str, Any], source: dict[str, Any], name_of: Any) -> None:
    """Distinguish what is still on the container side from gear already in the backpack."""
    menu = view.get("menu") or {}
    loot = menu.get("kind") == "container" and menu.get("showing") == "container"
    if view["mode"] != "game" and menu.get("kind") != "inventory" and not loot:
        return
    choices = unarmed_choices(source, name_of)
    if choices is None:
        return
    if choices:
        view["unarmed_carrying"] = choices
    elif loot:
        options = [
            row["i"] for row in menu.get("options", [])
            if row.get("category") == "Weapons" and (row.get("stats") or {}).get("condition") != 0
        ]
        if options:
            view["unarmed_loot_options"] = options[:3]


def _rows(session: Any, source: dict[str, Any], spells: bool):
    for item in source.get("spells" if spells else "items", []):
        fid = P.fmt_id(P.parse_hex_id(item.get("id")))
        if not fid or (not spells and item.get("count", 0) <= 0):
            continue
        row: dict[str, Any] = {"id": fid}
        if session.magic:
            row.update(session.magic.describe(fid))
        if "name" not in row:
            row["name"] = session.name_of(None, fid) or "unknown"
        if spells:
            row["selected"] = item.get("selected")
            if "magicka_cost" in item:
                row["magicka_cost"] = item["magicka_cost"]
        else:
            kind = P.FORM_TYPES.get(item.get("ft"), "unknown")
            row.setdefault("kind", _KINDS.get(kind, kind))
            if getattr(session, "apparel", None) and (piece := session.apparel.by_id.get(fid)):
                row.update(slots=piece.slots(), base_armor=piece.base, weight=piece.weight)
            row.update(count=item["count"], equipped=item.get("equipped"))
        yield row


def _matches(query: str, row: dict[str, Any]) -> bool:
    terms = [row["id"], row["name"], row.get("kind", "")]
    for effect in row.get("effects", []):
        terms.extend([effect["effect"], effect["range"]])
    return query in " ".join(terms).casefold()


def query(session: Any, action: dict[str, Any]) -> dict[str, Any]:
    """An absent or partial sample must never be interpreted as an empty inventory."""
    obs = session.cur
    source = obs.get("possessions") or {}
    topic = action["topic"]
    if topic == "body":
        stats = {key: obs[key] for key in ("hp", "mp", "fatigue", "body") if key in obs}
        for key in ("carry_weight", "carry_capacity", "max_hp", "max_mp"):
            if key in source:
                stats[key] = source[key]
        return {"outcome": "read" if stats else "unavailable", **stats}
    if not source:
        return {"outcome": "unavailable", "fallback": "Check the inventory or magic menu."}
    rows = []
    complete = True
    term = action.get("query", "").casefold()
    if topic == "effects":
        if not source.get("effects_valid"):
            return {"outcome": "unavailable", "fallback": "Check the Active effects tab."}
        complete = source.get("effects_complete") is True
        for effect in source.get("effects", []):
            if not effect.get("active") or effect.get("state") not in ("timed", "ongoing"):
                continue
            row = dict(effect)
            code = row["code"]
            row["name"] = session.magic.effect_name(code) if session.magic else code
            fid = row.get("spell_id")
            if fid and session.magic and (spell := session.magic.describe(fid)):
                row["source"] = spell["name"]
            elif item := row.get("source_id"):
                row["source"] = session.name_of(None, item) or item
            if term in " ".join([code, row["name"], row.get("source", ""), row["state"]]).casefold():
                rows.append(row)
    for spells in () if topic == "effects" else (False, True):
        if topic != "equipment" and spells != (topic == "spells"):
            continue
        key = "spells" if spells else "items"
        complete &= key in source and source.get(key + "_complete", source.get("complete")) is True
        for row in _rows(session, source, spells):
            if topic == "equipment" and row.get("selected" if spells else "equipped") is None:
                complete = False
            if topic == "equipment" and not (row.get("equipped") or row.get("selected")):
                continue
            if _matches(term, row):
                rows.append(row)
    page = action.get("page", 1)
    start = (page - 1) * _PAGE_SIZE
    return {
        "outcome": "read",
        "complete": complete,
        "page": page,
        "matches": len(rows),
        "more": len(rows) > start + _PAGE_SIZE,
        "rows": rows[start : start + _PAGE_SIZE],
    }
