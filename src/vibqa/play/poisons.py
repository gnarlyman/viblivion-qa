"""Poison on the blade (AI-472).

Rythe gave onward_try_041 six bottles of Turpentine against the Painted Trolls. All six were still in the pack
when the third troll and its neighbour had killed the character: the harness could drink a potion, and knew
nothing of poisons.

The game (PlayerCharacter::CheckPoisonWeapon): using a poison from the pack asks whether to put it on the
weapon in hand. The next hit gives it to whoever is struck. Any weapon takes it but a staff, one at a time.
"""

from __future__ import annotations

import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import bestiary
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory
from vibqa.play.ui.memory import ui_memory

LEAST = 10.0  # health a poison has to cost the enemy to be worth a bottle
WASTE = 0.5  # and the enemy has at least this share of it left
STUN = 15.0  # health a second of paralysis is worth: about two free blows in three seconds
FULL = 100  # percent resistance
_ABILITY = 4  # SPIT type: always on
_WOUNDS = ("Damage Health", "Fire Damage", "Frost Damage", "Shock Damage")
_FOR_ONE = re.compile(r"\bgetisid\s+(\w+)\s*(?:==\s*1)?", re.IGNORECASE)
_ENDS = re.compile(r"\bremovespell\s+(\w+)", re.IGNORECASE)
_BRANCH_OVER = re.compile(r"\s*(else|endif)\b", re.IGNORECASE)
_TAKES = re.compile(r"\bmod(?:av|actorvalue)\s+health\s+-\s*(\d+)", re.IGNORECASE)


class Poisons(NamedTuple):
    special: dict[str, tuple[frozenset[str], float]]  # made for one kind: whom, and the health it costs
    proof: frozenset[str]  # kinds that no poison harms
    stops: dict[str, frozenset[str]] = {}  # bottles that end the healing of these kinds for good


def load(master: Path, plugins: E.Plugins = None) -> Poisons:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> Poisons:
    scripts: dict[int, str] = {}
    vials: dict[int, int] = {}
    helps: dict[int, int] = {}
    known: dict[int, list[int]] = {}
    ids: dict[str, int] = {}
    heals: set[str] = set()  # abilities that give health back
    kinds = {b"SCPT", b"ALCH", b"SPEL", b"NPC_", b"CREA"}
    for kind, fid, data in E.records(paths, kinds):
        pairs = [(tag, bytes(raw)) for tag, raw in E._subrecords(data)]
        subs = dict(pairs)
        if kind == b"SCPT":
            scripts[fid] = subs.get(b"SCTX", b"").decode("latin-1")
        elif kind == b"ALCH":
            if len(link := subs.get(b"SCIT", b"")) >= 4:
                vials[fid] = struct.unpack_from("<I", link)[0]
        elif kind == b"SPEL":
            if struct.unpack_from("<I", subs.get(b"SPIT", b"\0" * 4))[0] == _ABILITY:
                if any(tag == b"EFIT" and raw[:4] == b"REHE" for tag, raw in pairs):
                    heals.add(E._zstr(subs.get(b"EDID", b"")).casefold())
                helps[fid] = sum(struct.unpack_from("<I", raw, 4)[0] for tag, raw in pairs
                                 if tag == b"EFIT" and raw[:4] == b"RSPO")
        else:
            ids[E._zstr(subs.get(b"EDID", b"")).casefold()] = fid
            known[fid] = [struct.unpack("<I", raw)[0] for tag, raw in pairs
                          if tag == b"SPLO" and len(raw) == 4]
    special, stops = {}, {}
    for fid, script in vials.items():
        text = scripts.get(script, "")
        whom = frozenset(P.fmt_id(ids[n.casefold()]) for n in _FOR_ONE.findall(text) if n.casefold() in ids)
        if whom and (points := _TAKES.search(text)):
            special[P.fmt_id(fid)] = (whom, float(points[1]))
        if healed := {P.fmt_id(ids[who]) for who, spell in _taken_off(text)
                      if spell in heals and who in ids}:
            stops[P.fmt_id(fid)] = frozenset(healed)
    return Poisons(special, frozenset(
        P.fmt_id(fid) for fid, spells in known.items() if sum(helps.get(s, 0) for s in spells) >= FULL),
        stops)


