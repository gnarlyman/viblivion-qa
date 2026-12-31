"""Static values for inspecting spare gear, never merchant offers or permission to sell."""

from __future__ import annotations

import math
import re
import struct
from collections import Counter
from pathlib import Path

from vibqa.play import esm_names as E
from vibqa.play import magic
from vibqa.play import protocol as P

# Exact classic DATA sizes; armor rating precedes value, weapons have four leading fields.
_LAYOUTS = {b"ARMO": (14, 2, 10), b"CLOT": (8, 0, 4), b"WEAP": (30, 16, 24), b"MISC": (8, 0, 4)}
_BUYERS = {
    "ARMO": "armor merchant", "CLOT": "clothing merchant",
    "WEAP": "weapon merchant", "MISC": "general merchant",
    "BOOK": "book merchant",
    # A service of its own: Seed-Neeus's general store refused six kinds of potion (nat_01_zl).
    "ALCH": "potion merchant", "INGR": "potion merchant",
}
_KEEP = {0xF, 0xA, 0xC}  # Gold, lockpicks, repair hammers.
THIEVES_GUILD_FACTION = "00024164"
TG_FENCE_QUEST = 0x1EE46  # Independent Thievery (TG02Fence)
# Verified base NPC FormIDs and Thieves Guild SNAM ranks from Oblivion.esm.
THIEVES_FENCES: tuple[dict[str, object], ...] = (
    {"name": "Ongar the World-Weary", "base": "00035ECA", "town": "Bruma", "rank": 0, "stage": 0},
    {"name": "Dar Jee", "base": "00034E76", "town": "Leyawiin", "rank": 1, "stage": 30},
    {"name": "Luciana Galena", "base": "0000A10A", "town": "Bravil", "rank": 2, "stage": 50},
    {"name": "Orrin", "base": "0000A2A1", "town": "Anvil", "rank": 3, "stage": 70},
    {"name": "Fathis Ules", "base": "0002BA47", "town": "Imperial City", "rank": 4, "stage": 100},
)


def stolen_items(session, obs: dict | None = None) -> set[str]:
    """FormIDs of carried items marked stolen by the observation or session ledger."""
    source = ((getattr(session, "cur", None) if obs is None else obs) or {}).get("possessions") or {}
    out: set[str] = set()
    for item in source.get("items") or ():
        if isinstance(item, dict) and item.get("stolen") is True:
            if fid := P.fmt_id(P.parse_hex_id(item.get("id"))):
                out.add(fid)
    stash = getattr(session, "_stash", None)
    if isinstance(stash, dict):
        for fid in stash.get("stolen_items") or ():
            if parsed := P.fmt_id(P.parse_hex_id(fid)):
                out.add(parsed)
    return out


def tg_fence_open(session) -> bool:
    """Whether Independent Thievery (`TG02Fence`) is currently open."""
    from vibqa.play import quest_log

    stages = quest_log.stages_now(session)
    return TG_FENCE_QUEST in stages and TG_FENCE_QUEST not in quest_log.over(session)


def active_fences(session) -> list[dict[str, object]]:
    """Unlocked Thieves Guild fences for this character, or empty if not in the guild."""
    from vibqa.play import quest_log

    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    tg_rank = ranks.get(THIEVES_GUILD_FACTION, -1)
    fence_stage = quest_log.stages_now(session).get(TG_FENCE_QUEST)
    if tg_rank < 0 and fence_stage is None:
        return []
    out = []
    for fence in THIEVES_FENCES:
        rank_ok = tg_rank >= int(fence["rank"])
        stage_ok = fence_stage is not None and fence_stage >= int(fence["stage"])
        if rank_ok or stage_ok:
            out.append(dict(fence))
    return out or [dict(THIEVES_FENCES[0])]


def is_fence(session, ref: str | None = None, name: str | None = None, base: str | None = None) -> bool:
    """Whether the given NPC is an active Thieves Guild fence."""
    fences = active_fences(session)
    if not fences:
        return False
    bases = {str(f["base"]) for f in fences}
    names = {str(f["name"]).casefold() for f in fences}
    parsed_base = P.fmt_id(P.parse_hex_id(base))
    if parsed_base and parsed_base in bases:
        return True
    if name and " ".join(name.casefold().split()) in names:
        return True
    if ref and hasattr(session, "name_of"):
        looked = session.name_of(ref, base)
        if looked and " ".join(looked.casefold().split()) in names:
            return True
    return False
