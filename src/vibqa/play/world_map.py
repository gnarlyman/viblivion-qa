"""Browse named destinations and select one using physical world-map inputs."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

from vibqa.play import foes, lands, protocol, skills, v3

_PAGE = 10
_OPEN = {"outcome": "open_world_map", "hint": "Press map and select the World map tab."}


def changed_area(before: dict, after: dict, world: Any = None) -> bool:
    """Detect exterior portals and map travel, ignoring ordinary cell boundaries."""
    if world and before.get("cell_id") != after.get("cell_id"):
        src = world.worldspace(before.get("cell_id"))
        dst = world.worldspace(after.get("cell_id"))
        if src and dst and src != dst:
            return True
    return bool(
        before.get("mode") == 2
        and before.get("top_menu") == 1001
        and after.get("mode") == 1
        and before.get("pos")
        and after.get("pos")
        and math.dist(before["pos"], after["pos"]) > 4096  # one exterior grid square
    )


def _destinations(obs: dict) -> tuple[dict, list[tuple[str, dict]]] | None:
    if obs.get("mode") != 2 or (obs.get("menu_class") or obs.get("top_menu")) != 1023:
        return None
    tiles = obs.get("menu_tiles") or []
    window = next((t for t in tiles if t.get("n") == "map_world_map_window" and t.get("v")), None)
    if not window:
        return None
    canvas = next(
        (t for t in tiles if t.get("n") == "map_world_map" and t.get("p") == window["i"] and t.get("v")),
        None,
    )
    if not canvas:
        return None
    # The location buttons and decorative arrows share tile ID 43. Only the former
    # are named hit targets. Their coordinates include the current map scroll offset.
    places = []
    for t in tiles:
        if t.get("p") != canvas["i"] or t.get("id") != 43 or not t.get("tg") or not v3._shown(t):
            continue
        name = str(t.get("n", "")).strip()
        if not name or name.startswith("map_world_") or name == "player_set_marker":
            continue
        places.append((name.replace("_", " "), t))
    return window, places


def _access(tile: dict) -> str:
    # Stock map_menu.xml selects its icon row from user6. Verified before
    # and after discovering the same place. Older shims have no such evidence.
    row = tile.get("map_icon_row")
    return {1: "visit_on_foot", 2: "fast_travel"}.get(row, "unknown") if type(row) is int else "unknown"


def _plan(obs, world, target, places):
    counts = Counter(name.casefold() for name, _ in places)
    if not target or not world or counts[target.casefold()] > 1:
        return {}
    stops = [n for n, t in places if counts[n.casefold()] == 1 and _access(t) == "fast_travel"]
    estimate = world.walk_estimates(obs.get("cell_id"), obs.get("pos"), target, stops)
    if not estimate:
        return {}
    here, distances = estimate
    if not math.isfinite(here):
        return {}
    plan = {"target": target, "estimated_walk_from_here": round(here)}
    if distances:
        best = min(distances, key=distances.get)
        if round(distances[best]) < round(here):
            plan.update(fast_travel_to=best, estimated_walk_after=round(distances[best]))
    return {"route": plan}


def search(obs: dict, query: str, page: int, world: Any = None) -> dict:
    state = _destinations(obs)
    if state is None:
        return dict(_OPEN)
    matches = sorted(
        (pair for pair in state[1] if query.casefold() in pair[0].casefold()),
        key=lambda pair: pair[0].casefold(),
    )
    offset = (page - 1) * _PAGE
    shown = matches[offset : offset + _PAGE]
    return {
        "outcome": "searched",
        "places": [name for name, _ in shown],
        "access": {name: _access(tile) for name, tile in shown},
        "page": page,
        "pages": math.ceil(len(matches) / _PAGE),
        **_plan(obs, world, query, state[1]),
    }


def _center(t: dict) -> tuple[float, float]:
    return t["x"] + t["w"] / 2, t["y"] + t["h"] / 2


def _pan(window: dict, places: list, target: tuple[float, float]) -> tuple | None:
    """Drag blank parchment toward the center. Keep both ends inside the clipped viewport."""
    cx, cy = _center(window)
    w, h = window["w"], window["h"]
    dx = max(-0.64 * w, min(0.64 * w, cx - target[0]))
    dy = max(-0.60 * h, min(0.60 * h, cy - target[1]))
    for ax in (0, -0.1, 0.1):
        for ay in (0, -0.13, 0.13):
            x, y = cx - dx / 2 + ax * w, cy - dy / 2 + ay * h
            if all(math.dist((x, y), _center(t)) > max(t["w"], t["h"]) for _, t in places):
                return x, y, dx, dy
    return None


def select(session: Any, query: str) -> dict:
    """Click an unambiguous location once. The model handles the game's confirmation or refusal."""
    sx, sy = v3._px_scale(session.opt.width, session.opt.height)
    frames = steps = 0
    previous = None

    def result(outcome: str, **extra: Any) -> dict:
        return dict(outcome=outcome, destination=query, frames=frames, steps=steps, **extra)

    for _ in range(24):
        obs = session.cur
        state = _destinations(obs)
        if state is None:
            return result(**_OPEN)
        window, places = state
        found = [t for name, t in places if name.casefold() == query.casefold()]
        if len(found) != 1:
            return result("ambiguous" if found else "no_match", places=search(obs, query, 1)["places"])
        if _access(found[0]) == "visit_on_foot":
            return result("visit_on_foot", **_plan(obs, getattr(session, "world", None), query, places))
        cursor = obs.get("cursor")
        if not cursor:
            return result("no_cursor")
        target = _center(found[0])
        if previous is not None and math.dist(previous, target) < 1:
            return result("pan_blocked")
        previous = target
        cx, cy = _center(window)
        inside = abs(target[0] - cx) < window["w"] / 2 - 6 and abs(target[1] - cy) < window["h"] / 2 - 6
        if inside:
            x, y = target
        else:
            pan = _pan(window, places, target)
            if pan is None:
                return result("pan_blocked")
            x, y, dx, dy = pan
        mx, my = round(x * sx - cursor[0]), round(y * sy - cursor[1])
        if mx == my == 0:
            mx = 1
        lines, n = skills._mouse_lines(mx, my)
        lines.append(f"{n + 3} mouse_button 0 down")
        if not inside:
            drag, duration = skills._mouse_lines(round(dx * sx), round(dy * sy), n + 6)
            lines.extend(drag)
            n += duration + 4
        lines.append(f"{n + 6} mouse_button 0 up")
        after = session.step(
            protocol.TurnFile(
                seq=session.seq, frames=n + 6 + skills.MENU_SETTLE_FRAMES, stop_on_target=False, lines=lines
            ),
            "map_click" if inside else "map_pan",
        )
        frames += int(after.get("frames_run", 0))
        steps += 1
        if inside:
            if _destinations(after) is not None:
                return result("travel_unconfirmed", hint="Check the map or walk. No confirmation opened.")
            return result("location_clicked")
    return result("pan_limit")


