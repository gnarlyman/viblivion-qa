"""Maintain uniquely identified worn gear through the personal Repair menu."""

from __future__ import annotations

from collections import Counter
from typing import Any

from vibqa.play import belongings, duel_notice, protocol, skills, v3

_NAVIGATION_LIMIT = 60  # only against a list that never ends
_REPAIR_LIMIT = 6
WORN_DOWN = 90  # percent. The one limit for repairs in the field, whoever asks for them: see `worn_down`
EXPERT = 75  # base Armorer from which the game lets the hammers go above full health (AI-883)
EXPERT_FULL = 125  # percent, the most they reach. A blade hits an eighth harder, armor is a quarter better
GOES = 2  # times in a row she opens the pack for it when something breaks it off
FAILING = 50  # percent. Below it she mends before she goes on, and nobody thinks it over (AI-818)
BLOWS = 50  # taken or blocked since wear was read: at 13 of 15 such saves a piece had lost 100 or more
_THRESHOLD = {"WEAP": WORN_DOWN, "ARMO": WORN_DOWN}
CALM = 1.2  # without hammers another piece has to be so many times better, or she would change all the time
SWAP = 0.2  # a copy in the pack that is so much better, as a share of its health, goes on instead


def full(session: Any) -> int:
    """The condition, in percent, up to which her own hammers mend. A smith stops at 100."""
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Armorer")
    return EXPERT_FULL if type(rank) is int and rank >= EXPERT else 100


def worn_down(session: Any) -> int:
    """Below this a piece is worth a hammer: as far from what she can reach as 90 is from 100."""
    return full(session) - (100 - WORN_DOWN)


def _wears(session: Any, fid: str) -> bool:
    """Staffs stand at 100 in the list of the hammers for good: they are fired, not worn down."""
    arm = getattr(getattr(session, "apparel", None), "weapons", {}).get(
        protocol.fmt_id(protocol.parse_hex_id(fid)) or "")
    return getattr(arm, "skill", None) != "Staff"


def copies(session: Any) -> list[tuple[str, str, float, float]]:
    """(ID, name, health of the worn copy, health of the best one in the pack), as shares of the full health,
    for what she wears and carries once more. As of the last save (AI-850)."""
    catalog = getattr(getattr(session, "training", None), "durability", None) or {}
    saved, whole = getattr(session, "saved_wear", None) or {}, getattr(session, "saved_whole", None) or ()
    spare, out = getattr(session, "saved_spare", None) or {}, []
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        fid = item.get("id")
        if (item.get("equipped") is not True or type(item.get("count")) is not int or item["count"] < 2
                or fid not in spare or fid not in catalog or fid not in saved and fid not in whole):
            continue
        _, name, top, _ = catalog[fid]
        if top:
            best = spare[fid]
            out.append((fid, name, saved[fid] / top if fid in saved else 1.0,
                        1.0 if best is None else best / top))
    return out


def better_copies(session: Any) -> list[str]:
    """What she wears down while a much better copy of it lies in the pack."""
    return [name for _, name, worn, spare in copies(session)
            if spare - worn >= SWAP or spare > worn == 0]


def swapped(session: Any, name: str) -> None:
    """The best copy of that is on now. The last save says otherwise until the next one."""
    catalog = getattr(getattr(session, "training", None), "durability", None) or {}
    for fid, label, worn, spare in copies(session):
        if label == name and spare > worn:
            top = catalog[fid][2]
            session.saved_wear.pop(fid, None)
            session.saved_whole = set(session.saved_whole) - {fid} | ({fid} if spare == 1 else set())
            if spare != 1:
                session.saved_wear[fid] = spare * top
            session.saved_spare[fid] = worn * top


