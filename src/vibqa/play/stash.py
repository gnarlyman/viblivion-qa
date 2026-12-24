"""Checkpoint-local storage trials. Neither model notes nor a container's display name identify a stash."""

from __future__ import annotations

import mmap
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import belongings, bonuses, v3, world
from vibqa.play import esm_names as E
from vibqa.play import protocol as P

GUILDS = {"0002228F", "00022296"}
TEST_HOURS = 72
MIN_SPARE = 100
MENU, QUANTITY = 1008, 1016


def _id(value):
    n = value if type(value) is int else P.parse_hex_id(value)
    return P.fmt_id(n) if n and 0 < n <= 0xFFFFFFFF else None


@dataclass(frozen=True)
class Place:
    base: str
    cell: str
    owner: str | None
    rank: int
    name: str


def _ownership(x):
    if b"XGLB" in x or len(x.get(b"XOWN", bytes(4))) != 4 or len(x.get(b"XRNK", bytes(4))) != 4:
        return None
    owner = _id(int.from_bytes(x.get(b"XOWN", b""), "little"))
    rank = int.from_bytes(x.get(b"XRNK", b"\xff"), "little", signed=True)
    if (b"XOWN" in x and not owner) or not -1 <= rank <= 127:
        return None
    return owner, rank


@lru_cache(maxsize=2)
def _places(master: Path, mtime_ns: int) -> dict[str, Place]:
    """Index only static, unscripted CONT refs. Cell ownership/rank apply independently."""
    bases = {}
    cells = {}
    refs = []
    with (
        master.open("rb") as fp,
        mmap.mmap(fp.fileno(), 0, access=mmap.ACCESS_READ) as m,
        memoryview(m) as buf,
    ):
        for _, fid, data in E.group_records({b"CONT"}, buf, 0, len(buf)):
            x = dict(E._subrecords(data))
            if len(x.get(b"DATA", b"")) == 5 and not x[b"DATA"][0] & 2 and b"SCRI" not in x:
                bases[fid] = E._zstr(x.get(b"FULL", b""))
        for kind, flags, fid, _, cell, start, size in world._records(buf, 0, len(buf)):
            if kind not in (b"CELL", b"REFR") or flags & (0x20 | 0x800):
                continue
            x = dict(E._subrecords(E._record_data(buf, start, size, flags)))
            if kind == b"CELL":
                cells[fid] = _ownership(x)
                continue
            base = int.from_bytes(x.get(b"NAME", b""), "little")
            if base in bases and not (x.keys() & {b"XESP", b"XLOC", b"XGLB"}):
                refs.append((fid, base, cell, _ownership(x)))
    out = {}
    for fid, base, cell, local in refs:
        parent = cells.get(cell)
        if local is None or parent is None:
            continue
        owner = local[0] or parent[0]
        rank = local[1] if local[1] >= 0 else max(0, parent[1])
        if owner is None or owner in GUILDS:
            out[P.fmt_id(fid)] = Place(P.fmt_id(base), P.fmt_id(cell), owner, rank, bases[base])
    return out


def _place(session, ref):
    if not (fid := _id(ref)):
        return None
    if not hasattr(session, "_stash_places"):
        try:
            path = session.cfg.game_dir / "Data/Oblivion.esm"
            session._stash_places = _places(path, path.stat().st_mtime_ns)
        except (OSError, ValueError):
            return None
    return session._stash_places.get(fid)


def allowed(session: Any, ref: str) -> bool:
    """The static gate. An actual deposit also requires a legal, observed opening of this exact ref."""
    place = _place(session, ref)
    if not place:
        return False
    if not place.owner:
        return True
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    rank = ranks.get(place.owner)
    return place.owner in GUILDS and type(rank) is int and rank >= place.rank


def restore(session, node=None):
    """Start from this save only, including across goals. No global state or open menus survive a load."""
    saved = (node or {}).get("stash")
    session._stash = (
        deepcopy(saved)
        if isinstance(saved, dict) and saved.get("version") == 1
        else {"version": 1, "hours": 0.0, "containers": {}}
    )
    session._stash_open = None
    session._stash_pending = None


def _state(session):
    if not hasattr(session, "_stash"):
        restore(session, getattr(session, "node", None))
    return session._stash


def checkpoint(session):
    return deepcopy(_state(session))