def _names(places: list, query: str) -> list[str]:
    """The places meant: the exact name, else the visited ones with the query in their name. A town's gates
    count as the town. They come first: nat_01_u asked for Leyawiin, got its castle at the edge of the map,
    and the map could not be dragged that far. The map writes no comma in "Imperial City Market District"."""
    def words(name: str) -> str:
        return " ".join(name.casefold().replace(",", " ").split())

    want = words(query)
    if exact := next((n for n, _ in places if words(n) == want), None):
        return [exact]
    found = sorted((n for n, t in places if want in words(n) and _access(t) == "fast_travel"),
                   key=lambda n: ("gate" not in n.casefold(), n))
    town, comma, _ = query.partition(",")
    # Goals write "Imperial City, Green Emperor Way", and the map has no such place (AI-735).
    return found if found or not comma or not town.strip() else _names(places, town)


def _walks(session: Any, hit: dict[str, Any], stops: list[str]) -> tuple[float, dict[str, float]]:
    """The walk to a survey hit from here, and from each of the `stops`. One in sight names no cell."""
    obs, world = session.cur, getattr(session, "world", None)
    here = obs.get("cell_id")
    walks = world.walks_to(here, obs.get("pos"), hit.get("cell") or here, hit.get("pos"), stops) \
        if hasattr(world, "walks_to") else None
    return walks or (0.0, {})