# A script that only notes in the tutorial's own quest what was picked up or put on. After the tutorial it
# means nothing, but every piece from the first day has one, and none of it was ever offered for sale.
_NOTES = re.compile(
    r"(scn|scriptname|begin|end|if|else|elseif|endif|set\s+mq01\.\w+\s+to)\b.*|;.*|", re.IGNORECASE)


def _tutorial_only(source: bytes) -> bool:
    return b"mq01." in source.lower() and all(
        _NOTES.fullmatch(line.strip()) for line in source.decode("latin1").rstrip("\0").splitlines())


def catalog(esm: Path, plugins: E.Plugins = None) -> dict[str, dict]:
    """Index named master-file gear and modeled misc goods; exclude permanent tools and currency."""
    paths, _ = E.active(esm, plugins)
    result = {}
    scrolls, enchantments = {}, set()
    scripts: dict[str, int] = {}
    notes = set()
    seen = set()
    kinds = set(_LAYOUTS) | {b"BOOK", b"ENCH", b"SCPT"}
    for kind, fid, data in E.records(paths, kinds):
        key = f"{fid:08X}"
        if key in seen:
            result.pop(key, None)
            scrolls.pop(key, None)
            enchantments.discard(fid)
            continue
        seen.add(key)
        if not fid or fid in _KEEP:
            continue
        pairs = list(E._subrecords(data))
        counts = Counter(k for k, _ in pairs)
        subs = dict(pairs)
        if kind == b"SCPT":
            if _tutorial_only(bytes(subs.get(b"SCTX", b""))):
                notes.add(fid)
            continue
        if kind == b"ENCH":
            enit = subs.get(b"ENIT", b"")
            if (counts[b"ENIT"] == 1 and len(enit) == 16 and b"SCRI" not in subs
                    and struct.unpack_from("<I", enit)[0] == 0 and magic._effect_entries(pairs)):
                enchantments.add(fid)
            continue
        if any(counts[k] != 1 for k in (b"FULL", b"DATA")):
            continue
        name, raw = E._zstr(subs[b"FULL"]), subs[b"DATA"]
        if kind == b"BOOK":
            link = subs.get(b"ENAM", b"")
            if (not name or len(raw) != 10 or raw[0] != 1 or raw[1] != 255
                    or b"SCRI" in subs or counts[b"ENAM"] != 1 or len(link) != 4):
                continue
            weight = struct.unpack_from("<f", raw, 6)[0]
            if not math.isfinite(weight) or not 0 <= weight < 1e5:
                continue
            scrolls[key] = (struct.unpack("<I", link)[0], dict(
                name=name, type="BOOK", kind="scroll", consumable=True, base_value=None,
                weight=round(weight, 2), enchanted=True, scripted=False,
                price_check="Consumable. Verify the shop offer before selling.",
            ))
            continue
        size, value_at, weight_at = _LAYOUTS[kind]
        if not name or len(raw) != size:
            continue
        if kind == b"MISC" and (b"SCRI" in subs or not E._zstr(subs.get(b"MODL", b""))):
            continue
        value = struct.unpack_from("<i" if kind == b"MISC" else "<I", raw, value_at)[0]
        weight = struct.unpack_from("<f", raw, weight_at)[0]
        if not 0 < value < 1e8 or not math.isfinite(weight) or not 0 <= weight < 1e5:
            continue
        if kind == b"MISC" and weight == 0:
            continue
        result[key] = dict(
            name=name, type=kind.decode(), base_value=value, weight=round(weight, 2),
            enchanted=b"ENAM" in subs, scripted=b"SCRI" in subs,
        )
        if len(link := subs.get(b"SCRI", b"")) == 4:
            scripts[key] = struct.unpack("<I", link)[0]
    for key, script in scripts.items():
        if key in result and script in notes:
            result[key]["scripted"] = False
    result.update({key: row for key, (link, row) in scrolls.items() if link in enchantments})
    return result


QUEST_ITEM = 0x400
GOODS = {b"ARMO", b"CLOT", b"WEAP", b"MISC", b"BOOK", b"INGR", b"APPA", b"ALCH", b"KEYM", b"AMMO", b"SLGM"}
_ON_TAKING = re.compile(r"^\s*begin\s+onadd\b", re.IGNORECASE | re.MULTILINE)
_SETS_STAGE = re.compile(r"^[^;\n]*\bsetstage\b", re.IGNORECASE | re.MULTILINE)