def _hour(o):
    value = o.get("game_hour")
    return value if type(value) in (int, float) and 0 <= value < 24 else None


def _due(hours_away):
    return hours_away > TEST_HOURS + 1e-6


def _time(state, before, after):
    # Only count observed forward spans. A complete day skipped between identical samples earns zero.
    prior = state["hours"]
    start, stop = _hour(before), _hour(after)
    if start is not None and stop is not None:
        delta = stop - start
        if delta < -12:
            delta += 24
        if delta > 0:
            state["hours"] += delta
    old, cell = _id(before.get("cell_id")), _id(after.get("cell_id"))
    for entry in state["containers"].values():
        if entry["state"] != "testing":
            continue
        if not cell or not old:
            entry.pop("away", None)
        elif cell != entry["cell"]:
            if old == entry["cell"] or "away" not in entry:
                entry["away"] = state["hours"]
                entry.pop("due", None)
        elif old != cell:
            # Do not count time spent in the returning transition toward absence.
            away = entry.pop("away", None)
            entry["due"] = away is not None and _due(prior - away)


def _menu(session, obs):
    opt = getattr(session, "opt", None)
    return (
        v3.menu_of(obs, width=getattr(opt, "width", 640), height=getattr(opt, "height", 480), clean=True)
        or {}
    )


def _top(o):
    return o.get("menu_class") or o.get("top_menu")


def _rows(menu):
    return [o for o in menu.get("options", []) if o.get("stats") and not o.get("_clipped")]


def _complete(obs, menu):
    # The selected tab is absent. Require the four other tabs, no scroll and no truncated tile list.
    tiles = obs.get("menu_tiles") or []
    shown = {t.get("n") for t in tiles if t.get("v") and t.get("tg")}
    return bool(
        obs.get("menu_tiles_ok")
        and len(tiles) < 160
        and "cont_p1_tab" not in shown
        and all(f"cont_p{i}_tab" in shown for i in range(2, 6))
        and not menu.get("_scroll_state")
        and not any(o.get("_clipped") for o in menu.get("options", []))
        and not any(t.get("v") and t.get("n") == "vertical_scroll_marker" for t in tiles)
        and len(_rows(menu)) == sum(t.get("n") == "cont_item_name" and bool(t.get("v")) for t in tiles)
    )


def _inspect(session, opened, obs, menu):
    if menu.get("showing") != "container" or menu.get("barter"):
        return
    rows = _rows(menu)
    counts = {}
    for row in rows:
        name = row["label"]
        counts[name] = counts.get(name, 0) + row["stats"].get("count", 1)
    complete = _complete(obs, menu)
    if complete:
        opened["contents"] = counts
    entry = session._stash["containers"].get(opened["ref"])
    if not entry or entry["state"] == "lost":
        return
    for item in entry["items"].values():
        if complete and counts.get(item["name"], 0) < item["count"]:
            entry["state"] = "lost"
            entry["missing"] = item["name"]
            return
    if complete and entry["state"] == "testing" and entry.get("due"):
        test = entry["items"][entry["probe"]]
        if counts.get(test["name"]) == test["count"] and allowed(session, opened["ref"]):
            entry["state"] = "trusted"
            entry["verified_hour"] = session._stash["hours"]


def _probe(row, obs, opened, session):
    """Require one cheap, unequipped, uniquely identified item absent from the original contents."""
    name = row.get("label")
    stats = row.get("stats") or {}
    price = stats.get("value")
    inv = obs.get("possessions") or {}
    if (
        "contents" not in opened
        or name in opened["contents"]
        or not name
        or stats.get("count", 1) != 1
        or type(price) not in (float, int)
        or not 0 <= price <= 2
        or inv.get("items_complete") is not True
    ):
        return None
    matches = [i for i in inv.get("items") or [] if session.name_of(None, _id(i.get("id"))) == name]
    if len(matches) != 1:
        return None
    item = matches[0]
    if (
        item.get("count") == 1
        and item.get("equipped") is False
        and P.FORM_TYPES.get(item.get("ft")) in ("MISC", "INGR", "AMMO")
    ):
        return _id(item["id"])
    return None


def _control(obs, row):
    return next((t.get("n") for t in obs.get("menu_tiles") or [] if t.get("i") == row.get("_tile")), None)