def _near(session: Any, hit: dict[str, Any], stops: list[str], saves: float) -> list[str]:
    """Those of the visited `stops` that spare at least `saves` of the walk to `hit`, the best one first."""
    here, left = _walks(session, hit, stops)
    return sorted((n for n in left if here - left[n] >= saves), key=left.get)


def stops_here(session: Any) -> list[str] | None:
    """The visited places on the map as she last saw it. None if she has not looked, or only in another land.
    batch1_neutral_117 looked in The Fringe, where the one stop is the door home. Back in Cyrodiil no stop
    of that list spared her anything, so she set out on foot for the Imperial City, 120,000 units (AI-906)."""
    of, here = getattr(session, "map_stops_of", None), lands.of(session)
    return None if of and here and of != here else getattr(session, "map_stops", None)


def spares(session: Any, hit: dict[str, Any], saves: float) -> bool:
    """Whether a look at the map can pay for this walk. The stops of the last look decide, if any."""
    stops = stops_here(session)
    if stops is None:
        return saves <= _walks(session, hit, [])[0] < math.inf  # behind a gate to Oblivion no stop is near
    return bool(_near(session, hit, stops, saves))


class _Pages:
    """The map menu, page by page. `out` counts what it took."""

    def __init__(self, session: Any, **out: Any):
        self.s, self.out = session, {**out, "steps": 0, "frames": 0}

    def step(self, turn: protocol.TurnFile, kind: str) -> None:
        obs = self.s.step(turn, kind)
        self.out["steps"] += 1
        self.out["frames"] += int(obs.get("frames_run", 0))

    def menu(self) -> dict:
        opt = self.s.opt
        return v3.menu_of(self.s.cur, width=opt.width, height=opt.height, clean=True) or {}

    def click(self, label: str) -> bool:
        row = next((o for o in self.menu().get("options") or () if o.get("label") == label), None)
        if row is None:
            return False
        part = skills.menu_select(self.s, row["i"])
        self.out["steps"] += part["steps"]
        self.out["frames"] += part["frames"]
        return part["outcome"] == "clicked"

    def open(self) -> bool:
        if self.s.cur.get("mode") == 1:
            self.step(protocol.compile_action({"type": "press", "key": "map"}, self.s.seq), "map_open")
        return self.menu().get("kind") == "map"

    def leave(self, outcome: str, **extra: Any) -> dict:
        if self.s.cur.get("mode") == 2 and self.menu().get("kind") == "map":
            self.step(protocol.compile_action({"type": "press", "key": "tab"}, self.s.seq), "map_close")
        return {**self.out, "outcome": outcome, **extra}


QUESTS_TAB = "Current quests tab"


def read_quests(session: Any) -> dict:
    """Read the page of current quests as the game shows it now, and close it. Until the next save the journal
    of the last one is behind: shara_after_009 and 012 took four decisions each to look for themselves.

    The map opens on the page that was read last, and the tab of the open page is no button. shara_after_017
    had the page open with her quest on it, and was told that there was nothing yet."""
    pages = _Pages(session, entries={})
    tabs = {o.get("label") for o in pages.menu().get("options") or ()} if pages.open() else set()
    there = "Active quest tab" in tabs and QUESTS_TAB not in tabs
    if not there and not pages.click(QUESTS_TAB):
        return pages.leave("map_unavailable")
    pages.out["entries"] = {
        " ".join(str(row["label"]).casefold().split()): row["detail"]
        for row in pages.menu().get("options") or () if row.get("label") and row.get("detail")}
    return pages.leave("read")


