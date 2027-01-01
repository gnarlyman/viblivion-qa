"""Storage for spare gear, with a ledger that belongs to the save. Neither model notes nor a container's
display name identify a stash.

The game data says which containers it never fills again, and `allowed` takes only those that she may use.
A first deposit used to be a test, checked after three days away. In all recorded games six containers were
tested, and none ever lost a thing in up to 1,215 hours. shara_after could not even begin a test: it needed a
single thing worth two gold at most, and she only carried stacks (AI-386)."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import belongings, bonuses, housing, quest_spots, quest_uses, v3
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.ui import menus

GUILDS = {"0002228F", "00022296"}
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
def _places(paths: E.Files, _: str) -> dict[str, Place]:
    """Index only static, unscripted CONT refs. Cell ownership/rank apply independently."""
    bases = {}
    cells = {}
    refs = []
    for _, fid, data in E.records(paths, {b"CONT"}):
        x = dict(E._subrecords(data))
        if len(x.get(b"DATA", b"")) == 5 and not x[b"DATA"][0] & 2 and b"SCRI" not in x:
            bases[fid] = E._zstr(x.get(b"FULL", b""))
    for kind, flags, fid, _, cell, read in E.placed(paths, {b"CELL", b"REFR"}):
        if flags & (E.DELETED | 0x800):
            continue
        x = dict(E._subrecords(read()))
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


def load(master: Path, plugins: E.Plugins = None) -> dict[str, Place]:
    return _places(*E.active(master, plugins))


def _place(session, ref):
    if not (fid := _id(ref)):
        return None
    if not hasattr(session, "_stash_places"):
        try:
            path = session.cfg.game_dir / "Data/Oblivion.esm"
            session._stash_places = load(path, getattr(session, "plugins", None))
        except (OSError, ValueError):
            return None
    found = session._stash_places.get(fid)
    if found is not None:
        return found
    return _home_place(session, fid)


def _home_place(session, fid: str) -> Place | None:
    if (hc := housing.active_containers(session).get(fid)) is None:
        return None
    return Place(hc.base, hc.cell, None, 0, hc.name)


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


def _awaits(session, ref) -> tuple[quest_uses.Taker | None, dict[str, str]]:
    """The chest itself when it waits for something she carries, and {form: name} of that. It is no storage:
    nothing of it goes into the ledger."""
    hits = [hit for hit in quest_uses.to_put_in(session) if hit[0].ref == _id(ref)]
    return (hits[0][0] if hits else None), {form: name for _, form, name in hits}


def _served(session, ref) -> dict[str, str]:
    """One more chest has what it waited for: a way may be open now, and with the last of them it is."""
    from vibqa.play import skills

    given = _state(session).setdefault("given", [])
    here = {taker.ref for taker in quest_uses.takers_here(session)}
    if ref not in given:
        given.append(ref)
    skills.place_changed(session, session.cur)
    done = len(here.intersection(given))
    return {"chests_served": f"{done} of {len(here)}", **({} if done < len(here) else {
        "hint": "Every chest here has what it waited for. What they shut off stands open now: go to what the "
                "quest is about, also where the way was barred before."})}


def keeps(session) -> bool:
    """Whether her own storage, and the places she has searched, are remembered: in every part of a career.
    life_01_028 walked past her sack on the way to Kvatch and took all of it along again."""
    from vibqa.play import preparation

    return preparation.career(session)


def restore(session, node=None):
    """Start from this save only, including across goals. No global state or open menus survive a load."""
    saved = (node or {}).get("stash")
    session._stash = (
        deepcopy(saved)
        if isinstance(saved, dict) and saved.get("version") == 1
        else {"version": 1, "hours": 0.0, "containers": {}}
    )
    for entry in session._stash["containers"].values():  # tests that were still going on
        if entry.get("state") in ("testing", "untested"):
            entry["state"] = "trusted"
        for key in ("probe", "away", "due", "started"):
            entry.pop(key, None)
    session._stash_open = None
    session._stash_pending = None


def _state(session):
    if not hasattr(session, "_stash"):
        restore(session, getattr(session, "node", None))
    return session._stash


def checkpoint(session):
    housing.sync_receipts(session)
    snap = deepcopy(_state(session))
    if homes := housing.brief(session):
        snap["homes"] = deepcopy(homes)
    else:
        snap.pop("homes", None)
    return snap


def _hour(o):
    value = o.get("game_hour")
    return value if type(value) in (int, float) and 0 <= value < 24 else None


def _time(state, before, after):
    # Only count observed forward spans. A complete day skipped between identical samples earns zero.
    start, stop = _hour(before), _hour(after)
    if start is not None and stop is not None:
        delta = stop - start
        if delta < -12:
            delta += 24
        if delta > 0:
            state["hours"] += delta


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
    # and one form delta prove the count.
    if not entry:
        if not deposit:
            return  # what was in it before is loot
        entry = state["containers"][ref] = dict(
            state="trusted",
            cell=opened["cell"],
            base=opened["base"],
            pos=opened.get("pos"),
            place=opened.get("place"),
            items={},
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
    housing.sync_receipts(session, after)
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
        chest, given = _awaits(session, ref)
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
            or not (chest or allowed(session, ref))
        ):
            return
        place = chest or _place(session, ref)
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
            **({"takes": given} if chest else {}),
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
    if not opened or opened["cell"] != cell or opened.get("takes"):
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


def _gone(entry):
    return f"{entry.get('missing') or 'Something'} is gone from this container. Use another."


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
    if opened and opened["cell"] == _id(obs.get("cell_id")) and (takes := opened.get("takes")):
        item = session._stash_pending["row"] if top == QUANTITY else row
        if item.get("label") not in takes.values():
            raise P.ActionError(f"Only {' or '.join(takes.values())} belongs in here.")
        return
    if not opened or opened["cell"] != _id(obs.get("cell_id")) or not allowed(session, opened["ref"]):
        raise P.ActionError("No verified non-respawning container with permission. Do not deposit here.")
    entry = state["containers"].get(opened["ref"]) or {}
    if entry.get("state") == "lost":
        raise P.ActionError(_gone(entry))
    from vibqa.play import market

    # Menu rows have names but no form IDs. A same-name copy could be the one
    # reserved for practice. A quantity dialog must check its original item.
    kept = market.stays(session)
    protected = housing.protected_names(session)
    if kept or protected:
        item = session._stash_pending["row"] if top == QUANTITY else row
        name = item.get("label")
        if kind != "menu_select" or not item.get("stats") or not name:
            raise P.ActionError("Choose a named inventory row so practice gear can be checked.")
        if protected and name.casefold() in protected:
            raise P.ActionError(f"Keep {name}: it is a house key or furnishing receipt.")
        for fid in kept:
            gear = session.apparel.weapons.get(fid) or session.apparel.by_id.get(fid)  # a staff is neither
            if name in (gear and gear.name, session.name_of(None, fid)):
                raise P.ActionError(f"Keep {name}. It is the best or the practice piece of its kind.")


def summary(session, obs, visible=None):
    state = _state(session)
    housing.sync_receipts(session, obs)
    inv = obs.get("possessions") or {}
    available = inv.get("items_complete") is True
    carried = {_id(i.get("id")) for i in inv.get("items") or [] if i.get("count", 0) > 0}
    result = {}
    for ref, entry in state["containers"].items():
        row = deepcopy(entry)
        row["permitted"] = allowed(session, ref)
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
                open_ref, dict(state="trusted", cell=place.cell, base=place.base, permitted=True, items={})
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
                    state="trusted", cell=cell, base=place.base, permitted=True, name=place.name, items={}
                )
                break
    for ref, row in _home_storage(session).items():
        if ref not in result:
            result[ref] = {**deepcopy(row), "permitted": True}
    cap, weight = inv.get("carry_capacity"), inv.get("carry_weight")
    out = {"containers": result}
    if open_ref:
        out["current_ref"] = open_ref
    if type(cap) in (int, float) and type(weight) in (int, float) and cap - weight < MIN_SPARE:
        from vibqa.play import market

        # nat_01_w m60 saw both "store spare gear" and "nothing spare" on the same turn.
        current = (getattr(session, "cur", None) or {}).get("possessions")
        spare = market.to_store(session) if available and current == inv else []
        packing = market.packing(session) and available
        worth_storing = packing or sum(row[0] for row in spare) >= market.WORTH_STORING
        for ref, row in sorted(result.items(), key=lambda pair: (pair[0] != open_ref, pair[0] not in nearby)):
            if not row["permitted"] or row["state"] == "lost" or not worth_storing:
                continue
            if ref == open_ref and obs.get("mode") == 1 and allowed(session, ref):
                action = {"type": "stash", "direction": "deposit"}
            elif ref in nearby and ref in disclosed and nearby[ref]["base"] == row["base"]:
                action = {"type": "go_to", "ref": ref}
            elif row.get("place") and row["place"] != "Cyrodiil wilderness" and len(row["place"]) <= 90:
                action = {"type": "survey", "query": row["place"].removeprefix("Near ")}
            else:
                continue
            purpose = "Store ingredients, alchemy tools and practice gear, the last step before Kvatch,"
            if not packing:
                weight, name = spare[0][:2]
                purpose = f"Store spare gear such as {name} ({weight:g} weight)"
            out.update(visit=f"{purpose} at {ref} ({row.get('place') or row['cell']})", action=action)
            break
    if open_ref in result and result[open_ref]["state"] == "trusted" and result[open_ref]["permitted"]:
        out["transfer"] = (
            "Use stash direction=deposit without an item to store all spare gear that is not for sale. "
            "For one thing, deposit or withdraw takes its item ID and an optional count (default 1)."
        )
    return out if result or "visit" in out else {}


def _home_storage(session) -> dict[str, dict[str, Any]]:
    """Top-ranked active safe chest per owned home that does not yet have a trusted recorded container."""
    recorded_cells = {
        row.get("cell")
        for row in (_state(session).get("containers") or {}).values()
        if row.get("state") == "trusted" and row.get("cell")
    }
    homes = housing.status(session)
    out: dict[str, dict[str, Any]] = {}
    for home in homes:
        if not home["containers"]:
            continue
        if recorded_cells.intersection(home["cells"]):
            continue
        hc = home["containers"][0]
        out[hc.ref] = dict(
            state="trusted",
            cell=hc.cell,
            base=hc.base,
            pos=None,
            place=hc.home_name,
            name=hc.name,
            home_id=hc.home_id,
            city=hc.city,
            items={},
        )
    return out


def _rank_destinations(session, obs, kept: dict[str, dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Order storage destinations: aimed/nearby, current cell, same-city owned home, nearest walk."""
    import math

    obs = obs or {}
    cell = _id(obs.get("cell_id"))
    pos = obs.get("pos")
    aimed = _id((obs.get("target") or {}).get("ref")) if obs.get("crime_warning") is False else None
    world = getattr(session, "world", None)
    cur_region = ""
    if cell and world is not None and callable(fn := getattr(world, "region", None)):
        try:
            cur_region = str(fn(cell) or "")
        except Exception:  # noqa: BLE001
            cur_region = ""
    stops = list(getattr(session, "discovered_stops", ()) or ())
    home_cells = {
        cid: h["city"]
        for h in housing.status(session)
        for cid in h["cells"]
    }

    def key(pair: tuple[str, dict[str, Any]]) -> tuple[Any, ...]:
        ref, row = pair
        row_cell = row.get("cell")
        is_home = bool(row.get("home_id") or row_cell in home_cells)
        city = str(row.get("city") or home_cells.get(row_cell, "")).casefold()
        same_city_home = is_home and bool(cur_region and city and city in cur_region.casefold())
        walk_cost = math.inf
        if (
            cell
            and pos
            and row_cell
            and world is not None
            and callable(fn := getattr(world, "walks_to", None))
        ):
            try:
                est = fn(cell, pos, row_cell, row.get("pos"), stops)
            except Exception:  # noqa: BLE001
                est = None
            if est is not None and math.isfinite(est[0]):
                walk_cost = float(est[0])
        if ref == aimed:
            tier = 0
        elif cell and row_cell == cell:
            tier = 1
        elif same_city_home:
            tier = 2
        elif is_home and math.isfinite(walk_cost):
            tier = 3
        elif math.isfinite(walk_cost):
            tier = 4
        elif is_home:
            tier = 5
        else:
            tier = 6
        return (tier, walk_cost, not is_home, str(row.get("place") or ""), ref)

    return sorted(kept.items(), key=key)