def _clicked(obs, after, menu):
    """Physical menu_select clicks are aimed at the centre of the previously parsed tile."""
    delivered = after.get("delivered") or {}
    cursor = obs.get("cursor")
    if not cursor or not (delivered.get("btn_down") and delivered.get("btn_up")):
        return {}
    dx, dy = delivered.get("mouse_dx", 0), delivered.get("mouse_dy", 0)
    x, y = cursor[0] + dx, cursor[1] + dy

    def aimed(px):
        # menu_select nudges a stationary cursor by two pixels so the UI re-picks the tile.
        nudged = dx == 2 and abs(dy) < 2 and abs(round(px[0] - cursor[0])) < 2
        return (abs(px[0] - x) <= 1 or nudged) and abs(px[1] - y) <= 1

    hits = [r for r in menu.get("options", []) if r.get("_px") and aimed(r["_px"])]
    return hits[0] if len(hits) == 1 else {}


def _transfer(session, opened, before, after, menu, row, quantity=None):
    delta = belongings.inventory_change(before, after, session.name_of)
    if not delta.get("items") or delta["more"] or len(delta["items"]) != 1:
        return
    item = delta["items"][0]
    fid, name, change = item["id"], item["name"], item["delta"]
    deposit = change < 0
    if menu.get("showing") != ("inventory" if deposit else "container"):
        return
    matches = [r for r in _rows(menu) if r["label"] == name]
    if row not in matches or (quantity is not None and abs(change) != quantity):
        return
    state = session._stash
    ref = opened["ref"]
    entry = state["containers"].get(ref)
    # A worn and a spare copy can occupy separate rows (nat_01_t). The unique click
    # and one form delta prove the count. A trial still needs an unambiguous item.
    if len(matches) > 1 and (entry or {}).get("state") != "trusted":
        return
    if not entry or entry["state"] == "untested":
        if change != -1 or _probe(matches[0], before, opened, session) != fid:
            return
        entry = state["containers"][ref] = dict(
            state="testing",
            cell=opened["cell"],
            base=opened["base"],
            pos=opened.get("pos"),
            place=opened.get("place"),
            probe=fid,
            items={},
            started=state["hours"],
        )
    _record(entry, fid, name, change, state["hours"], after, row["stats"].get("condition"))


def _record(entry, fid, name, change, hour, after, condition=None):
    items = entry["items"]
    previous = items.get(fid, {})
    count = previous.get("count", 0) - change
    if count > 0:
        items[fid] = dict(name=name, count=count, hour=hour, game_hour=_hour(after))
        # Gear with different wear shares one inventory ID but occupies separate menu rows.
        # Only a clicked row and the corresponding form delta can supply a condition receipt.
        if type(condition) is int and 0 <= condition <= 125:
            wear = Counter(previous.get("conditions", {}))
            wear[str(condition)] -= change
            if min(wear.values()) >= 0 and wear.total() == count:
                items[fid]["conditions"] = dict(+wear)
    else:
        items.pop(fid, None)
        if fid == entry.get("probe") and entry["state"] == "testing":
            entry["state"] = "untested"


def _take_all(session, before, after):
    """Take All can close the menu immediately. Require its click and a receipt for each tracked stack."""
    opened = session._stash_open
    if not opened or not (opened["cell"] == _id(before.get("cell_id")) == _id(after.get("cell_id"))):
        return
    entry = session._stash["containers"].get(opened["ref"])
    if not entry or entry["state"] == "lost" or not entry["items"]:
        return
    menu = _menu(session, before)
    if menu.get("showing") != "container" or menu.get("barter"):
        return
    if _control(before, _clicked(before, after, menu)) != "cont_button_take_all":
        return
    # inventory_change is paged for display. Here a single click can recover more than a page.
    counts = []
    for obs in (before, after):
        inv = obs.get("possessions") or {}
        if inv.get("items_complete") is not True or not isinstance(inv.get("items"), list):
            return
        stacks = {}
        for row in inv["items"]:
            fid, n = _id(row.get("id")), row.get("count")
            if not fid or type(n) is not int or n < 0:
                return
            stacks[fid] = stacks.get(fid, 0) + n
        counts.append(stacks)
    old, new = counts
    for fid, item in list(entry["items"].items()):
        received = new.get(fid, 0) - old.get(fid, 0)
        if received > 0:
            _record(entry, fid, item["name"], received, session._stash["hours"], after)