def _worn_gear(session: Any, broken: bool = False) -> dict[str, str]:
    inventory = session.cur.get("possessions") or {}
    if inventory.get("items_complete") is not True:
        return {}
    catalog = getattr(getattr(session, "training", None), "durability", {})
    carried = [
        (item, catalog[item["id"]]) for item in inventory.get("items", ()) if item.get("id") in catalog
    ]
    names = Counter(gear[1] for _, gear in carried)
    from vibqa.play import chores  # it imports this module

    tool = broken and chores.blade_to_mend(session)
    # Mended as far as she can, it is not on the list of the hammers: its copy would be mended in its place.
    whole = {fid for fid, _, worn, _ in copies(session) if worn >= full(session) / 100}
    return {
        label: kind for item, (kind, label, _, enchanted) in carried
        if kind in _THRESHOLD and names[label] == 1 and belongings.hammers_mend(session, enchanted)
        and _wears(session, item["id"])
        and protocol.FORM_TYPES.get(item.get("ft")) == kind
        and (item.get("equipped") is True and type(item.get("count")) is int and item["count"] > 1
             and item["id"] not in whole
             or item.get("count") == 1 and (item.get("equipped") is True or broken and kind == "ARMO"
                                         and item["id"] in getattr(session, "broken_items", ()))
             or bool(tool) and item["id"] == tool[0])
    }


def worst(session: Any, otherwise: int | None = None) -> int | None:
    """The worst condition, in percent, of what is worn and hammers can mend, as of the last save.
    `otherwise`: when no wear was read at all.

    rt_shara_07 began with "repair, the worst at 13 percent" and hammers in the pack. That was Northwind, an
    enchanted sword. It clicked for 18 seconds, and was sent to do it again later (AI-551)."""
    catalog = getattr(getattr(session, "training", None), "durability", None) or {}
    saved, whole = getattr(session, "saved_wear", None) or {}, getattr(session, "saved_whole", None) or ()
    items = ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
    worn = [(i["id"], *catalog[i["id"]]) for i in items if i.get("equipped") is True and i["id"] in catalog]
    plain = [(fid, name, top) for fid, kind, name, top, magic in worn
             if kind in _THRESHOLD and top and belongings.hammers_mend(session, magic)
             and _wears(session, fid)]
    most = full(session)
    if worn and not plain:
        return most
    names = Counter(catalog[i["id"]][1] for i in items if i.get("id") in catalog)
    found = [(name, int(100 * saved[fid] / top) if fid in saved else 100) for fid, name, top in plain
             if fid in saved or fid in whole]
    # `_worn_gear` leaves a piece alone that shares its name with another. Sound as it is, it is no reason to
    # open the list again and again for the last points above 100.
    return min((most if names[name] > 1 and have >= WORN_DOWN else have for name, have in found),
               default=otherwise)


def shape(session: Any, item: dict[str, Any]) -> float:
    """What this piece is worth as a share of a sound one: as of the last save, and 1 for one that she can
    mend herself. Armor protects by its condition alone, down to nothing: the Helm of Ferocity at 5 percent
    went on four times in the place of a helmet at 73, for its rating is higher (AI-868)."""
    fid, catalog = item.get("id"), getattr(getattr(session, "training", None), "durability", None) or {}
    top, magic = catalog[fid][2:4] if fid in catalog else (0, False)
    if not top or has_hammers(session) and belongings.hammers_mend(session, magic):
        return 1.0
    worn, spare = getattr(session, "saved_wear", None) or {}, getattr(session, "saved_spare", None) or {}
    # What went on or off since that save is still on the other list.
    lists = (worn, spare) if item.get("equipped") is True else (spare, worn)
    health = next((found[fid] for found in lists if fid in found), None)
    return 1.0 if health is None else min(1.0, health / top)


def has_hammers(session: Any) -> bool:
    return bool(belongings.item_count((getattr(session, "cur", None) or {}).get("possessions") or {}, 0xC))


def struck(session: Any, result: dict[str, Any]) -> None:
    """Count the blows of a fight. Wear is read from saves alone, and says nothing of them until the next."""
    session._blows = getattr(session, "_blows", 0) + (result.get("blows_taken") or 0) + (
        result.get("blows_blocked") or 0)