def own(session) -> dict[str, dict[str, Any]]:
    """The containers she may still use as storage, including unseeded owned safe homes."""
    kept = {
        ref: row
        for ref, row in (_state(session).get("containers") or {}).items()
        if row.get("state") == "trusted" and allowed(session, ref)
    }
    for ref, row in _home_storage(session).items():
        kept.setdefault(ref, row)
    return kept


def next_step(session, obs, visible) -> dict[str, Any] | None:
    """What to do next to put the spare gear away. rt_shara_15 walked across Chorrol to her guild tower for
    that, and left again: neither model could say it (AI-593)."""
    from vibqa.play import market

    aimed = _id((obs.get("target") or {}).get("ref")) if obs.get("crime_warning") is False else None
    near = v3.nearby_refs(visible)
    if waits := {chest.ref: form for chest, form, _ in quest_uses.to_put_in(session)}:
        if aimed in waits:
            return {"type": "stash", "direction": "deposit", "item": waits[aimed]}
        if ref := next((ref for ref in waits if ref in near), None):
            return {"type": "go_to", "ref": ref}
        # It stands in this place, out of sight. Nothing goes home before it has what it waits for.
        return {"type": "travel", "query": next(iter(waits))}
    if not (kept := own(session)) or not (market.to_store(session) or market.to_pack(session)):
        return None
    if aimed in kept:
        return {"type": "stash", "direction": "deposit"}
    ranked = _rank_destinations(session, obs, kept)
    if ref := next((ref for ref, _ in ranked if ref in near), None):
        return {"type": "go_to", "ref": ref}
    cell = _id(obs.get("cell_id"))
    places = [
        _place(session, ref).name if row.get("cell") == cell and _place(session, ref) else row.get("place")
        for ref, row in ranked
    ]
    where = next((place for place in places if place and place != "Cyrodiil wilderness"), None)
    return {"type": "travel", "query": where.removeprefix("Near ")} if where else None