def observe(session, before, after, action=None):
    """Called on physical steps, including the click that accepts a quantity dialog."""
    if not before or not after:
        return
    state = _state(session)
    _time(state, before, after)
    top, prev = _top(after), _top(before)
    if prev == MENU and top != QUANTITY and (after.get("delivered") or {}).get("btn_up"):
        _take_all(session, before, after)
    if top not in (MENU, QUANTITY):
        session._stash_open = session._stash_pending = None
        return
    cell = _id(after.get("cell_id"))
    delivered = after.get("delivered") or {}
    if not cell or cell != _id(before.get("cell_id")) or after.get("mode") != 2:
        session._stash_open = session._stash_pending = None
        return
    if prev not in (MENU, QUANTITY):
        session._stash_open = session._stash_pending = None
        target = before.get("target") or {}
        ref = _id(target.get("ref"))
        if (
            top != MENU
            or before.get("mode") != 1
            or not (
                (action or {}).get("type") == "activate"
                or (
                    (action or {}).get("type") == "skill_step"
                    and action.get("kind") in {"loot_open", "stash_open"}
                )
            )
            or not delivered.get("key_down")
            or not (before.get("valid") or {}).get("target")
            or target.get("form_type") != 23
            or before.get("crime_warning") is not False
            or not allowed(session, ref)
        ):
            return
        place = _place(session, ref)
        if place.base != _id(target.get("base")) or place.cell != cell:
            return
        where = getattr(session, "world", None)
        pos = before.get("pos")
        session._stash_open = dict(
            ref=ref,
            base=place.base,
            cell=cell,
            pos=pos,
            place=where.location_label(cell, pos) if where else None,
        )
    # Track the direction of every stack dialog, even over a corpse or an unsafe container.
    if top == QUANTITY:
        if prev == MENU:
            side = _menu(session, before)
            session._stash_pending = {"menu": side, "row": _clicked(before, after, side)}
        return
    pending = session._stash_pending
    session._stash_pending = None
    opened = session._stash_open
    if not opened or opened["cell"] != cell:
        return
    menu = _menu(session, after)
    if menu.get("barter") or not allowed(session, opened["ref"]):
        session._stash_open = None
        return
    if prev in (MENU, QUANTITY) and menu.get("showing"):
        side = _menu(session, before)
        row = _clicked(before, after, side)
        if prev == QUANTITY:
            if pending and _control(before, row) == "quantity_button_okay":
                values = [int(x) for x in side.get("text", []) if str(x).isdigit()]
                if len(values) == 1:
                    _transfer(session, opened, before, after, pending["menu"], pending["row"], values[0])
        elif row.get("stats") and side.get("showing") == menu["showing"]:
            _transfer(session, opened, before, after, side, row)
    _inspect(session, opened, after, menu)


def check_action(session, obs, visible, parsed):
    """Reject unsafe inventory-side transfers before the click, including quantity confirmation."""
    action = parsed.get("action", parsed) if isinstance(parsed, dict) else None
    top = _top(obs)
    if not isinstance(action, dict) or top not in (MENU, QUANTITY):
        return
    kind = action.get("type")
    if kind not in ("menu_select", "activate", "press"):
        return
    state = _state(session)
    if top == QUANTITY and session._stash_pending is None:
        return  # e.g. an inventory drop
    menu = _menu(session, obs)
    side = menu if top == MENU else session._stash_pending["menu"]
    if side.get("barter") or side.get("showing") == "container":
        return
    if kind == "press" and action.get("key") in ("tab", "esc"):
        return
    row = next((o for o in menu.get("options", []) if o.get("i") == action.get("option")), {})
    control = _control(obs, row)
    if (
        kind == "menu_select"
        and not row.get("stats")
        and (
            row.get("_scroll_only")
            or control
            in (
                "cont_icon_cont_off",
                "cont_icon_inv_off",
                "cont_button_exit",
                "quantity_button_cancel",
                "cont_p1_tab",
                "cont_p2_tab",
                "cont_p3_tab",
                "cont_p4_tab",
                "cont_p5_tab",
            )
        )
    ):
        return
    opened = session._stash_open
    if not opened or opened["cell"] != _id(obs.get("cell_id")) or not allowed(session, opened["ref"]):
        raise P.ActionError("No verified non-respawning container with permission. Do not deposit here.")
    entry = state["containers"].get(opened["ref"]) or {}
    if entry.get("state") == "trusted":
        from vibqa.play import market

        # Menu rows have names but no form IDs. A same-name copy could be the one
        # reserved for practice. A quantity dialog must check its original item.
        kept = market.kept(session)
        if kept:
            item = session._stash_pending["row"] if top == QUANTITY else row
            name = item.get("label")
            if kind != "menu_select" or not item.get("stats") or not name:
                raise P.ActionError("Choose a named inventory row so practice gear can be checked.")
            for fid in kept:
                gear = session.apparel.weapons.get(fid) or session.apparel.by_id[fid]
                if name in (gear.name, session.name_of(None, fid)):
                    raise P.ActionError(f"Keep {name}. It is the best or the practice piece of its kind.")
        return
    if (
        kind == "menu_select"
        and menu.get("showing") == "inventory"
        and entry.get("state", "untested") == "untested"
        and _probe(row, obs, opened, session)
    ):
        return
    raise P.ActionError(
        "Untrusted storage. Inspect all contents first, then test one cheap loose item worth at most 2 gold."
    )


