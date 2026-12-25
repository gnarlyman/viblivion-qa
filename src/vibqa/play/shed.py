"""Putting spare weight down when a Burden pins her in a fight, and taking it back afterwards (AI-504).

Over the carry limit the game lets her neither walk nor make a power attack: of 69 ordered so in recorded
fights none came, and she stood still on 77 of 100 looks (30 otherwise). Gable the Traitor's blade adds 37 for
half a minute with every hit and drains 3 health a second meanwhile. Six replays against him were lost so, 27
units of spare weapons on her back. The inventory stops time, so putting a thing down costs no blow.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P

MOST = 3  # things put down at once
NEAR = 1500.0  # she goes back for them this far
WAIT_S = 45.0  # for the Burden to wear off before she takes them back: it lasts half a minute
LIGHTEST = 1.0  # not worth a click in a fight


def over(obs: dict[str, Any]) -> float:
    """By how much she is over the limit; 0 when she can move."""
    from vibqa.play import care

    return float((care.encumbrance(obs) or {}).get("over_by") or 0.0)


def spare(session: Any, obs: dict[str, Any]) -> list[tuple[bool, float, str, str, str]]:
    """What she could do without for a while: (is it her best weapon, weight, name, tab, form). Nothing worn,
    nothing of a quest, no staff with a shot left, no stacks (they ask how many)."""
    from vibqa.play import loot, staffs

    catalog, weights = getattr(session, "apparel", None), getattr(session, "weights", None) or {}
    items = (obs.get("possessions") or {}).get("items") or ()
    names = [(P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i) for i in items]
    worn = {session.name_of(None, fid) for fid, i in names if i.get("equipped")}
    keep = {staff.form for staff, _, _ in staffs.carried(session)}
    weapons = catalog.weapons if catalog else {}
    best = max((weapons[fid].rating for fid, _ in names if fid in weapons), default=0.0)
    out = []
    for fid, item in names:
        name, weight = session.name_of(None, fid) or "", float(weights.get(fid) or 0.0)
        if (item.get("equipped") or item.get("count") != 1 or not name or name in worn or weight < LIGHTEST
                or fid in keep or name.casefold() in (getattr(session, "quest_names", None) or ())):
            continue
        if fid in weapons:
            out.append((weapons[fid].rating >= best, weight, name, "Weapons tab", fid))
        elif catalog and fid in catalog.by_id:
            out.append((False, weight, name, "Armor and clothing tab", fid))
        elif loot._apparatus(name):
            out.append((False, weight, name, "Alchemy tab", fid))
    return out


def choose(session: Any, obs: dict[str, Any], need: float) -> list[tuple[bool, float, str, str, str]]:
    """The one lightest thing that is enough. Else a few, the heaviest first. Her best weapon only when the
    rest is not enough. [] if nothing frees her."""
    rows = spare(session, obs)
    for pool in ([r for r in rows if not r[0]], rows):
        if enough := [r for r in pool if r[1] >= need]:
            return [min(enough)]
        some, total = [], 0.0
        for row in sorted(pool, key=lambda r: (r[0], -r[1]))[:MOST]:
            some.append(row)
            total += row[1]
            if total >= need:
                return some
    return []


def let_go(session: Any, names: list[str]) -> list[str]:
    """Leave the armor that better armor has replaced, when both together are too much to walk with."""
    rows = [r for r in spare(session, session.cur) if r[2] in names] if over(session.cur) else []
    return _drop(session, rows, keep=False)[0]


def put_down(session: Any) -> tuple[list[str], int, int]:
    """Drop what `choose` names. Returns the names, steps and frames."""
    return _drop(session, choose(session, session.cur, over(session.cur)))


def _drop(session: Any, todo: list[tuple[bool, float, str, str, str]], keep: bool = True,
          ) -> tuple[list[str], int, int]:
    """`keep`: she means to come back for it."""
    from vibqa.play import loot, skills

    if not todo or session.cur.get("mode") != 1:
        return [], 0, 0
    run, down = loot._Search(session), []
    run.step({"type": "press", "key": "inventory"}, "shed_open")
    for _, _, name, tab, fid in todo:
        row = run.show(name, tab)
        if row is None or row.get("equipped"):
            continue
        before = loot.belongings_counts(session).get(fid, 0)
        out = skills.menu_select(session, row["i"], drop=True)
        run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
        if loot.belongings_counts(session).get(fid, 0) < before:
            down.append(name)
            if keep:
                session.__dict__.setdefault("_put_down", []).append(
                    {"form": fid, "name": name, "cell": session.cur.get("cell_id")})
    run.close()
    return down, run.steps, run.frames


def take_back(session: Any) -> list[str]:
    """After the fight: wait for the Burden to end, and pick up what she put down here."""
    from vibqa.play import care, loot, skills

    here = [r for r in getattr(session, "_put_down", None) or () if r["cell"] == session.cur.get("cell_id")]
    if not here or session.cur.get("mode") != 1:
        return []
    run, got = loot._Search(session), []

    def safe() -> bool:
        return session.cur.get("mode") == 1 and not skills._hostiles(session.cur, skills.HOSTILE_NEAR)

    waited = 0
    while waited < WAIT_S * P.SHIM_FPS and safe() and any(
            isinstance(e, dict) and e.get("code") == "BRDN" and e.get("active") and e.get("remaining_s")
            for e in (session.cur.get("possessions") or {}).get("effects") or ()):
        run.step(None, "shed_wait", P.SHIM_FPS)
        waited += P.SHIM_FPS
    for row in here:
        if not safe() or care.encumbrance(session.cur):
            break
        lying = [e for e in P.nearby_raw(session.cur) if e["base"] == row["form"] and e["dist"] < NEAR]
        for ref in [e["ref"] for e in sorted(lying, key=lambda e: e["dist"])][:2]:
            loot._walk_to(session, ref, False)
            if skills._target_ref(session.cur) == ref and session.cur.get("crime_warning") is not True \
                    and run.pick_up():
                got.append(row["name"])
                session._put_down.remove(row)
                break
    return got
