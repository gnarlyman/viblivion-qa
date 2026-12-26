"""Identify potential environmental hazards from scripted scenery and live references.

Scripts describe capability, never the current state of a trap or the source of a hit.
No quest, cell or form IDs are special. Script text never reaches the driver.
"""

from __future__ import annotations

import math
import re

from vibqa.play import pits
from vibqa.play import protocol as P

UNDERFOOT = 80  # units: what goes off at that distance is trodden on


def classify(source: str, restorative_spells: dict[str, str] | None = None) -> dict:
    """Recognize damage and restorative activations. Ignore comments and disarm-only assignments."""
    code = re.sub(r";[^\r\n]*", "", source.casefold())
    risk = {}
    if pits.kills(source):
        return {"pit": True}  # AI-635
    # The broken spike trap at Kvatch sets 1, and stopped a walk six times in nine runs.
    if any(int(n) > 1 for n in re.findall(r"\bset\s+ftrapdamage\s+to\s*(\d+)\b", code)):
        risk["effect"] = "impact"
        if "playgroup forward" in code and "playgroup backward" in code:
            risk["swings"] = True  # AI-638: back and forth, for as long as it runs
    elif casts := re.findall(r"\bcast\s+(\w+)(?:[ \t,]+(\w+))?", code):
        # A script can use the trap mechanism to restore a player's health.
        # Require every cast to be understood before suppressing a warning.
        effects = {(restorative_spells or {}).get(spell) for spell, _ in casts}
        if len(effects) == 1 and None not in effects and all(who == "player" for _, who in casts):
            if re.search(r"\bbegin\s+onactivate\b", code):
                return {"restores": effects.pop()}
            return {}
        if any(spell.startswith("trap") for spell, _ in casts):
            risk["effect"] = "trap spell"
            # A player-triggered cast has no implied area of effect around
            # the placed origin. Only narrow the warning if every cast is
            # inside an explicit player trigger, never for mixed scripts.
            outside = re.sub(r"(?ms)^\s*begin\s+ontrigger\s+player\s*$.*?^\s*end\s*$", "", code)
            if not re.search(r"\bcast\b", outside) and "getdistance" not in code:
                risk["player_trigger"] = True
    elif re.search(r"\bbegin\s+ontrigger\s+player\b", code) and "getparentref" in code and "activate" in code:
        return {"trigger": True}
    elif (step := re.search(r"\bgetdistance\s+player\s*<\s*(\d+)\b", code)) and (
            "getparentref" in code and "activate" in code and int(step[1]) <= UNDERFOOT):
        return {"plate": float(step[1])}  # AI-491: it fires what it is linked to when she treads on it
    if risk:
        distances = re.findall(r"\bgetdistance\s+player\s*<=?\s*(\d+)\b", code)
        if len(distances) == 1:
            risk["proximity_check"] = int(distances[0])
    return risk


def catalog(placements, parents, forms, scripts) -> dict[str, dict]:
    """Associate trigger volumes only when they activate a known hazardous parent."""
    out = {}
    for ref, placed in placements.items():
        spec = forms.get(placed.base)
        if not spec:
            continue
        name, kind, script = spec
        risk = scripts.get(script)
        if not risk or risk.keys() & {"trigger", "plate", "pit"}:
            continue
        out[P.fmt_id(ref)] = dict(base=P.fmt_id(placed.base), name=name, type=kind, **risk)
    for ref, parent in parents.items():
        spec = forms.get(placements[ref].base)
        target = out.get(P.fmt_id(parent))
        if target and "effect" in target and spec and scripts.get(spec[2], {}).get("trigger"):
            out[P.fmt_id(ref)] = dict(
                name="Trigger for " + target["name"],
                type=spec[1],
                base=P.fmt_id(placements[ref].base),
                effect=target["effect"],
                linked_trap=P.fmt_id(parent),
            )
    return out


def picked(session, obs: dict) -> dict | None:
    """The live crosshair can hit moving geometry far from its placed origin."""
    target = obs.get("target")
    if obs.get("mode") != 1 or not isinstance(target, dict) or target.get("form_type") != 18:
        return None
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    base = P.fmt_id(P.parse_hex_id(target.get("base")))
    index = getattr(getattr(session, "world", None), "hazards", None)
    hit = index.get(ref) if ref and index else None
    if not hit or hit["type"] != "ACTI" or not base or hit["base"] != base or "linked_trap" in hit:
        return None
    if burns(hit) or "broken" in str(hit.get("name") or "").casefold():
        return None
    return dict(ref=ref, name=hit["name"], effect=hit["effect"], on_crosshair=True)


def newly_picked(session, before: dict, after: dict) -> dict | None:
    hit = picked(session, after)
    if hit and hit != picked(session, before):
        return hit
    return None