def summary(session, obs, visible=None):
    state = _state(session)
    inv = obs.get("possessions") or {}
    available = inv.get("items_complete") is True
    carried = {_id(i.get("id")) for i in inv.get("items") or [] if i.get("count", 0) > 0}
    result = {}
    for ref, entry in state["containers"].items():
        row = deepcopy(entry)
        row["permitted"] = allowed(session, ref)
        if "away" in row:
            elapsed = state["hours"] - row.pop("away")
            row["due"] = _due(elapsed)
            row["hours_away"] = round(elapsed, 2)
        if available and row["state"] == "trusted":
            row["missing_from_pack"] = [it["name"] for fid, it in row["items"].items() if fid not in carried]
        if row["permitted"] and row["state"] == "trusted":
            # Annotate the copy only. The receipt keeps the name seen at deposit.
            for fid, item in row["items"].items():
                if advice := bonuses.of(session, fid):
                    item.update(gives=advice["gives"], wear=advice["wear"])
        result[ref] = row
    open_ref = (session._stash_open or {}).get("ref")
    target = obs.get("target") or {}
    if (
        target.get("form_type") == 23
        and (obs.get("valid") or {}).get("target")
        and obs.get("crime_warning") is False
    ):
        open_ref = _id(target.get("ref"))
    cell = _id(obs.get("cell_id"))
    nearby = {r["ref"]: r for r in P.nearby_raw(obs) if r["type"] == "CONT" and not r["destroyed"]}
    disclosed = v3.nearby_refs(visible or {})
    if open_ref and allowed(session, open_ref):
        place = _place(session, open_ref)
        if place.cell == cell and place.base == _id(target.get("base")):
            result.setdefault(
                open_ref, dict(state="untested", cell=place.cell, base=place.base, permitted=True)
            )
        else:
            open_ref = None
    if (
        not any(row["state"] != "lost" and row["permitted"] for row in result.values())
        and obs.get("mode") == 1
    ):
        # Approach only a live, disclosed candidate. At the crosshair we still require a legal activation.
        for ref, candidate in sorted(nearby.items(), key=lambda pair: pair[1]["dist"]):
            if ref == _id(target.get("ref")) or ref not in disclosed or not allowed(session, ref):
                continue
            place = _place(session, ref)
            if ref not in result and place.cell == cell and place.base == candidate["base"]:
                result[ref] = dict(
                    state="untested", cell=cell, base=place.base, permitted=True, name=place.name
                )
                break
    cap, weight = inv.get("carry_capacity"), inv.get("carry_weight")
    out = {"containers": result}
    if open_ref:
        out["current_ref"] = open_ref
    if type(cap) in (int, float) and type(weight) in (int, float) and cap - weight < MIN_SPARE:
        from vibqa.play import loot, market

        # nat_01_w m60 saw both "store spare gear" and "nothing spare" on the same turn.
        # Skip empty trips here so a due trial elsewhere can still be offered.
        current = (getattr(session, "cur", None) or {}).get("possessions")
        spare = market.spare(session) if available and current == inv else []
        packing = market.packing(session) and available
        worth_storing = packing or sum(w for w, _ in spare) >= market.WORTH_STORING
        trusted = any(r["permitted"] and r["state"] == "trusted" for r in result.values())
        for ref, row in sorted(result.items(), key=lambda pair: (pair[0] != open_ref, pair[0] not in nearby)):
            if not row["permitted"] or row["state"] == "lost":
                continue
            if row["state"] == "trusted" and not worth_storing:
                continue
            # After the first safe site, finish extra trials in passing. Do not travel for one.
            if trusted and row["state"] != "trusted" and ref != open_ref and not (
                ref in disclosed and ref in nearby and nearby[ref]["base"] == row["base"]
                and row["cell"] == cell and nearby[ref]["dist"] <= loot.REACH
            ):
                continue
            if row["state"] == "testing" and not row.get("due"):
                continue
            if ref == open_ref and obs.get("mode") == 1 and allowed(session, ref):
                action = (
                    {"type": "stash", "direction": "deposit"} if packing and row["state"] == "trusted"
                    else {"type": "activate"}
                    if row["state"] == "trusted"
                    else {"type": "stash", "direction": "test"}
                )
            elif ref in nearby and ref in disclosed and nearby[ref]["base"] == row["base"]:
                action = {"type": "go_to", "ref": ref}
            elif row.get("place") and row["place"] != "Cyrodiil wilderness" and len(row["place"]) <= 90:
                action = {"type": "survey", "query": row["place"].removeprefix("Near ")}
            else:
                continue
            purpose = "Check the storage trial"
            if packing and row["state"] == "trusted":
                purpose = "Store ingredients and alchemy tools, the last step before Kvatch,"
            elif row["state"] == "trusted":
                weight, name = spare[0]
                purpose = f"Store spare gear such as {name} ({weight:g} weight)"
            out.update(visit=f"{purpose} at {ref} ({row.get('place') or row['cell']})", action=action)
            break
    if any(r["state"] in ("untested", "testing") for r in result.values()):
        out["test"] = (
            "Aim at the container and use stash direction=test for one cheap item. "
            "Leave this cell for >72 game hours, then repeat to check."
        )
    if open_ref in result and result[open_ref]["state"] == "trusted" and result[open_ref]["permitted"]:
        out["transfer"] = (
            "Use stash direction=deposit or withdraw with item ID from consult inventory or "
            "this stash and an optional count (default 1)."
        )
    return out if result or "visit" in out else {}