_ON_ACTIVATE = re.compile(r"^\s*begin\s+onactivate\b(.*?)^\s*end\b", re.IGNORECASE | re.MULTILINE | re.DOTALL)
_ONLY_TALK = re.compile(r"\s*(?:(?:if|elseif|else|endif|return|message|messagebox)\b.*)?", re.IGNORECASE)


def _fixed(script: str) -> bool:
    """Who takes hold of it gets a message and nothing else."""
    block = _ON_ACTIVATE.search(re.sub(r";[^\n]*", "", script))
    return bool(block) and all(_ONLY_TALK.fullmatch(line) for line in block.group(1).splitlines())


def quest_items(esm: Path, plugins: E.Plugins = None) -> set[str]:
    """Things the game lets nobody drop, sell or store. Burz lends three weapons for The Desolate Mine, and
    nat_01_zzzb spent twenty decisions on putting them in a chest. Not what nobody can pick up: rt_life_03
    walked back for the crystal she had just set into its nexus (AI-577)."""
    paths, _ = E.active(esm, plugins)
    fixed = {fid for _, fid, data in E.records(paths, {b"SCPT"})
             if _fixed(E._zstr(dict(E._subrecords(data)).get(b"SCTX", b"")))}
    return {f"{fid:08X}" for _, fid, data in E.records(paths, GOODS, QUEST_ITEM)
            if len(link := dict(E._subrecords(data)).get(b"SCRI", b"")) != 4
            or struct.unpack("<I", link)[0] not in fixed}


def goods_names(esm: Path, plugins: E.Plugins = None) -> set[str]:
    """The names of everything that can be carried, but gold, and keys and papers of one word: Guard, Warrior
    and Shield are scrolls and books, and in a sentence they are something else."""
    paths, _ = E.active(esm, plugins)
    names = {(E._zstr(dict(E._subrecords(data)).get(b"FULL", b"")).strip(), kind)
             for kind, fid, data in E.records(paths, GOODS | {b"SGST"})
             if fid != 0xF}
    return {n for n, kind in names if n and not n.startswith(("aaa", "Test"))
            and (" " in n or kind not in (b"BOOK", b"KEYM"))}


# Where the weight stands in DATA. A potion and an ingredient have nothing else there.
_WEIGHT_AT = {b"ARMO": 10, b"CLOT": 4, b"WEAP": 24, b"MISC": 4, b"BOOK": 6, b"INGR": 0, b"APPA": 5,
              b"ALCH": 0, b"KEYM": 4, b"AMMO": 12, b"SLGM": 4}


def weights(esm: Path, plugins: E.Plugins = None) -> dict[str, float]:
    """What each thing weighs. Loose food counted as weightless, so life_01_037 picked up two watermelons and
    two pumpkins, 20 in all, with 17 to spare, and could not walk any more (AI-471)."""
    paths, _ = E.active(esm, plugins)
    out = {}
    for kind, fid, data in E.records(paths, GOODS):
        raw = dict(E._subrecords(data)).get(b"DATA", b"")
        if len(raw) >= _WEIGHT_AT[kind] + 4:
            out[f"{fid:08X}"] = round(struct.unpack_from("<f", raw, _WEIGHT_AT[kind])[0], 2)
    return out


def quest_names(esm: Path, plugins: E.Plugins = None) -> set[str]:
    """What a quest is after, by name: quest items, and things whose taking sets a quest stage. Names that
    ordinary things have too are left out. onward_try_008 left the book it had come for on the body."""
    paths, _ = E.active(esm, plugins)
    names: dict[int, str] = {}
    scripts: dict[int, int] = {}
    moving = set()
    wanted = {int(fid, 16) for fid in quest_items(esm, plugins)}
    for kind, fid, data in E.records(paths, GOODS | {b"SCPT"}):
        subs = dict(E._subrecords(data))
        if kind == b"SCPT":
            text = bytes(subs.get(b"SCTX", b"")).decode("latin-1")
            if _ON_TAKING.search(text) and _SETS_STAGE.search(text):
                moving.add(fid)
            continue
        names[fid] = E._zstr(subs.get(b"FULL", b"")).casefold()
        if len(link := subs.get(b"SCRI", b"")) == 4:
            scripts[fid] = struct.unpack("<I", link)[0]
    wanted |= {fid for fid, script in scripts.items() if script in moving}
    ordinary = {name for fid, name in names.items() if fid not in wanted}
    return {names[fid] for fid in wanted if names.get(fid)} - ordinary