def travel(session: Any, query: str, to: dict[str, Any] | None = None, saves: float = 0.0) -> dict:
    """The whole trip in one action: open the map, find the place, confirm, and arrive. With `to`, a survey
    hit, it goes to the visited place nearest to that, if one spares `saves` of the walk.

    nat_01_s wanted to go back to Chorrol, saw no destinations on the local map, and closed it again five
    times until the session ended as stalled."""
    from vibqa.play import vision  # it imports this module

    pages = _Pages(session, destination=query)
    out, step, menu, click, leave = pages.out, pages.step, pages.menu, pages.click, pages.leave
    if why := foes.hint(session):  # it opens, takes the click, and says no
        return leave("refused_by_game", enemies_near=True, hint=why)
    if not pages.open():
        return leave("map_unavailable")
    if _destinations(session.cur) is None:
        click("World map tab")
    state = _destinations(session.cur)
    if state is None:
        return leave("map_unavailable")
    counts = Counter(n.casefold() for n, _ in state[1])
    session.map_stops = [n for n, t in state[1] if _access(t) == "fast_travel" and counts[n.casefold()] == 1]
    session.map_stops_of = lands.of(session)
    names = _near(session, to, session.map_stops, saves) if to else _names(state[1], query)
    if to and not names:
        return leave("no_stop_nearer")
    if not names:
        known = sorted(n for n, t in state[1] if _access(t) == "fast_travel")
        return leave("no_match", you_can_travel_to=known[:20],
                     hint="You can fast travel only to places you have found.")
    start = session.cur.get("cell_id")
    for name in names[:4]:
        chosen = select(session, name)
        out["steps"] += chosen["steps"]
        out["frames"] += chosen["frames"]
        if chosen["outcome"] not in ("pan_blocked", "pan_limit"):
            break
    if any("cannot fast travel from this location" in str(line).casefold()
           for line in session.cur.get("hud") or ()):
        # Outdoors only Fort Grief and the bailey of Vitharn are marked so. batch1_neutral_118 stood on the
        # walls of the fort, was told to go outside, and took four minutes to leave the island.
        return leave("refused_by_game", hint=(
            "Fast travel works outdoors only. Survey \"exit\", go through the door outside, then use "
            "fast_travel again.") if protocol.is_interior(session.cur) else (
            "The game allows no fast travel from this very ground. Leave it on foot, or by a boat if there "
            "is one, and use fast_travel from beyond it."))
    # The refusal waits behind "Autosaving...". life_01_019 read none, and set out on foot for a place 170,000
    # units off. In 67 clicks the map stayed as it was six times, each time for an enemy.
    if chosen["outcome"] == "travel_unconfirmed" or any(
            "cannot fast travel with enemies nearby" in str(line).casefold()
            for line in session.cur.get("hud") or ()):
        return leave("refused_by_game", enemies_near=True,
                     hint="An enemy is still after you, out of your sight. Go on, away from here, then use "
                          "fast_travel again.")
    if chosen["outcome"] != "location_clicked":
        return leave(chosen["outcome"], **({"hint": chosen["hint"]} if chosen.get("hint") else {}))
    if not click("Yes"):
        text = " ".join(menu().get("text") or ())
        click("Ok")
        return leave("refused_by_game", hint=text or "No confirmation opened.")
    for _ in range(40):
        obs = session.cur
        if obs.get("mode") == 1 and not obs.get("fade_lock") and obs.get("cell_id") != start:
            # The game runs on during her first look, so that look has to be short: vanilla_new_evil_073 lost
            # 197 of 319 health in one. What she looked up before the journey, the next step looks up anew.
            vision.forget_survey(session)
            return {**out, "outcome": "travelled", "place": name}
        step(protocol.TurnFile(session.seq, 30, False), "map_wait")
    return {**out, "outcome": "travel_unconfirmed", "place": name}