def _menu_pick(run, row):
    """All authored clicks go through the manual deposit guard as well."""
    session = run.s
    check_action(session, session.cur, {}, {"type": "menu_select", "option": row["i"]})
    return run.pick(row["i"]) in {"clicked", "scrolled"}


def _find_rows(run, side, name):
    """Scan a bounded number of visible pages. Never use a cached index after scrolling."""
    session = run.s
    for _ in range(12):
        menu = _menu(session, session.cur)
        if menu.get("showing") != side or menu.get("barter") or not session._stash_open:
            return None
        rows = _rows(menu)
        if name is None:
            for row in rows:
                if _probe(row, session.cur, session._stash_open, session):
                    return [row]
        else:
            matches = [r for r in rows if r["label"] == name]
            if matches:
                return matches
        down = next(
            (o for o in menu["options"] if o.get("_scroll_only") and o["label"] == "Scroll down"), None
        )
        if not down or not _menu_pick(run, down):
            return None
    return None


def _split_row(items, fid, name, rows):
    """Choose the best condition among confirmed copies. Menu labels alone are ambiguous."""
    if any(other != fid and item["name"] == name for other, item in items.items()):
        return None
    receipt = items.get(fid, {})
    visible = Counter()
    for row in rows:
        condition = row["stats"].get("condition")
        if type(condition) is not int or row["stats"].get("count", 1) != 1:
            return None
        visible[str(condition)] += 1
    if visible.total() == receipt.get("count") and dict(visible) == receipt.get("conditions"):
        return max(rows, key=lambda r: r["stats"]["condition"])
    return None