def brief(session) -> dict[str, Any] | None:
    """Her storage for a planner: where it is, what is in it, and what of her things would go there. What a
    chest in this place waits for comes first."""
    from vibqa.play import market

    if waits := quest_uses.to_put_in(session):
        return {"first": [f"{name} goes into the {chest.name} {chest.ref} here, which waits for it"
                          for chest, _, name in waits]}
    if not (kept := own(session)):
        return None
    ranked = _rank_destinations(session, getattr(session, "cur", None) or {}, kept)
    spare = [f"{name} ({weight:g})" for weight, name, *_ in market.to_store(session)[:8]]
    out: dict[str, Any] = {
        "at": [row.get("place") for _, row in ranked],
        "holds": sorted({it["name"] for _, row in ranked for it in row["items"].values()})[:12],
        "would_go_in": spare,
    }
    by_place: dict[str, list[str]] = {}
    for _, row in ranked:
        place = str(row.get("place") or "").strip()
        if not place:
            continue
        names = sorted({it["name"] for it in row["items"].values()})
        if names or place not in by_place:
            prev = set(by_place.get(place, ()))
            by_place[place] = sorted(prev | set(names))[:12]
    if len(by_place) > 1 or any(row.get("home_id") for _, row in ranked):
        out["by_place"] = by_place
    return out