def due(session: Any) -> str | None:
    """Why she should mend what she wears now, before anything else. None: no need, no hammer, or it was tried
    and nothing has changed since (AI-556: 24 clicks to look for something to repair)."""
    from vibqa.play import chores, foes, recharge

    obs = getattr(session, "cur", None) or {}
    if obs.get("mode") != 1 or foes.blockers(session, obs) or getattr(session, "_mend_goes", 0) >= GOES:
        return None
    if recharge.ready(session):
        return "the magic of her weapon runs out, and nobody is near: recharged before she goes on"
    now, blows = worst(session), getattr(session, "_blows", 0)
    if not has_hammers(session):
        # She can still change it for a better one from the pack.
        if now is not None and now < FAILING and (better := chores.better_carried(session)):
            return f"something she wears is at {now}%, no hammer is left, {better[0]} in her pack is better"
        return None
    if now is not None and now >= FAILING:
        session._mend_tried = FAILING
    if now is not None and now < min(FAILING, getattr(session, "_mend_tried", FAILING)):
        return f"something she wears is at {now}%, and nobody is near: mended before she goes on"
    if blows >= BLOWS and now is not None:
        return f"{blows} blows since her gear was looked at, and nobody is near: mended before she goes on"
    return None


def tried(session: Any) -> None:
    """She has seen to it. Only a lower reading, or as many blows again, is a reason for another time."""
    session._blows = session._mend_goes = 0
    session._mend_tried = worst(session, FAILING)


def mended(session: Any, labels: Any, percent: int = 100) -> None:
    """These are at `percent` now. The last save says otherwise until the next one."""
    catalog = getattr(getattr(session, "training", None), "durability", None) or {}
    saved = getattr(session, "saved_wear", None) or {}
    whole = set(getattr(session, "saved_whole", None) or ())
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        fid = item.get("id")
        if fid not in saved and fid not in whole or (catalog.get(fid) or ("", ""))[1] not in labels:
            continue
        saved.pop(fid, None)
        whole.discard(fid)
        if percent == 100:
            whole.add(fid)
        else:
            saved[fid] = catalog[fid][2] * percent / 100
    session.saved_whole = whole


def _rows(menu: dict, label: str) -> list[dict]:
    return [row for row in menu.get("options", ()) if row["label"] == label]


def _row(menu: dict, label: str) -> dict:
    """The one row with this label. Of several, none."""
    matches = _rows(menu, label)
    return matches[0] if len(matches) == 1 else {}


def _condition(row: dict) -> int | float | None:
    value = row.get("stats", {}).get("condition")
    return value if type(value) in (int, float) and 0 <= value <= EXPERT_FULL else None


def _personal(menu: dict) -> bool:
    return (
        menu.get("kind") == "item_selection" and menu.get("text") == ["Repair"]
        and "repair_service" not in menu and type(menu.get("repair_hammers")) is int
    )