def _taken_off(script: str) -> list[tuple[str, str]]:
    """(kind, spell) of each spell that this script takes off one kind, by their editor names."""
    out, whom = [], []
    for line in script.splitlines():
        line = line.partition(";")[0]
        if named := _FOR_ONE.findall(line):
            whom = [n.casefold() for n in named]
        elif _BRANCH_OVER.match(line):
            whom = []
        out += [(who, spell.casefold()) for spell in _ENDS.findall(line) for who in whom]
    return out


def _id(value: Any) -> str:
    return P.fmt_id(P.parse_hex_id(value)) or ""


def _stopped(session: Any) -> list[str]:
    """The kinds whose healing she has ended. Kept with the save, as what the bottle did is."""
    state = getattr(session, "_stash", None)
    return state.setdefault("healing_ended", []) if isinstance(state, dict) else combat_memory(
        session).healing_ended


def stopper(session: Any, obs: dict[str, Any] | None, base: Any) -> tuple[str, str, int] | None:
    """(ID, name, how many) of the bottles in her pack that end the healing of this kind, while it heals.

    A bottle for the Gatekeeper costs it no health, so it counted for nothing: batch1_knight carried three of
    them to it and ran from it three times, because it "heals 18 health a second"."""
    stops, base = getattr(getattr(session, "poisons", None), "stops", None) or {}, _id(base)
    if not stops or base in _stopped(session):
        return None
    return next(((fid, name, item["count"])
                 for item in ((obs or {}).get("possessions") or {}).get("items") or ()
                 if item.get("ft") == 40 and item.get("count")
                 and base in stops.get(fid := _id(item.get("id")), ())
                 and (name := session.magic.describe(fid).get("name"))), None)


def heals(session: Any, base: Any) -> float:
    """Health a second that this kind has back in a fight with her, after what she carries against that."""
    known = bestiary.kind(base, bestiary.level_of(session))
    ended = known.regrows and (_id(base) in _stopped(session) or stopper(
        session, getattr(session, "cur", None), base))
    return known.drains if ended else known.takes_back


def meant(session: Any) -> dict[str, str]:
    """Base to name of the kinds whose healing a bottle in her pack ends."""
    stops = getattr(getattr(session, "poisons", None), "stops", None) or {}
    return {base: bestiary.kind(base).name for base in sorted(set().union(*stops.values()))
            if stopper(session, getattr(session, "cur", None), base)}


def harm(session: Any, fid: str, base: Any) -> float:
    """The health this bottle costs an enemy of this kind. 0 for what is no poison, or none for them."""
    data = getattr(session, "poisons", None)
    if data and fid in data.special:
        whom, points = data.special[fid]
        return points if _id(base) in whom else 0.0
    info = session.magic.describe(fid) if getattr(session, "magic", None) else {}
    if info.get("kind") != "poison" or data and _id(base) in data.proof:
        return 0.0
    return _points(info.get("effects") or ())


def _points(effects: Any) -> float:
    return float(sum(
        STUN * e["duration"] if e["effect"] == "Paralyze" else e["magnitude"] * max(1, e["duration"])
        for e in effects if e["effect"] in (*_WOUNDS, "Paralyze")))


def kept(session: Any, fid: str) -> bool:
    """Whether a bottle like this is worth having at all."""
    data = getattr(session, "poisons", None)
    return bool(data and (fid in data.special or fid in data.stops)) or harm(session, fid, None) >= LEAST


def worth(session: Any, name: str) -> bool:
    """The same for a row of a menu, which has only the name."""
    data, magic = getattr(session, "poisons", None), session.magic
    if data and any(magic.describe(fid).get("name") == name for fid in (*data.special, *data.stops)):
        return True
    effects = magic.lookup(name, potion=True)
    return bool(effects) and all(e.get("hostile") for e in effects) and _points(effects) >= LEAST


def _in_hand(session: Any, obs: dict[str, Any]) -> str | None:
    """The blade or club in her hand."""
    weapons = getattr(getattr(session, "apparel", None), "weapons", None) or {}
    return next((fid for i in (obs.get("possessions") or {}).get("items") or ()
                 if i.get("equipped") and (fid := _id(i.get("id"))) in weapons), None)