def annotate_sale(menu: dict | None, held: dict, name_of, heal_spell: str = "") -> None:
    """Check the sell pane and the final question independently against current possessions."""
    if not menu or held.get("items_complete") is not True or not isinstance(held.get("items"), list):
        return
    selling = menu.get("kind") == "container" and menu.get("barter") and menu.get("showing") == "inventory"
    buying = menu.get("kind") == "container" and menu.get("barter") and menu.get("showing") == "container"
    if buying or menu.get("kind") == "message":
        _annotate_purchase(menu, held, name_of, buying, heal_spell)
    if not selling and menu.get("kind") != "message":
        return
    gear: dict[str, list[dict]] = {}
    weapons = 0
    for item in held["items"]:
        kind = P.FORM_TYPES.get(item.get("ft"))
        if kind not in ("WEAP", "ARMO", "CLOT"):
            continue
        count = item.get("count")
        if type(count) is not int or count <= 0:
            return
        if kind == "WEAP":
            weapons += count
        fid = P.fmt_id(P.parse_hex_id(item.get("id")))
        if fid and (name := name_of(None, fid)):
            gear.setdefault(name.casefold(), []).append(item)

    def status(label: str) -> dict:
        matches = gear.get(label.casefold())
        if not matches:
            return {}
        item = matches[0]
        if len(matches) != 1 or item["count"] != 1 or type(item.get("equipped")) is not bool:
            return {"sale_warning": "Cannot identify a spare. Check equipped gear before selling."}
        worn = item["equipped"]
        if P.FORM_TYPES[item["ft"]] == "WEAP" and weapons == 1:
            return {"equipped": worn, "sale_warning": "Your only weapon. Selling leaves you unarmed."}
        if worn:
            return {"equipped": True, "sale_warning": "Currently equipped. Selling removes it."}
        return {"equipped": False}

    if selling:
        for row in menu.get("options", ()):
            if row.get("category") in ("Weapons", "Apparel"):
                row.update(status(row["label"]))
    else:
        for line in menu.get("text", ()):
            match = re.fullmatch(r"Sell (.+) for [0-9,]+ gold\?", line)
            if match and (info := status(match[1])):
                menu["sale"] = {"item": match[1], **info}
                break


_APPARATUS_KINDS = ("mortar", "retort", "alembic", "calcinator")


def _annotate_purchase(menu: dict, held: dict, name_of, buying: bool, heal_spell: str = "") -> None:
    """Show what the player already carries before a purchase. One tool of each kind is enough.

    A known heal spell makes healing potions a reserve: AI-251 v9 sold loot to buy them in town.
    """
    carried: Counter = Counter()
    tools: set[str] = set()
    for item in held["items"]:
        count = item.get("count")
        fid = P.fmt_id(P.parse_hex_id(item.get("id")))
        if type(count) is not int or count <= 0 or not fid or not (name := name_of(None, fid)):
            continue
        carried[name.casefold()] += count
        if P.FORM_TYPES.get(item.get("ft")) == "APPA":
            tools.add(name.casefold())

    def kind(name: str) -> str | None:
        return next((k for k in _APPARATUS_KINDS if k in name.casefold()), None)

    owned_kinds = {k: name for name in tools if (k := kind(name))}

    def status(label: str) -> dict:
        have = carried.get(label.casefold(), 0)
        row = {"you_carry": have} if have else {}
        if have and label.casefold() in tools:
            row["buy_warning"] = "You already own this apparatus. One of each kind is enough."
        elif (k := kind(label)) and k in owned_kinds:
            # AI-251 v15n sold its potions to buy a second mortar while carrying one.
            row["buy_warning"] = (
                f"You already carry a {k} ({owned_kinds[k]}). It is enough to brew; another grade only "
                "makes potions somewhat stronger. Don't sell supplies to buy it."
            )
        elif heal_spell and re.search(r"\b(healing|restore health)\b", label, re.IGNORECASE):
            row["buy_warning"] = (
                f"{heal_spell} already heals you between fights for free. Buy healing potions only "
                "right before a planned dangerous fight, never to fill a reserve in town."
            )
        elif re.search(r"\b(repair hammer|lockpick)\b", label, re.IGNORECASE):
            # AI-251 v15b bought a hammer with 20 of its 29 gold without looking for a loose one.
            row["buy_warning"] = (
                "Often found free in barrels, crates and dungeons. Survey \"supplies repair\" first "
                "and buy only if nothing reachable is listed."
            )
        return row

    if buying:
        for row in menu.get("options", ()):
            if row.get("stats") and row.get("label"):
                row.update(status(row["label"]))
        return
    for line in menu.get("text", ()):
        match = re.fullmatch(r"Buy (.+) for [0-9,]+ gold\?", line)
        if match and (info := status(match[1])):
            menu["purchase"] = {"item": match[1], **info}
            break