def _run(session):
    """All authored clicks go through the manual deposit guard as well."""
    from vibqa.play import loot

    class Run(loot._Search):
        def menu(self):
            return _menu(self.s, self.s.cur)

        def pick(self, i):
            check_action(self.s, self.s.cur, {}, {"type": "menu_select", "option": i})
            return super().pick(i)

    return Run(session)


def _find_rows(run, side, name):
    """All copies, in view. Never use a cached index after scrolling."""
    menu = run.menu()
    if menu.get("showing") != side or menu.get("barter") or not run.s._stash_open:
        return None
    found = menus.rows(run, "container", name)
    return [r for r in _rows(run.menu()) if r["label"] == name] if found else None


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
    # Small stacks transfer one per click. Larger stacks open a quantity dialog. Copies in another condition
    # have a row each, and go one row at a time: onward_try_024 went between its crate and the smith with two
    # clubs that "unconfirmed" kept in the pack.
    for _ in range(3 if not deposit else 8):
        rows = _find_rows(run, "inventory" if deposit else "container", name)
        if not rows or (session._stash_open or {}).get("ref") != ref:
            break
        entry = _state(session)["containers"].get(ref, {})
        row = rows[0]
        # Check the last copy even if we closed the menu and resumed from a checkpoint.
        receipt = entry.get("items", {}).get(fid, {})
        last_copy = not deposit and receipt.get("count") == 1 and "conditions" in receipt
        split = split or len(rows) > 1 or last_copy
        if split and deposit:
            row = min(rows, key=lambda r: r["stats"].get("condition") or 0)
        elif split:
            row = _split_row(entry.get("items", {}), fid, name, rows)
            if not row or count > 3:
                return dict(
                    outcome="ambiguous", item=fid, name=name, count=moved, menu_open=True,
                    hint=f"Check the remaining {name} by condition. Take only a known copy or Exit.",
                )
        before = receipt.get("count", 0)
        # A split match proves the whole remaining count. Re-read the rows after each click.
        available = (sum(r["stats"].get("count", 1) for r in rows) if deposit else
                     before if split else row["stats"].get("count", 1))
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
        run.pick(row["i"])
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
            run.pick(ok["i"])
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
    """One pass down the pack: leave all of `market.to_store`, or before Kvatch what `market.to_pack` names,
    until there is room enough."""
    from vibqa.play import market

    session, stored = run.s, {}
    packing = market.packing(session)
    want = {session.name_of(None, fid) or name: (fid, count)
            for _, name, fid, count in market.to_store(session)} | market.to_pack(session)
    protected = housing.protected_items(session)
    for name, (fid, count) in want.items():
        if _id(fid) in protected:
            continue
        source = session.cur.get("possessions") or {}
        if packing and source.get("carry_capacity", 0) - source.get("carry_weight", 0) >= market.PACK_ROOM:
            break
        if run.menu().get("showing") != "inventory" or (session._stash_open or {}).get("ref") != ref:
            break
        if n := _move_stack(run, ref, fid, name, count, True)["count"]:
            stored[name] = n
    source = session.cur.get("possessions") or {}
    room = source.get("carry_capacity", 0) - source.get("carry_weight", 0)
    return dict(outcome="deposited" if stored else "done" if packing and room >= market.PACK_ROOM
                else "unconfirmed",
                stored=stored, spare_weight=round(room))