def nearby(session, obs: dict, *, limit: float = math.inf, restorative: bool = False) -> list[dict]:
    """Only live observations qualify. Use full 3D distance to separate stacked floors."""
    index = getattr(getattr(session, "world", None), "restoratives" if restorative else "hazards", None)
    if not index or not obs.get("pos"):
        return []
    found = []
    for obj in P.nearby_raw(obs):
        info = index.get(obj["ref"])
        if not info or obj["base"] != info["base"] or obj["type"] != info["type"]:
            continue
        dist = math.dist(obs["pos"], obj["pos"])
        if dist <= limit:
            found.append(dict(info, ref=obj["ref"], pos=obj["pos"], distance=round(dist)))
    return sorted(found, key=lambda x: x["distance"])


def compact(hit: dict, obs: dict) -> dict:
    row = {k: v for k, v in hit.items() if k not in ("base", "pos")}
    row["bearing_deg"] = round(P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0, hit["pos"]))
    row["dz"] = round(hit["pos"][2] - obs["pos"][2])
    return row


def prepare(session, obs: dict, grid) -> None:
    """Keep local routes to the safe side of traps that strike whoever comes near or touches them. An
    activation volume can be mandatory, so this is a price on the ways past them, never a ban."""
    if not getattr(session, "new_game", False) or not hasattr(grid, "mark_risk"):
        return
    for hit in nearby(session, obs, limit=2200):
        if burns(hit):
            grid.mark_risk(hit["pos"], _FLAME)
            continue
        # A plant without a distance in its script strikes at a touch (Spiddal Stick: 37 of 91 trap stops).
        radius = hit.get("proximity_check", _CONTACT_MARGIN if hit["type"] == "FLOR" else 0)
        if 0 < radius <= 500:
            grid.mark_risk(hit["pos"], radius + 50)


_CONTACT_MARGIN = 192
_FLAME = 110.0  # how far from the origin of a flame a route keeps


def burns(hit: dict) -> bool:
    """A flame, torch or brazier: its script singes whoever stands in it, and does nothing to anyone beside
    it. 2,600 of them light the game's halls, and 590 walks stopped for one, 190 to 420 units off. Shara was
    turned back three times from the dagger she needed (AI-406). Routes keep off them, and no walk ends."""
    return hit.get("type") == "ACTI" and hit.get("player_trigger") is True and "proximity_check" not in hit


def distant_trigger(hit: dict) -> bool:
    """A distant contact-only warning can coexist with planning. Never dismiss picked geometry."""
    return burns(hit) and type(hit.get("distance")) is int and hit["distance"] > _CONTACT_MARGIN


GO_ON = ("A trap, reported once. At your health you can walk on past it: repeat the same action and it will "
         "not stop you here again. Do not stand still beside it.")


PIT = "A spike pit: walking on means falling in. Turn back and take another way, or leave this place."


HURTS = 400.0  # units: a trap this near may be what just hurt us


def no_way_past(risk: dict | None) -> bool:
    """A pit across the way is met by turning back, not by hurrying on."""
    return "pit" in str((risk or {}).get("name", "")).casefold()


def _campaign(session) -> bool:
    from vibqa.play import preparation

    return preparation.career(session)


def advice(session, risk: dict | None = None) -> dict:
    """What to do about a trap just reported, for a fit player in a preparation campaign."""
    if no_way_past(risk):
        return {"hint": PIT}
    obs = getattr(session, "cur", None) or {}
    hp, full = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
    fit = isinstance(hp, (int, float)) and isinstance(full, (int, float)) and hp >= 0.6 * full
    return {"hint": GO_ON} if fit and _campaign(session) else {}


def approaching(session, before: dict, after: dict) -> dict | None:
    """Yield on entering a new hazard's vicinity. Continuing from inside is allowed."""
    if not before.get("pos") or after.get("mode") != 1 or not after.get("pos"):
        return None
    warned = session.__dict__.setdefault("_hazards_warned", {})
    for key, where in list(warned.items()):
        if _campaign(session):
            break  # nat_01_q turned back from one flame trap again and again: a known trap is walked past
        if len(where) != len(after["pos"]) or math.dist(where, after["pos"]) >= HAZARD_REWARN_DIST:
            del warned[key]  # far from where it was reported: warn again on the next approach
    if (hit := newly_picked(session, before, after)) and ("picked", hit["ref"]) not in warned:
        # sig_p10: the rocks of avalanche trap 0008DAB4 sat under the crosshair of every walk out of the
        # pit below it, and 30 turns of rejoin_path and go_to stopped on it at full health.
        warned[("picked", hit["ref"])] = list(after["pos"])
        return hit
    for hit in nearby(session, after, limit=900):
        if burns(hit):
            continue
        radius = min(900, hit.get("proximity_check", 300) + 125)
        if hit["distance"] <= radius < round(math.dist(before["pos"], hit["pos"])):
            # AI-304: DeepSeek v15dc was stopped 9 times by one flame trap 415 units off its route
            # outside Skingrad. Unstuck moves rocked it across the warning edge, and it never moved on.
            # Warn once per trap until the player has been well away from it.
            key = hit.get("ref") or tuple(hit["pos"])
            if key in warned:
                continue
            warned[key] = list(after["pos"])
            return compact(hit, after)
    return None


HAZARD_REWARN_DIST = 1500.0