def _move_stack(run, ref, fid, name, count, deposit):
    from vibqa.play import skills

    session = run.s
    moved = 0
    split = False
    # Small stacks transfer one per click. Larger stacks open a quantity dialog.
    for _ in range(3):
        rows = _find_rows(run, "inventory" if deposit else "container", name)
        if not rows or (session._stash_open or {}).get("ref") != ref:
            break
        entry = _state(session)["containers"].get(ref, {})
        row = rows[0]
        # Check the last copy even if we closed the menu and resumed from a checkpoint.
        receipt = entry.get("items", {}).get(fid, {})
        last_copy = not deposit and receipt.get("count") == 1 and "conditions" in receipt
        split = split or len(rows) > 1 or last_copy
        if split:
            if deposit:
                break
            row = _split_row(entry.get("items", {}), fid, name, rows)
            if not row or count > 3:
                return dict(
                    outcome="ambiguous", item=fid, name=name, count=moved, menu_open=True,
                    hint=f"Check the remaining {name} by condition. Take only a known copy or Exit.",
                )
        if fid is None:
            fid = _probe(row, session.cur, session._stash_open, session)
            name = row["label"]
        before = receipt.get("count", 0)
        # A split match proves the whole remaining count. Re-read the rows after each click.
        available = before if split else row["stats"].get("count", 1)
        if not fid or available < count - moved or row.get("equipped"):
            break
        if deposit:
            pack = session.cur.get("possessions") or {}
            matching = [i for i in pack.get("items", ()) if session.name_of(None, _id(i.get("id"))) == name]
            if (
                pack.get("items_complete") is not True
                or len(matching) != 1
                or _id(matching[0].get("id")) != fid
                or matching[0].get("equipped") is not False
                or matching[0].get("count") != available
            ):
                break
        elif before != available or (fid in ("0000000A", "0000000F") and count - moved != available):
            # The game always takes all gold and lockpicks. Never incidentally take a pre-existing stack.
            break
        _menu_pick(run, row)
        if _top(session.cur) == QUANTITY:
            chosen = skills.set_quantity(session, count - moved)
            run.frames += chosen["frames"]
            run.steps += chosen["steps"]
            menu = _menu(session, session.cur)
            ok = next(
                (o for o in menu.get("options", []) if _control(session.cur, o) == "quantity_button_okay"),
                None,
            )
            pending = session._stash_pending or {}
            if (
                chosen["outcome"] != "set"
                or not ok
                or pending.get("row") != row
                or [int(s) for s in menu.get("text", []) if str(s).isdigit()] != [count - moved]
            ):
                break
            _menu_pick(run, ok)
        entry = _state(session)["containers"].get(ref, {})
        after = entry.get("items", {}).get(fid, {}).get("count", 0)
        received = (after - before) if deposit else (before - after)
        if received <= 0 or entry.get("state") == "lost":
            break
        moved += received
        if moved >= count:
            break
    return dict(
        outcome=("deposited" if deposit else "withdrawn") if moved == count else "unconfirmed",
        item=fid,
        name=name,
        count=moved,
    )


def _pack(run, ref):
    """One pass down the pack: leave what `market.to_pack` names, until there is room enough."""
    from vibqa.play import market

    session, stored, tried = run.s, {}, set()
    want = market.to_pack(session)
    for _ in range(60):
        source = session.cur.get("possessions") or {}
        if source.get("carry_capacity", 0) - source.get("carry_weight", 0) >= market.PACK_ROOM:
            break
        menu = _menu(session, session.cur)
        if menu.get("showing") != "inventory" or (session._stash_open or {}).get("ref") != ref:
            break
        name = next((r["label"] for r in _rows(menu) if r["label"] in want and r["label"] not in tried), None)
        if name:
            tried.add(name)
            fid, count = want[name]
            if n := _move_stack(run, ref, fid, name, count, True)["count"]:
                stored[name] = n
            continue
        down = next((o for o in menu.get("options", ()) if o.get("_scroll_only")
                     and o["label"] == "Scroll down"), None)
        if not down or not _menu_pick(run, down):
            break
    source = session.cur.get("possessions") or {}
    room = source.get("carry_capacity", 0) - source.get("carry_weight", 0)
    return dict(outcome="deposited" if stored else "done" if room >= market.PACK_ROOM else "unconfirmed",
                stored=stored, spare_weight=round(room))