def _to_her_side(run) -> bool:
    menu = run.menu()
    button = next((o for o in menu.get("options", []) if _control(run.s.cur, o) == "cont_icon_inv_off"), None)
    return menu.get("showing") == "container" and bool(button) and run.pick(button["i"]) in menus.MOVED


def _put_in(run, takes, fid):
    """One thing into the chest that waits for it. The chest may swallow it at once: only her pack tells."""
    if fid not in takes:
        return dict(outcome="refused", hint=f"Only {' or '.join(takes.values())} belongs in here.")
    if not _to_her_side(run) or not (rows := _find_rows(run, "inventory", takes[fid])):
        return dict(outcome="unconfirmed")
    run.pick(rows[0]["i"])
    pack = run.s.cur.get("possessions") or {}
    gone = pack.get("items_complete") is True and not quest_spots.carries(run.s, fid)
    return dict(outcome="deposited" if gone else "unconfirmed", item=fid, name=takes[fid], count=int(gone))


def _transfer_open(run, ref, action):
    session = run.s
    opened = session._stash_open or {}
    if opened.get("ref") != ref:
        return dict(outcome="unconfirmed")
    if (takes := opened.get("takes")) and action.get("direction") == "deposit":
        return _put_in(run, takes, _id(action.get("item")) or next(iter(takes)))
    entry = _state(session)["containers"].get(ref, {})
    direction = action.get("direction")
    if entry.get("state") == "lost":
        return dict(outcome="refused", hint=_gone(entry))
    fid = _id(action.get("item"))
    count = action.get("count", 1)
    if type(count) is not int or not 1 <= count <= 999999:
        return dict(outcome="refused")
    name = session.name_of(None, fid) if fid else None
    if direction == "deposit" and "item" not in action:
        from vibqa.play import market

        if (waits := [w for w in quest_uses.to_put_in(session) if w[0].ref != ref]) and (
                ref not in own(session) or not market.to_store(session)):
            expected = "; ".join(
                f"{item_name} ({item_form}) -> {chest.name} {chest.ref}"
                for chest, item_form, item_name in waits
            )
            chest, item_form, _ = waits[0]
            return dict(
                outcome="wrong_container",
                expected_ref=chest.ref,
                expected_item=item_form,
                hint=(
                    f"Wrong container ({ref}). Expected: {expected}. "
                    f"Use go_to {chest.ref} and stash deposit."
                ),
            )

        listed = (session.cur.get("possessions") or {}).get("items_complete") is True
        if not market.to_store(session) and not (
                market.to_pack(session) or market.packing(session) and not listed):
            # "unconfirmed" sent shara_after_018 back to the sack twice, from Anvil too.
            return dict(outcome="nothing_to_store", hint="Nothing that belongs here is left in your pack. "
                        + (market.advice(session) or "What you never use is for a merchant."))
        return _pack(run, ref) if _to_her_side(run) else dict(outcome="unconfirmed")
    if not name:
        return dict(outcome="refused", hint="Choose a known inventory or stash item.")
    if direction == "deposit":
        from vibqa.play import market
        from vibqa.play.ui import holdings

        if fid in holdings.bound(session):
            return dict(outcome="refused", hint=f"{name} is a quest item. It cannot be stored, and it weighs "
                        "nothing.")
        if fid in housing.protected_items(session):
            return dict(outcome="refused", hint=f"Keep {name}: it is a house key or furnishing receipt.")
        if fid in market.stays(session):
            return dict(outcome="refused", hint=f"Keep {name}: the best or the practice piece of its kind.")
    if direction == "withdraw":
        stored = entry.get("items", {}).get(fid, {})
        if stored.get("count", 0) < count or stored.get("name") != name:
            return dict(outcome="refused", hint="Withdraw only recorded deposits.")
    else:
        if direction == "deposit":
            # A later withdrawal must match the recorded stack exactly. Avoid mixing it with
            # untracked stock or a different item of the same name in the container.
            recorded = entry.get("items", {}).get(fid, {}).get("count", 0)
            matching = [r for r in _rows(run.menu()) if r["label"] == name]
            if len(matching) > 1 or (matching and matching[0]["stats"].get("count", 1) != recorded):
                return dict(outcome="refused", hint="An unrelated stack with that name is here.")
        if not _to_her_side(run):
            return dict(outcome="unconfirmed")
    return _move_stack(run, ref, fid, name, count, direction != "withdraw")


