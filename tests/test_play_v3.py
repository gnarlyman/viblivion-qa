"""Senses v3 (docs/AI_PLAY_POC_SPEC.md section 16): pure functions and skills over synthetic observations."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

from vibqa.play import navgrid, skills
from vibqa.play import protocol as P
from vibqa.play import session as S
from vibqa.play import v3 as V3
from vibqa.play.drivers import _GoFishBot

# ---- navgrid ----


def _yard_grid() -> navgrid.NavGrid:
    """A yard wall along y = 50 from x = -100 to 600. Node 0 is just south of it; the graph goes round its
    east end (1, 2) to node 3 north of the wall, close to a straight line from the start but across it."""
    pts = [(550.0, 0.0, 0.0), (700.0, 0.0, 0.0), (700.0, 200.0, 0.0), (0.0, 250.0, 0.0), (0.0, 1000.0, 0.0)]
    adj = [[1], [0, 2], [1, 3], [2, 4], [3]]
    return navgrid.NavGrid(pts=pts, adj=adj)


def test_route_follows_the_graph_rather_than_a_long_start_leg() -> None:
    g = _yard_grid()
    route = g.route([560.0, -20.0, 0.0], [0.0, 1400.0, 0.0])
    # Goes round the wall's end by the graph; never straight to node 3 across the wall (613 away).
    xy = [tuple(p[:2]) for p in route]
    assert xy[0] != (0.0, 250.0)
    assert xy.index((700.0, 200.0)) < xy.index((0.0, 250.0))
    assert route[-1] == [0.0, 1400.0, 0.0]


def test_route_avoids_points_the_walker_got_stuck_on() -> None:
    g = _yard_grid()
    # With node 1 avoided (stuck short of it), the path through 1 is gone; a long start leg is the only way.
    route = g.route([560.0, -20.0, 0.0], [0.0, 1400.0, 0.0], avoid=[[700.0, 0.0, 0.0]])
    assert [700.0, 0.0, 0.0] not in route


def test_route_with_no_nodes_near_is_just_the_goal() -> None:
    g = _yard_grid()
    assert g.route([50000.0, 50000.0, 0.0], [1.0, 2.0, 3.0]) == [[1.0, 2.0, 3.0]]


# ---- menus ----


def _tile(i: int, p: int, **kw: Any) -> dict[str, Any]:
    t = {"i": i, "p": p, "v": 1, "x": 100.0, "y": 100.0, "w": 100.0, "h": 30.0}
    t.update(kw)
    return t


def test_menu_of_dialogue_options_sorted_and_layout_excluded() -> None:
    tiles = [
        _tile(0, -1, n="dialog_root"),
        # The full-screen continue layout: alpha 0, but its text child still draws (alpha is per tile).
        _tile(1, 0, n="dialog_text_layout", tg=1, id=4, a=0, x=0.0, y=0.0, w=800.0, h=900.0),
        _tile(2, 1, s="Help an old fisherman out, won't you?"),
        _tile(3, 0, n="dialog_topics", vt=2),
        _tile(4, 3, n="topic", tg=1, id=10, y=400.0),
        _tile(5, 4, s="I have to go..."),
        _tile(6, 3, n="topic", tg=1, id=10, y=300.0),
        _tile(7, 6, s="About those scales..."),
        _tile(8, 0, n="dialog_goodbye", tg=1, id=5, y=800.0),
        _tile(9, 3, n="topic", tg=1, id=10, y=350.0, v=0),  # hidden: not an option
        _tile(10, 9, s="Hidden topic"),
    ]
    obs = {"mode": 2, "top_menu": 1009, "menu_tiles": tiles}
    m = V3.menu_of(obs)
    assert m is not None and m["kind"] == "dialogue"
    assert [o["label"] for o in m["options"]] == ["About those scales...", "I have to go...", "Goodbye"]
    assert [o["i"] for o in m["options"]] == [0, 1, 2]
    assert "Help an old fisherman out, won't you?" in m["text"]
    pub = V3.public_menu(m)
    assert pub is not None and all(set(o) <= {"i", "label", "detail"} for o in pub["options"])
    assert not V3.dialogue_speaking(obs)
    tiles[3]["vt"] = 1
    assert V3.dialogue_speaking(obs)


def test_menu_of_uses_menu_class_for_main_menus() -> None:
    obs = {"mode": 2, "top_menu": 1, "menu_class": 1023, "menu_tiles": []}
    assert V3.menu_of(obs) == {"kind": "map", "text": [], "options": []}
    assert V3.menu_of({"mode": 1}) is None


def test_heard_lines_leave_the_menu_text() -> None:
    tiles = [_tile(0, -1, s="Hello there."), _tile(1, -1, s="Other text", y=500.0)]
    obs = {"mode": 2, "top_menu": 1009, "menu_tiles": tiles, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
    out = V3.model_observation_v3(
        obs, turn=1, world0=0, names={}, last=None, name_of=lambda *_: None, heard=["Hello there."]
    )
    assert out["heard"] == ["Hello there."]
    assert out["menu"]["text"] == ["Other text"]


# ---- body ----


def test_derive_body_underwater_from_breath_below_its_max() -> None:
    host = SimpleNamespace(breath_max=0.0)
    on_land = {"body": {"breath": 13.0, "underwater": 1}}
    S.PlaySession._derive_body(host, on_land)  # type: ignore[arg-type]
    assert on_land["body"]["underwater"] == 0 and on_land["body"]["underwater_flag"] == 1
    diving = {"body": {"breath": 6.5, "underwater": 0}}
    S.PlaySession._derive_body(host, diving)  # type: ignore[arg-type]
    assert diving["body"]["underwater"] == 1 and diving["body"]["breath_max"] == 13.0
    assert V3.body_of(diving)["breath_pct"] == 50  # type: ignore[index]


# ---- skills ----


class _Session:
    """Records the turn files a skill sends; every step returns `obs` with the frames it ran."""

    def __init__(self, obs: dict[str, Any]) -> None:
        self.cur = obs
        self.seq = 1
        self.nav = None
        self.sent: list[tuple[str, P.TurnFile]] = []

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        self.sent.append((kind, tf))
        self.seq += 1
        self.cur = {**self.cur, "frames_run": tf.frames}
        return self.cur


def _fish_obs(**kw: Any) -> dict[str, Any]:
    obs = {
        "pos": [0.0, 0.0, -100.0],
        "rot": [0.0, 0.0, 0.0],
        "cell_id": "0x00007BA4",
        "cflags": 0,
        "markers": [{"target": "0x0000A0D1", "door": "0x00000000", "pos": [100.0, 100.0, 50.0]}],
        "nearby": [],
        "hp": 500.0,
    }
    obs.update(kw)
    return obs


def test_go_to_marker_already_here_lets_time_pass() -> None:
    sess = _Session(_fish_obs())
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "already_here"
    assert [k for k, _ in sess.sent] == ["idle"]
    assert (
        sess.sent[0][1].frames == skills.ARRIVED_IDLE_FRAMES and out["frames"] == skills.ARRIVED_IDLE_FRAMES
    )


def test_go_to_marker_gone_and_out_of_range_index() -> None:
    assert skills.go_to_marker(_Session(_fish_obs(markers=[])), 0)["outcome"] == "marker_gone"
    assert skills.go_to_marker(_Session(_fish_obs()), 3)["outcome"] == "marker_gone"


def test_aim_pitch_lower_for_creatures_than_people() -> None:
    obs = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0]}
    person = skills.aim_pitch_deg(obs, {"type": "NPC_", "pos": [100.0, 0.0, 0.0]}, 100.0)
    fish = skills.aim_pitch_deg(obs, {"type": "CREA", "pos": [100.0, 0.0, 0.0]}, 100.0)
    assert 0 < person < fish  # both below the eye; the fish further down


class _GateSession(_Session):
    """A shut gate 100 units north blocks the walk north until it is activated with the crosshair on it.
    A load door stands next to it: it must never be the one activated."""

    GATE, LOAD = "00095BF2", "00031571"

    def __init__(self) -> None:
        from types import SimpleNamespace

        super().__init__(
            _fish_obs(
                pos=[0.0, 0.0, 0.0],
                mode=1,
                markers=[{"target": "0x0000A0D1", "door": "0x00000000", "pos": [0.0, 1500.0, 0.0]}],
                nearby=[
                    {"ref": "0x" + self.GATE, "ft": 24, "pos": [0.0, 100.0, 0.0]},
                    {"ref": "0x" + self.LOAD, "ft": 24, "pos": [60.0, 120.0, 0.0]},
                ],
            )
        )
        self.names_index = SimpleNamespace(load_doors={self.LOAD})
        self.open = False
        self.activated: list[str | None] = []

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        obs = super().step(tf, kind)
        if kind in ("aim", "sweep"):
            obs["target"] = {"ref": "0x" + self.GATE}
        if kind == "open_gate":
            self.activated.append((obs.get("target") or {}).get("ref"))
            self.open = True
            obs.pop("target", None)
        if kind in ("walk", "detour") and self.open:
            obs["pos"] = [obs["pos"][0], obs["pos"][1] + 40.0, 0.0]
        self.cur = obs
        return obs


def test_go_to_marker_opens_a_blocking_gate_never_a_load_door() -> None:
    sess = _GateSession()
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "arrived"
    assert sess.activated == ["0x" + _GateSession.GATE]
    assert out["gates"] == [{"ref": _GateSession.GATE, "outcome": "opened"}]
    assert "detour" not in [k for k, _ in sess.sent]  # opened the gate before trying to go round


def test_go_to_marker_behind_a_door_stops_at_the_door() -> None:
    # X3_bot6: the marker (Aelwin, indoors) sat on his house door; `already_here` repeated for 40 turns.
    door = "00031571"

    class S(_Session):
        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            if kind == "walk":
                obs["pos"] = [0.0, obs["pos"][1] + 40.0, 0.0]
            if kind in ("aim", "sweep"):
                obs["target"] = {"ref": "0x" + door}
            self.cur = obs
            return obs

    sess = S(
        _fish_obs(
            pos=[0.0, 0.0, 0.0],
            mode=1,
            markers=[{"target": "0x0000A0D1", "door": "0x" + door, "pos": [0.0, 250.0, 0.0]}],
            nearby=[{"ref": "0x" + door, "ft": 24, "pos": [0.0, 250.0, 0.0]}],
        )
    )
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "at_door" and out["door"] == door
    assert "idle" not in [k for k, _ in sess.sent]  # no 3 s wait at a door marker


def test_go_to_marker_behind_a_door_walks_to_its_approach_point() -> None:
    # X3_bot8/9: aiming at the door (inside the wall) led round the back of the house. The goal is the spot
    # the game puts a player coming out (the paired door's XTEL): reached, the skill turns to the door.
    door = "00031571"
    appr = [300.0, 1900.0, 0.0]

    class S(_Session):
        reached = False

        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            if kind == "walk":
                # Toward the approach point only (a wall stands between any other line and the door); from
                # there, on to the door, whose crosshair pick works within 150 units.
                x, y, _ = obs["pos"]
                self.reached = self.reached or math.hypot(appr[0] - x, appr[1] - y) < 1.0
                tx, ty = (0.0, 2000.0) if self.reached else (appr[0], appr[1])
                dx, dy = tx - x, ty - y
                k = min(1.0, 60.0 / max(1e-6, math.hypot(dx, dy)))
                obs["pos"] = [x + dx * k, y + dy * k, 0.0]
            if math.hypot(obs["pos"][0], obs["pos"][1] - 2000.0) <= 150:
                obs["target"] = {"ref": "0x" + door}
            self.cur = obs
            return obs

    sess = S(
        _fish_obs(
            pos=[0.0, 0.0, 0.0],
            mode=1,
            markers=[{"target": "0x0000A0D1", "door": "0x" + door, "pos": [0.0, 2000.0, 0.0]}],
            nearby=[{"ref": "0x" + door, "ft": 24, "pos": [0.0, 2000.0, 0.0]}],
        )
    )
    sess.names_index = SimpleNamespace(load_doors={door}, door_approach={door: [*appr, 3.1]})
    goals: list[list[float]] = []

    class Nav:  # records what the walk plans for
        def route(self, start: list[float], goal: list[float], **_k: Any) -> list[list[float]]:
            goals.append(list(goal))
            return [list(goal)]

    sess.nav = Nav()
    assert skills.door_approach(sess, door) == appr and skills.door_approach(sess, "00000001") is None
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "at_door" and out["door"] == door, out
    assert goals and all(g == appr for g in goals), goals  # never the door's own position


def test_go_fish_bot_activates_the_door_after_at_door() -> None:
    bot = _GoFishBot()
    obs = {
        "mode": "game",
        "quest": {"name": "Go Fish"},
        "inventory": {"Rumare Slaughterfish Scales": 12},
        "target": {"ref": "00031571", "type": "DOOR", "name": "Door to Weye"},
        "last": {"action": "go_to", "marker": 0, "result": {"outcome": "at_door", "door": "00031571"}},
        "compass": [{"marker": 0, "through_door": True}],
    }
    assert bot.reply(obs)["action"] == {"type": "activate"}


def test_no_gate_opened_without_the_door_index() -> None:
    sess = _GateSession()
    sess.names_index = None  # cannot tell a gate from a load door: open nothing
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "stuck" and sess.activated == [] and "gates" not in out


# ---- go_fish control bot ----


def _menu(kind: str, *labels: str) -> dict[str, Any]:
    return {"kind": kind, "text": [], "options": [{"i": i, "label": lab} for i, lab in enumerate(labels)]}


def test_go_fish_bot_accepts_then_activates_the_quest_in_the_journal() -> None:
    bot = _GoFishBot()
    tutorial = {"name": "Tutorial", "journal": "..."}
    door = {"ref": "00031412", "type": "DOOR", "name": "Door to Weye", "dist": 300}
    inside = {"mode": "game", "interior": True, "quest": tutorial, "nearby": [door], "target": None}
    assert bot.reply(inside)["action"] == {"type": "go_to", "ref": "00031412"}
    assert bot.reply({**inside, "target": door})["action"] == {"type": "activate"}
    aelwin = {"ref": "00185FE1", "type": "NPC_", "name": "Aelwin Merowald", "dist": 40}
    outside = {"mode": "game", "interior": False, "quest": tutorial, "nearby": [aelwin], "target": aelwin}
    assert bot.reply(outside)["action"] == {"type": "activate"}
    talk = {
        "mode": "menu",
        "quest": tutorial,
        "menu": _menu("dialogue", "How can I help?", "[Laugh in his face]"),
    }
    assert bot.reply(talk)["action"] == {"type": "menu_select", "option": 0}
    talk2 = {**talk, "menu": _menu("dialogue", "I have to go...", "About those scales...")}
    assert bot.reply(talk2)["action"] == {"type": "menu_select", "option": 1}
    assert bot.accepted
    assert bot.reply({**outside, "target": None})["action"] == {"type": "press", "key": "map"}
    tabs = (
        "Local map tab",
        "World map tab",
        "Active quest tab",
        "Current quests tab",
        "Completed quests tab",
    )
    m = {"mode": "menu", "quest": tutorial, "menu": _menu("map", *tabs)}
    assert bot.reply(m)["action"] == {"type": "menu_select", "option": 3}
    m2 = {**m, "menu": _menu("map", "Go Fish", "Tutorial", *tabs)}
    assert bot.reply(m2)["action"] == {"type": "menu_select", "option": 0}
    m3 = {**m2, "quest": {"name": "Go Fish", "journal": "..."}}
    assert bot.reply(m3)["action"] == {"type": "press", "key": "tab"}


def test_go_fish_bot_hunts_loots_and_hands_in() -> None:
    bot = _GoFishBot()
    q = {"name": "Go Fish", "journal": "..."}
    fish = {
        "ref": "FF0008FD",
        "type": "CREA",
        "name": "Rumare Slaughterfish Spawn",
        "dist": 400,
        "hostile": False,
    }
    base = {"mode": "game", "quest": q, "inventory": {"Rumare Slaughterfish Scales": 3}, "target": None}
    assert bot.reply({**base, "compass": [{"marker": 0}]})["action"] == {"type": "go_to", "marker": 0}
    assert bot.reply({**base, "nearby": [fish]})["action"] == {"type": "attack", "ref": "FF0008FD"}
    dead = {**fish, "dead": True}
    assert bot.reply({**base, "nearby": [dead]})["action"] == {"type": "go_to", "ref": "FF0008FD"}
    assert bot.reply({**base, "nearby": [dead], "target": dead})["action"] == {"type": "activate"}
    loot = {
        **base,
        "mode": "menu",
        "menu": _menu("container", "Ingredients", "Rumare Slaughterfish Scales", "Take All"),
    }
    assert bot.reply(loot)["action"] == {"type": "menu_select", "option": 2}
    assert bot.reply({**base, "nearby": [dead]})["action"]["type"] == "wait"  # looted: not again
    assert bot.reply({**base, "body": {"breath_pct": 20}})["action"] == {"type": "surface"}
    aelwin = {"ref": "00185FE1", "type": "NPC_", "name": "Aelwin Merowald", "dist": 300}
    full = {**base, "inventory": {"Rumare Slaughterfish Scales": 12}, "nearby": [aelwin]}
    assert bot.reply(full)["action"] == {"type": "go_to", "ref": "00185FE1"}
    talk = {**full, "mode": "menu", "menu": _menu("dialogue", "About those scales...")}
    assert bot.reply(talk)["action"] == {"type": "menu_select", "option": 0}
    won = {**full, "inventory": {"Rumare Slaughterfish Scales": 0, "Jewel of the Rumare": 1}}
    assert bot.reply(won)["action"]["type"] == "done"


def test_go_fish_bot_retries_a_skipped_fish_when_idle_at_the_marker() -> None:
    # X3_bot5: three attack timeouts skipped the marker's own fish; the bot then waited by it for 40 turns.
    bot = _GoFishBot()
    fish = {"ref": "FF00090D", "type": "CREA", "name": "Rumare Slaughterfish Spawn", "dist": 700}
    base = {
        "mode": "game",
        "quest": {"name": "Go Fish"},
        "inventory": {"Rumare Slaughterfish Scales": 3},
        "nearby": [fish],
        "compass": [{"marker": 0}],
    }
    timeout = {"action": "attack", "ref": "FF00090D", "result": {"outcome": "timeout"}}
    for _ in range(3):
        bot.reply({**base, "last": timeout})
    idle = {"action": "go_to", "marker": 0, "result": {"outcome": "already_here"}}
    assert bot.reply({**base, "last": idle})["action"] == {"type": "go_to", "marker": 0}  # skipped
    assert bot.reply({**base, "last": idle})["action"] == {"type": "attack", "ref": "FF00090D"}  # again


def test_go_to_marker_already_here_surfaces_before_waiting() -> None:
    sess = _Session(_fish_obs(body={"underwater": 1, "swimming": 1, "breath": 5.0}))
    real_step = sess.step

    def step(tf: P.TurnFile, kind: str) -> dict[str, Any]:
        obs = real_step(tf, kind)
        if kind == "surface":  # one stroke up brings the head out
            obs["body"] = {"underwater": 0, "swimming": 1}
        return obs

    sess.step = step  # type: ignore[method-assign]
    out = skills.go_to_marker(sess, 0)
    assert out["outcome"] == "already_here"
    assert [k for k, _ in sess.sent] == ["surface", "idle"]


# ---- judge ----


def _jt(turn: int, done: list[int], scales: int, ring: int, actor: str = "model") -> dict[str, Any]:
    watch = {"q00185FEE": {"stage": max(done or [0]), "done": done}, "i00185FE2": scales, "i000C89CB": ring}
    return {"turn": turn, "actor": actor, "after": {"watch": watch}}


def test_judge_go_fish_gates() -> None:
    from vibqa.play.judge import judge_go_fish, load_goal

    goal = load_goal("go_fish")
    turns = [_jt(1, [], 0, 0), _jt(2, [10], 0, 0), _jt(3, [10, 15], 1, 0), _jt(9, [10, 15, 90, 100], 0, 1)]
    v = judge_go_fish(turns, goal, forced_stop=False)
    assert v["verdict"] == "passed", v
    assert (v["checks"]["accept_turn"], v["checks"]["first_scale_turn"], v["checks"]["complete_turn"]) == (
        2,
        3,
        9,
    )
    assert v["checks"]["max_scales"] == 1
    part = judge_go_fish(turns[:3], goal, forced_stop=False)
    assert part["verdict"] == "failed" and part["checks"]["gate"] == "R3"
    human = judge_go_fish(
        [*turns[:3], _jt(9, [10, 15, 90, 100], 0, 1, actor="human")], goal, forced_stop=False
    )
    assert human["verdict"] == "failed" and any("human" in r for r in human["reasons"])


def test_attack_goes_round_when_blocked_closing_in() -> None:
    fish = {"ref": "0xFF00090D", "base": "0x00068826", "ft": 36, "pos": [0.0, 300.0, -10.0], "dead": 0}
    obs = _fish_obs(nearby=[fish], body={"weapon_out": 1, "swimming": 1}, markers=[])
    sess = _Session(obs)  # nothing moves: the player is blocked
    out = skills.attack(sess, "FF00090D")
    kinds = [k for k, _ in sess.sent]
    assert "detour" in kinds and kinds.index("detour") > kinds.index("close_in")
    assert out["outcome"] in ("timeout", "stuck") and out["swings"] == 0


def test_edge_aim_keeps_to_the_route_edge() -> None:
    a, b = [0.0, 0.0, 0.0], [1000.0, 0.0, 0.0]
    # Pushed 200 units off the edge at x=300: aim back onto it, ahead, not straight at its far node.
    assert [round(v, 6) for v in skills.edge_aim([300.0, 200.0, 0.0], a, b)] == [450.0, 0.0, 0.0]
    assert skills.edge_aim([990.0, 5.0, 0.0], a, b) == b  # clipped to the node
    assert skills.edge_aim([5.0, 5.0, 0.0], a, a) == a


def test_go_to_marker_sees_sliding_along_a_fence_as_blocked() -> None:
    # X3_bot8: one slide ran 52 steps at 5-10 units a step, unseen by "20 units over 5 steps".
    class S(_Session):
        n = 0

        def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
            obs = super().step(tf, kind)
            if kind == "walk":
                self.n += 1
                v = 28.0 if self.n <= 6 else 7.0  # free, then along the fence
                obs["pos"] = [obs["pos"][0], obs["pos"][1] + v, 0.0]
            self.cur = obs
            return obs

    far = [{"target": "0x0000A0D1", "pos": [0.0, 5000.0, 0.0]}]
    sess = S(_fish_obs(pos=[0.0, 0.0, 0.0], mode=1, markers=far))
    sess.names_index = SimpleNamespace(load_doors=set(), door_approach={})
    skills.go_to_marker(sess, 0)
    kinds = [k for k, _ in sess.sent]
    assert "detour" in kinds and kinds.index("detour") <= 6 + skills.SLOW_STEPS + 1, kinds[:15]


def test_route_prices_a_land_leg_off_the_graph_high() -> None:
    # A path goes round a house; the goal (a door's landing spot) is 100 units off its end, 1000 straight
    # through the house. Priced 2x, the straight leg wins (2000 < 3500); priced 6x, the path (3900 < 6000).
    pts = [(0.0, 0.0, 0.0), (1200.0, 0.0, 0.0), (1200.0, 1000.0, 0.0), (100.0, 1000.0, 0.0)]
    g = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2]])
    start, goal = [0.0, 0.0, 0.0], [0.0, 1000.0, 0.0]
    assert g.route(start, goal, off_factor=2.0) == [goal]  # straight from the start
    assert g.route(start, goal, off_factor=6.0) == [[*p] for p in pts] + [goal]


def test_attack_goes_round_when_swings_cannot_land() -> None:
    # X3_walk_full1: a fish 116 units away (in reach) behind a rock; 90 turns of swings hit the rock.
    fish = {"ref": "0xFF00090D", "base": "0x00068826", "ft": 36, "pos": [0.0, 110.0, -48.0], "hp": 24.6}
    sess = _Session(
        _fish_obs(pos=[0.0, 0.0, -91.0], mode=1, nearby=[fish], body={"weapon_out": 1, "breath": 13.0})
    )
    skills.attack(sess, "FF00090D")
    kinds = [k for k, _ in sess.sent]
    assert "detour" in kinds and kinds.index("detour") <= skills.FUTILE_SWINGS + 1, kinds[:12]


def test_go_fish_bot_stops_forgiving_a_fish_it_cannot_reach() -> None:
    # X3_walk_full1: attack (timeout) x3, go_to marker (already_here) x2, forgiven, again, for 90 turns.
    bot = _GoFishBot()
    fish = {"ref": "FF00090D", "type": "CREA", "name": "Slaughterfish", "dist": 120, "hostile": 0}
    obs: dict[str, Any] = {
        "mode": "game",
        "quest": {"name": "Go Fish"},
        "inventory": {"Rumare Slaughterfish Scales": 11},
        "nearby": [fish],
        "compass": [{"marker": 0}],
    }
    attacks = 0
    for _ in range(60):
        act = bot.reply(obs)["action"]
        if act["type"] == "attack":
            attacks += 1
            res = {"action": "attack", "ref": act["ref"], "result": {"outcome": "timeout"}}
        elif act["type"] == "go_to":
            res = {"action": "go_to", "marker": 0, "result": {"outcome": "already_here"}}
        else:
            res = {"action": act["type"], "result": {"outcome": "completed"}}
        obs = {**obs, "last": res}
    assert 3 < attacks <= 9, attacks  # 3 tries, then 2 second chances of 3