def ready(session: Any, obs: dict[str, Any], base: Any, hp: float | None) -> tuple[str, str, float] | None:
    """(ID, name, harm) of the best bottle for this enemy, while the weapon has none on it."""
    if not (weapon := _in_hand(session, obs)) or (
            ui_memory(session).poison_on or {}).get("weapon") == weapon:
        return None
    if vial := stopper(session, obs, base):  # before all others: what it heals back is lost work
        return vial[0], vial[1], 0.0
    return _best(session, obs, base, hp)


def _best(session: Any, obs: dict[str, Any], base: Any, hp: float | None) -> tuple[str, str, float] | None:
    if hp is None:
        return None
    rows = []
    for item in (obs.get("possessions") or {}).get("items") or ():
        fid = _id(item.get("id"))
        if item.get("ft") != 40 or not item.get("count") or not (points := harm(session, fid, base)):
            continue
        if points >= LEAST and hp >= WASTE * points and (name := session.magic.describe(fid).get("name")):
            rows.append((points, fid, name))
    if not rows:
        return None
    points, fid, name = max(rows)
    return fid, name, points


def supply(session: Any, obs: dict[str, Any], base: Any, hp: float | None) -> tuple[str, float, int] | None:
    """(name, harm, how many) of the bottles that would go on her weapon against this enemy."""
    if not (best := _best(session, obs, base, hp)):
        return None
    fid, name, points = best
    items = obs["possessions"]["items"]
    return name, points, sum(i.get("count") or 0 for i in items if _id(i.get("id")) == fid)


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """Say with the enemy what the bottles do to it. onward_try_043 looked three times for the Turpentine in
    its pack, and closed it again, before the fight that used all six."""
    obs = getattr(session, "cur", None) or {}
    raw = {r["ref"]: r for r in P.nearby_raw(obs)}
    for row in visible.get("nearby") or ():
        live = raw.get(row.get("ref")) or {}
        if row.get("dead") or not live or not (row.get("hostile") or live.get("hostile") == 1):
            continue
        if vial := stopper(session, obs, live.get("base")):
            row["poison"] = (
                f"You carry {vial[2]} {vial[1]}. One of them ends its healing for good. In a fight "
                "it goes on your weapon by itself, before the first hit.")
        elif best := supply(session, obs, live.get("base"), live.get("hp")):
            name, points, n = best
            row["poison"] = (f"You carry {n} {name}. Each costs it {points:.0f} health. In a fight they go "
                             "on your weapon by themselves, a new one after every hit.")


def smear(session: Any, vial: tuple[str, str, float]) -> tuple[str | None, int, int]:
    """Put it on the weapon. The pack stops the clock. Returns its name, or None when it did not get there.
    Most often there is something on it already, from before a load: it is left alone until the next hit."""
    from vibqa.play import combat_magic
    from vibqa.play.magic import _key

    fid, name, points = vial
    weapon = _in_hand(session, session.cur)

    def stock() -> int:
        items = (session.cur.get("possessions") or {}).get("items") or ()
        return sum(i.get("count") or 0 for i in items if _id(i.get("id")) == fid)

    put, steps, frames = combat_magic.drink(
        session, name, fits=lambda row: row.get("category") == "Potions" and _key(row["label"]) == _key(name),
        stock=stock, names={_key(name)}, answer="Yes")
    ui_memory(session).poison_on = {"weapon": weapon, "name": name, "harm": points if put else 0.0,
                                     "id": fid if put else None}
    return put, steps, frames


def spent(session: Any, base: Any = None) -> float:
    """A blow has landed on one of this kind, and what was on the weapon went with it. Returns the health it
    costs."""
    memory = ui_memory(session)
    on, memory.poison_on = memory.poison_on, None
    stops = getattr(getattr(session, "poisons", None), "stops", None) or {}
    if _id(base) in stops.get((on or {}).get("id"), ()) and _id(base) not in (ended := _stopped(session)):
        ended.append(_id(base))
    return float((on or {}).get("harm") or 0.0)