def transfer(session, action):
    """One model action at the crosshair. State changes only through observe on the actual steps."""
    from vibqa.play import preparation, skills

    refused = dict(outcome="refused", frames=0, steps=0)
    # Only preparation sessions observe transfers and checkpoint the ledger.
    if not preparation.active(getattr(session, "goal", None)):
        return {**refused, "hint": "Storage requires a preparation goal."}
    obs = session.cur
    target = obs.get("target") or {}
    ref = skills._target_ref(obs)
    chest, _ = _awaits(session, ref) if ref else (None, None)
    if (
        obs.get("mode") != 1
        or action.get("direction") not in ("deposit", "withdraw")
        or not ref
        or target.get("form_type") != 23
        or not (obs.get("valid") or {}).get("target")
        or obs.get("crime_warning") is not False
        or obs.get("fade_lock")
        or any(str(line).strip().casefold() in P.LOCK_PROMPTS for line in obs.get("hud") or [])
        or not (chest or allowed(session, ref))
    ):
        return {**refused, "hint": "Target an unlocked non-respawning container with permission."}
    place = chest or _place(session, ref)
    if place.cell != _id(obs.get("cell_id")) or place.base != _id(target.get("base")):
        return refused
    if skills._hostiles(obs, skills.HOSTILE_NEAR):
        return {**refused, "outcome": "hostile_near"}
    run = _run(session)
    run.step({"type": "activate"}, "stash_open")
    try:
        result = _transfer_open(run, ref, action)
    except P.ActionError as exc:
        result = dict(outcome="refused", hint=str(exc))
    if not result.get("menu_open") and _top(session.cur) in (MENU, QUANTITY) and not run.close():
        result["menu_open"] = True
    entry = _state(session)["containers"].get(ref, {})
    if chest and result.get("outcome") == "deposited":
        result.update(_served(session, ref))
    return {
        **result,
        "ref": ref,
        "state": entry.get("state", "trusted"),
        "steps": run.steps,
        "frames": run.frames,
    }