class _Visit:
    def __init__(self, session: Any, threshold: dict[str, int] | None = None, limit: int = _REPAIR_LIMIT,
                 whole_round: bool = False, keep: int = 0):
        self.session, self.whole_round, self.keep = session, whole_round, keep
        self.threshold, self.limit = threshold or dict.fromkeys(_THRESHOLD, worn_down(session)), limit
        self.full = full(session)
        from vibqa.play import chores  # it imports this module

        self.tool = (whole_round and chores.blade_to_mend(session) or ("", ""))[1]
        # Of several copies in the list the best one is mended: that is the one she wears. But a spare one at
        # 100 is on the list of an expert too. It does not wear down in the pack, so its condition is known.
        self.spare = {name: 100 * share for _, name, _, share in copies(session)}
        self.several = {self.tool, *self.spare}
        self.cell = session.cur.get("cell_id")
        self.result = {"outcome": "interrupted", "steps": 0, "frames": 0, "repairs": []}

    def menu(self) -> dict:
        obs = self.session.cur
        if obs.get("cell_id") != self.cell or obs.get("fade_lock") or not (obs.get("hp") or 0) > 0:
            return {"kind": "interrupted"}
        if obs.get("mode") == 1:
            return {"kind": "game"}
        if obs.get("mode") != 2:
            return {"kind": "interrupted"}
        return v3.menu_of(obs, width=self.session.opt.width, height=self.session.opt.height, clean=True) or {}

    def row(self, menu: dict, label: str) -> dict:
        rows = _rows(menu, label)
        if label not in self.several or len(rows) < 2:
            return _row(menu, label)
        if label in self.spare:
            in_pack = min(rows, key=lambda row: abs((_condition(row) or 0) - self.spare[label]))
            if abs((_condition(in_pack) or 0) - self.spare[label]) <= 1:
                rows.remove(in_pack)
        return max(rows, key=lambda row: _condition(row) or 0)

    def press(self, key: str) -> None:
        turn = protocol.compile_action({"type": "press", "key": key}, self.session.seq)
        self.step(turn, f"repair_{key}")

    def step(self, turn: protocol.TurnFile, kind: str) -> None:
        obs = self.session.step(turn, kind)
        self.result["steps"] += 1
        self.result["frames"] += int(obs.get("frames_run", 0))

    def select(self, row: dict) -> str:
        picked = skills.menu_select(self.session, row["i"])
        for key in ("steps", "frames"):
            self.result[key] += picked[key]
        return picked["outcome"]

    def open_hammer(self) -> str:
        """Scroll until the list ends, not a number of times: shara_after_025 had sixteen hammers behind four
        volumes and a dozen keys, and closed the pack at the moment they came into view."""
        self.press("inventory")
        ways, seen = ["Scroll down", "Scroll up"], set()
        for _ in range(_NAVIGATION_LIMIT):
            menu = self.menu()
            if menu.get("kind") != "inventory":
                return "interrupted"
            tab = _row(menu, "Miscellaneous tab")
            if not _row(menu, "Repair Hammer"):
                there = skills.bring_up(self.session, "Repair Hammer")
                for key in ("steps", "frames"):
                    self.result[key] += there[key]
                if there["outcome"] == "absent" and not tab:
                    break
                menu = self.menu()
            hammer = _row(menu, "Repair Hammer")
            if hammer.get("category") == "Misc":
                picked = self.select(hammer)
                updated = self.menu()
                if _personal(updated):
                    return "opened"
                if updated.get("kind") != "inventory":
                    return "interrupted"
                if picked == "recheck_list":
                    continue
                break
            row = _row(menu, "Miscellaneous tab")
            if not row:
                if not seen and not _row(menu, "Scroll up"):
                    ways = ways[:1]  # at the top: the way down shows all of it
                view = (ways[0], tuple(r["label"] for r in menu.get("options", ())))
                if view in seen or not _row(menu, ways[0]):
                    ways.pop(0)
                    if not ways:
                        break
                    continue
                seen.add(view)
                row = _row(menu, ways[0])
            if self.select(row) not in ("clicked", "scrolled", "recheck_list"):
                break
        return "hammer_unavailable"

    def repair(self, worn: dict[str, str]) -> str:
        active = None
        for _ in range(self.limit):
            menu = self.menu()
            if not _personal(menu):
                return "interrupted"
            hammers = menu["repair_hammers"]
            if hammers <= self.keep:
                return "hammers_depleted" if not hammers else "hammers_kept"
            if active is None:
                candidates = []
                for label, kind in worn.items():
                    row = self.row(menu, label)
                    condition = _condition(row)
                    if condition is not None and (0 < condition or self.whole_round) and (
                            condition < self.threshold[kind]):
                        candidates.append((kind != "WEAP", condition, label))
                if not candidates:
                    return "complete" if self.result["repairs"] else "no_eligible_gear"
                _, condition, label = min(candidates)
                active = {"label": label, "before": condition, "after": condition, "hammers_spent": 0}
            label = active["label"]
            row = self.row(menu, label)
            before = _condition(row)
            if before is None or label not in _worn_gear(self.session, self.whole_round):
                return "condition_unconfirmed"
            clicked = self.select(row)
            updated = self.menu()
            # nat_01_zg t4083. The rank notice covers Repair. Quest updates also use menu 1011.
            if self.whole_round and updated.get("kind") == "generic":
                notice = duel_notice._promotion(self.session)
                if notice and "armorer" in notice[0].casefold():
                    self.select(updated["options"][0])
                    updated = self.menu()
            if not _personal(updated):
                remaining = belongings.item_count(self.session.cur.get("possessions") or {}, 0xC)
                if remaining is not None and remaining < hammers:
                    if active not in self.result["repairs"]:
                        self.result["repairs"].append(active)
                    active.update(after=None, hammers_spent=active["hammers_spent"] + hammers - remaining)
                return "interrupted"
            after = _condition(self.row(updated, label))
            if label in self.several and after is not None and (
                    after < before or len(_rows(updated, label)) < len(_rows(menu, label))):
                after = None  # that one is whole and left the list, and another like it stands there
            spent = hammers - updated["repair_hammers"]
            if spent < 0:
                return "condition_unconfirmed"
            changed = clicked == "clicked" if after is None else after > before
            if changed or spent > 0:
                if active not in self.result["repairs"]:
                    self.result["repairs"].append(active)
                active["after"] = after
                active["hammers_spent"] += spent
            if after is None and clicked == "clicked" and self.whole_round:
                # A fully repaired item leaves this list, so its new condition cannot be read here. Go on to
                # the next one and never pick this one again.
                active["left_list"] = True
                worn.pop(label)
                active = None
                continue
            if after is None or after < before:
                return "condition_unconfirmed"
            if after >= self.full:
                active = None
            elif after == before and spent == 0 and clicked != "recheck_list":
                return "no_progress"
        return "action_limit"

    def finish(self, outcome: str) -> dict:
        menu = self.menu()
        if _personal(menu) and (exit_row := _row(menu, "Exit")):
            self.select(exit_row)
            menu = self.menu()
        if menu.get("kind") == "inventory":
            self.press("tab")
            obs = self.session.cur
            if (obs.get("mode") == 1 and obs.get("cell_id") == self.cell
                    and obs.get("fade_lock") and (obs.get("hp") or 0) > 0):
                self.step(protocol.TurnFile(self.session.seq, 6, False), "repair_menu_fade")
            menu = self.menu()
        if menu.get("kind") != "game" or outcome == "interrupted":
            self.result.update(outcome="interrupted", menu_kind=menu.get("kind"))
        else:
            self.result["outcome"] = outcome
        return self.result


def maintain(session: Any, threshold: dict[str, int] | None = None, limit: int = _REPAIR_LIMIT,
             whole_round: bool = False, keep: int = 0) -> dict:
    """Spend carried hammers in a caller-approved safe window, on gear below `threshold` percent.
    What it begins it mends as far as her skill goes, 125 percent for an expert.

    `whole_round` goes on to the next item when one leaves the list. `keep` hammers are left over."""
    visit = _Visit(session, threshold, limit, whole_round, keep)
    menu_kind = visit.menu().get("kind")
    if menu_kind != "game":
        return {**visit.result, "menu_kind": menu_kind}
    inventory = session.cur.get("possessions") or {}
    if not belongings.item_count(inventory, 0xC):
        return {**visit.result, "outcome": "no_hammers"}
    worn = _worn_gear(session, whole_round)
    if not worn:
        return {**visit.result, "outcome": "no_eligible_gear"}
    outcome = visit.open_hammer()
    return visit.finish(visit.repair(worn) if outcome == "opened" else outcome)