def assess(session, query: str = "", page: int = 1) -> dict:
    """Show a page of carried goods without selecting or selling them."""
    source = session.cur.get("possessions") or {}
    items = source.get("items")
    static = getattr(session, "commerce", None)
    if not isinstance(items, list) or static is None:
        return {"outcome": "unavailable"}
    ids = [P.fmt_id(P.parse_hex_id(r.get("id"))) if isinstance(r, dict) else None for r in items]
    duplicates = Counter(ids)
    rows = []
    stolen = stolen_items(session)
    term = query.strip().casefold()
    for item, fid in zip(items, ids, strict=True):
        if not fid or duplicates[fid] != 1 or not isinstance(item, dict):
            continue
        count = item.get("count")
        info = static.get(fid)
        if (
            not info or item.get("equipped") is not False or type(count) is not int or count <= 0
            or P.FORM_TYPES.get(item.get("ft")) != info["type"]
            or info["type"] not in _BUYERS
            or (info["type"] == "BOOK" and (
                info.get("kind") != "scroll" or info.get("consumable") is not True
            ))
        ):
            continue
        is_stolen = item.get("stolen") is True or fid in stolen
        category = "thieves guild fence" if is_stolen else _BUYERS.get(info["type"], "")
        if term and not any(term in word.casefold() for word in (
            info["name"], fid, category, info["type"], info.get("kind", ""),
            "stolen" if is_stolen else "",
            "scrolls consumables" if info.get("kind") == "scroll" else "",
        )):
            continue
        row = dict(id=fid, count=count, **info)
        if is_stolen:
            row["stolen"] = True
            row["buyer"] = "thieves guild fence"
        rows.append(row)
    rows.sort(key=lambda row: (
        row["base_value"] is None, -(row["base_value"] or 0) * row["count"], row["id"],
    ))
    selected = rows[6 * (page - 1):6 * page]
    return {
        "outcome": "read", "complete": source.get("items_complete") is True,
        "rows": selected, "page": page, "more": len(rows) > 6 * page,
        "buyer_terms": sorted({
            "thieves guild fence" if r.get("stolen") else _BUYERS[r["type"]] for r in selected
        }),
        "check": "Recognized unequipped goods across all buyers. Base values per item are not offers. "
                 "Check ownership, quest restrictions, enchantments and condition. Keep useful spares. "
                 "Verify buyer, price and gold transfer in barter.",
    }


def query(session, action: dict) -> dict:
    """Offer one lead per category without changing the driver's travel choices."""
    from vibqa.play import vision

    answer = assess(session, action.get("query", ""), action.get("page", 1))
    if session.cur.get("mode") != 1 or not getattr(session, "world", None):
        return answer
    for term in answer.get("buyer_terms", ()):
        if term == "thieves guild fence":
            for fence in active_fences(session):
                answer.setdefault("possible_buyers", []).append({
                    "name": fence["name"], "town": fence["town"], "survey": str(fence["name"]),
                    "fence": True, "tg_fence_quest": tg_fence_open(session),
                })
                break
            continue
        for hit in vision.survey(session, term):
            if (hit.get("last_dialogue") or {}).get("shown") is False:
                continue
            buyer = {k: hit[k] for k in (
                "name", "static", "cell_name", "region", "distance", "estimated_walk"
            ) if k in hit}
            buyer.update(survey=term, dead=hit.get("dead"))
            answer.setdefault("possible_buyers", []).append(buyer)
            break
    return answer