def _transfer_open(run, ref, action):
    session = run.s
    if (session._stash_open or {}).get("ref") != ref:
        return dict(outcome="unconfirmed")
    entry = _state(session)["containers"].get(ref, {})
    state = entry.get("state", "untested")
    direction = action.get("direction")
    if direction == "test" and state != "untested":
        return dict(outcome=state)
    if state == "lost" or (direction == "deposit" and state != "trusted"):
        return dict(outcome="refused", hint="Test this container before storing gear.")
    fid = _id(action.get("item"))
    count = action.get("count", 1)
    if type(count) is not int or not 1 <= count <= 999999 or (direction == "test" and count != 1):
        return dict(outcome="refused")
    name = session.name_of(None, fid) if fid else None
    if direction == "deposit" and "item" not in action:
        from vibqa.play import market

        if not market.packing(session):
            return dict(outcome="refused", hint="Name the item to store. All at once is for the end, when "
                        "only the carry weight is missing.")
        menu = _menu(session, session.cur)
        button = next(
            (o for o in menu.get("options", []) if _control(session.cur, o) == "cont_icon_inv_off"), None
        )
        if menu.get("showing") != "container" or not button or not _menu_pick(run, button):
            return dict(outcome="unconfirmed")
        return _pack(run, ref)
    if (direction != "test" or "item" in action) and not name:
        return dict(outcome="refused", hint="Choose a known inventory or stash item.")
    if direction == "deposit":
        from vibqa.play import market

        if fid in market.bound(session):
            return dict(outcome="refused", hint=f"{name} is a quest item. It cannot be stored, and it weighs "
                        "nothing.")
        if fid in market.kept(session):
            return dict(outcome="refused", hint=f"Keep {name}: the best or the practice piece of its kind.")
    if direction == "withdraw":
        stored = entry.get("items", {}).get(fid, {})
        if stored.get("count", 0) < count or stored.get("name") != name:
            return dict(outcome="refused", hint="Withdraw only recorded deposits.")
    else:
        menu = _menu(session, session.cur)
        if direction == "deposit":
            # A later withdrawal must match the recorded stack exactly. Avoid mixing it with
            # untracked stock or a different item of the same name in the container.
            recorded = entry["items"].get(fid, {}).get("count", 0)
            matching = [r for r in _rows(menu) if r["label"] == name]
            if len(matching) > 1 or (matching and matching[0]["stats"].get("count", 1) != recorded):
                return dict(outcome="refused", hint="An unrelated stack with that name is here.")
        button = next(
            (o for o in menu.get("options", []) if _control(session.cur, o) == "cont_icon_inv_off"), None
        )
        if menu.get("showing") != "container" or not button or not _menu_pick(run, button):
            return dict(outcome="unconfirmed")
    return _move_stack(run, ref, fid, name, count, direction != "withdraw")


def transfer(session, action):
    """One model action at the crosshair. State changes only through observe on the actual steps."""
    from vibqa.play import loot, preparation, skills

    refused = dict(outcome="refused", frames=0, steps=0)
    # Only preparation sessions observe transfers and checkpoint the ledger.
    if not preparation.active(getattr(session, "goal", None)):
        return {**refused, "hint": "Storage trials require a preparation goal."}
    obs = session.cur
    target = obs.get("target") or {}
    ref = skills._target_ref(obs)
    if (
        obs.get("mode") != 1
        or action.get("direction") not in ("test", "deposit", "withdraw")
        or not ref
        or target.get("form_type") != 23
        or not (obs.get("valid") or {}).get("target")
        or obs.get("crime_warning") is not False
        or obs.get("fade_lock")
        or any(str(line).strip().casefold() in P.LOCK_PROMPTS for line in obs.get("hud") or [])
        or not allowed(session, ref)
    ):
        return {**refused, "hint": "Target an unlocked non-respawning container with permission."}
    place = _place(session, ref)
    if place.cell != _id(obs.get("cell_id")) or place.base != _id(target.get("base")):
        return refused
    if skills._hostiles(obs, skills.HOSTILE_NEAR):
        return {**refused, "outcome": "hostile_near"}
    run = loot._Search(session)
    run.step({"type": "activate"}, "stash_open")
    try:
        result = _transfer_open(run, ref, action)
    except P.ActionError as exc:
        result = dict(outcome="refused", hint=str(exc))
    if not result.get("menu_open") and _top(session.cur) in (MENU, QUANTITY) and not run.close():
        result["menu_open"] = True
    entry = _state(session)["containers"].get(ref, {})
    return {
        **result,
        "ref": ref,
        "state": entry.get("state", "untested"),
        "steps": run.steps,
        "frames": run.frames,
    }
