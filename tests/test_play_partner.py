"""Sparring with a creature she summons herself (AI-396)."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, combat_magic, leveling, partner, preparation, protocol, tracker, v3

SPELL, SWORD, DAGGER, SHIELD = "000AA05F", "00000041", "00000042", "00000043"
BONES = partner.Partner(SPELL, "Summon Skeleton", "Skeleton", 20, 2, 53, 30, 0)
CATALOG = apparel.Catalog(
    {SHIELD: apparel.Piece("Steel Shield", 1 << 13, 13.0, 12.0, True, True)},
    {SWORD: apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 200, 24, False),
     DAGGER: apparel.Weapon("Iron Dagger", "Blade", False, 5, 1.4, 90, 3, False)})


def _rec(kind, fid, *subs):
    data = b"".join(struct.pack("<4sH", tag, len(raw)) + raw for tag, raw in subs)
    return struct.pack("<4sIII4x", kind, len(data), 0, fid) + data


def _group(kind, *records):
    body = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), kind, 0) + body


def _creature(fid, name, *spells):
    raw = struct.pack("<BBBBHHH", 0, 0, 0, 0, 0, 0, 0)[:6] + struct.pack("<HHH", 20, 0, 2)
    return _rec(b"CREA", fid, (b"FULL", name + b"\0"), (b"DATA", raw),
                *((b"SPLO", struct.pack("<I", s)) for s in spells))


def _summon(fid, name, code, level=0):
    return _rec(b"SPEL", fid, (b"FULL", name + b"\0"), (b"SPIT", struct.pack("<IIII", 0, 53, level, 0)),
                (b"EFIT", code + struct.pack("<III", 0, 0, 30) + bytes(8)))


def test_only_creatures_that_fight_with_bare_hands_are_partners(tmp_path):
    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", *(
            _rec(b"MGEF", n, (b"EDID", code + b"\0"), (b"DATA", struct.pack("<IfI", 0, 0.0, foe)))
            for n, code, foe in ((1, b"ZSKE", 0x21), (2, b"ZSCA", 0x22), (3, b"ZGHO", 0x23))))
        + _group(b"CREA", _creature(0x21, b"Skeleton"), _creature(0x22, b"Scamp", 0x32),
                 _creature(0x23, b"Ghost", 0x33))
        + _group(b"SPEL", _summon(0x31, b"Summon Skeleton", b"ZSKE", 1),
                 _summon(0x34, b"Summon Scamp", b"ZSCA"), _summon(0x35, b"Summon Ghost", b"ZGHO"),
                 _rec(b"SPEL", 0x32, (b"FULL", b"Fire\0"), (b"SPIT", struct.pack("<IIII", 0, 5, 0, 0))),
                 _rec(b"SPEL", 0x33, (b"FULL", b"Ghostly\0"), (b"SPIT", struct.pack("<IIII", 4, 0, 0, 0)),
                      (b"EFIT", b"RSNW" + bytes(20)))))
    assert partner.load(esm) == {"00000031": partner.Partner(
        "00000031", "Summon Skeleton", "Skeleton", 20, 2, 53, 30, 25)}


def _obs(**more):
    items = [dict(id=f, ft=33 if f != SHIELD else 20, count=1, equipped=f != DAGGER)
             for f in (SWORD, DAGGER, SHIELD)]
    return {"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [], "hp": 200.0, "mp": 120.0, "body": {},
            "cflags": 0,
            "possessions": {"items": items, "items_complete": True, "max_hp": 200.0, "max_mp": 120.0,
                            "spells": [{"id": f"0x{SPELL}"}]}, **more}


def _session(monkeypatch, *, blade=38, need=("Endurance",), hold=False, state="building", left=60.0, **more):
    saved = {"skills": {"Blade": blade, "Conjuration": 27},
             "custom_class": {"major_skills": ["Blade", "Conjuration"]}}
    monkeypatch.setattr(leveling, "current", lambda s: saved)
    monkeypatch.setattr(leveling, "plan", lambda s: {
        "state": state, "hold": hold, "need": dict.fromkeys(need, 3), "weapon": "Blade"})
    return SimpleNamespace(cur=_obs(), apparel=CATALOG, partners={SPELL: BONES}, saved_stats=saved, seq=0,
                           training=SimpleNamespace(points_left=lambda s, skill: left), **more)


@pytest.mark.parametrize("more, want", [
    ({}, {"Block", "Blade"}), ({"blade": 46}, {"Block"}), ({"need": ()}, {"Blade"}),
    ({"blade": 46, "need": ("Strength",)}, {"Blade"}), ({"blade": 46, "need": ("Intelligence",)}, set()),
    ({"hold": True}, {"Block"}), ({"state": "waiting"}, set())])
def test_what_this_level_gains_by_it(monkeypatch, more, want):
    s = _session(monkeypatch, **more)
    assert partner.wanted(s) == want
    assert bool(partner.offer(s, s.cur)) is bool(want) and bool(partner.how(s)) is bool(want)


def test_the_weakest_blade_gives_the_most_practice(monkeypatch):
    assert partner._arm(_session(monkeypatch), "Blade") == "Iron Dagger"
    s = _session(monkeypatch, broken_items={DAGGER})
    assert partner._arm(s, "Blade") == "Steel Longsword"


@pytest.mark.parametrize("near, why", [
    (dict(ref="000000B1", base="000000B2", ft=35, pos=[900.0, 0.0, 0.0], dead=0, hostile=0), "people_near"),
    (dict(ref="000000B1", base="000000B2", ft=36, pos=[400.0, 0.0, 0.0], dead=0, hostile=1), "hostile_near"),
    (dict(ref="000000B1", base="000000B2", ft=35, pos=[900.0, 0.0, 0.0], dead=1, hostile=0), None)])
def test_it_needs_a_place_without_company(monkeypatch, near, why):
    s = _session(monkeypatch)
    s.cur["nearby"] = [near]
    assert partner.unfit(s, s.cur) == why and bool(partner.offer(s, s.cur)) is (why is None)
    assert partner.unfit(s, s.cur, "000000B1") == (why if why == "people_near" else None)  # her own creature
    assert partner.how(s)  # the goal still names it, for another place


def test_the_cast_itself_never_ends_a_level_that_misses_something(monkeypatch):
    assert partner.ready(_session(monkeypatch, hold=True, left=30.0))
    assert not partner.ready(_session(monkeypatch, hold=True, left=6.0))
    assert partner.ready(_session(monkeypatch, left=6.0))
    s = _session(monkeypatch, hold=True, left=30.0)
    s._summoned = id(s.saved_stats), 4  # since the save that says 30
    assert not partner.ready(s)
    s = _session(monkeypatch, hold=True)
    assert preparation._ends_the_level(s, {"type": "spar", "ref": "000000B1"})
    assert preparation._ends_the_level(s, {"type": "spar"}) is None


def test_a_creature_that_hits_hard_or_costs_too_much_is_no_partner(monkeypatch):
    s = _session(monkeypatch)
    s.partners = {SPELL: partner.Partner(SPELL, "Summon Bear", "Bear", 200, 20, 53, 30, 0)}
    assert partner.choose(s, {"Blade"}) is None
    s.partners = {SPELL: partner.Partner(SPELL, "Summon Lich", "Lich", 200, 2, 400, 30, 0)}
    assert partner.choose(s, {"Blade"}) is None
    s.partners = {SPELL: partner.Partner(SPELL, "Summon Wraith", "Wraith", 200, 2, 53, 30, 50)}
    assert partner.choose(s, {"Blade"}) is None


def _arena(monkeypatch, *, far=130.0, reach=135.0, company=False):
    """A skeleton of 20 health that fights back after the third blow and stands `far` away."""
    s = _session(monkeypatch)
    s.risen, s.casts, s.log = 0, 0, []
    foe = dict(ref="FF000001", base="00000021", ft=36, pos=[0.0, 80.0, 0.0], dead=0, hostile=0, hp=20.0,
               hp_base=20.0, act=-1)
    effect = {"spell_id": f"0x{SPELL}", "active": True, "remaining_s": 30.0}

    def step(turn, phase):
        s.seq += 1
        s.log.append(phase)
        text, out = "\n".join(turn.lines), []
        if phase == "partner_cast" and "key_down" in text:
            s.casts += 1
            foe.update(hp=20.0, dead=0, hostile=0, pos=[0.0, 80.0, 0.0], ref=f"FF00000{s.casts}")
            effect["remaining_s"] = 30.0
            s.cur = {**s.cur, "nearby": [dict(foe)], "mp": 100.0}
            s.cur["possessions"]["effects"] = [effect]
        if phase == "partner_strike":
            if "0x11" in text:
                nearer = foe["pos"][1] - 20.0
                foe["pos"] = [0.0, max(far, nearer) if foe["hostile"] else nearer, 0.0]
            elif foe["pos"][1] <= reach:
                foe["hp"] -= 3.4
                if foe["hp"] < 11.0:
                    foe.update(hostile=1, pos=[0.0, far, 0.0])
                foe["dead"] = int(foe["hp"] <= 0)
        if phase == "partner_block":
            effect["remaining_s"] -= 0.6
            s.cur = {**s.cur, "hp": s.cur["hp"] - 1.0}
        if s.casts == 2 and foe["dead"]:
            out = ["Your Blade skill increased."]
            monkeypatch.setattr(partner, "wanted", lambda session: set())
        near = [] if foe["dead"] or not s.casts else [dict(foe)]
        if company and s.casts and foe["hostile"]:
            near.append(dict(ref="000000F1", base="000000F2", ft=35, pos=[400.0, 0.0, 0.0], dead=0,
                             hostile=1))
        s.cur = {**s.cur, "nearby": near, "frames_run": turn.frames, "world_frame": s.seq * 400,
                 "hud_since": out}
        return s.cur

    s.step = step
    monkeypatch.setattr(combat_magic, "select", lambda session, name: (True, 2, 20))
    monkeypatch.setattr(chores, "outfit", lambda session: ["Steel Longsword"])
    monkeypatch.setattr(chores, "worn_names",
                        lambda session, kinds="both": ["Steel Longsword", "Steel Shield"])
    monkeypatch.setattr(chores, "redress", lambda session, before, during: s.log.append("redress"))
    monkeypatch.setattr(chores, "face", lambda session, obs, foe: (0.0, [], 1))
    return s


@pytest.mark.parametrize("far, reach", [(130.0, 135.0), (138.0, 200.0), (90.0, 120.0)])
def test_shield_and_sword_are_trained_one_creature_after_the_other(monkeypatch, far, reach):
    """spar_test_005 struck from 110 at most, while the skeleton stood at 136, and gave up beside it."""
    s = _arena(monkeypatch, far=far, reach=reach)
    out = partner.train(s)
    assert out["outcome"] == "gained" and out["summons"] == 2 and out["gains"] == {"Blade": 1}
    assert out["blows"] == 12 and out["blocked"] > 40 and out["with"] == "Skeleton"
    assert s.log[-1] == "redress"


@pytest.mark.parametrize("reached", [True, False])
def test_a_creature_out_of_reach_is_walked_to_once(monkeypatch, reached):
    """onward_try_023 stood among fallen planks, walked against them and summoned five Skeletons (AI-396)."""
    s = _arena(monkeypatch)
    walk, free, walks = s.step, [False], []

    def step(turn, phase):
        before = [dict(n) for n in s.cur["nearby"]]
        after = walk(turn, phase)
        if phase == "partner_strike" and "0x11" in "\n".join(turn.lines) and not free[0]:
            s.cur = after = {**after, "nearby": [{**n, "pos": [0.0, 270.0, 0.0]} for n in before]}
        elif phase == "partner_cast" and after["nearby"] and not free[0]:
            s.cur = after = {**after, "nearby": [{**n, "pos": [0.0, 270.0, 0.0]} for n in after["nearby"]]}
        return after

    def go_to(session, ref):
        walks.append(ref)
        free[0] = reached
        if reached:
            s.cur = {**s.cur, "nearby": [{**n, "pos": [0.0, 80.0, 0.0]} for n in s.cur["nearby"]]}
        return {"outcome": "arrived" if reached else "stuck", "steps": 3, "frames": 60}

    s.step = step
    monkeypatch.setattr(partner.skills, "go_to", go_to)
    out = partner.train(s)
    assert len(walks) == 1 and out["outcome"] == ("gained" if reached else "no_room")
    if not reached:
        assert out["summons"] == 1 and "open, level ground" in out["hint"] and out["frames"] < 1200
        monkeypatch.setattr(partner, "wanted", lambda session: {"Blade"})
        s.cur = {**s.cur, "nearby": []}
        assert partner.train(s)["outcome"] == "no_room" and not partner.offer(s, s.cur)
        s.cur = {**s.cur, "pos": [900.0, 0.0, 0.0]}
        assert partner.unfit(s, s.cur) is None


def test_the_notice_of_a_new_rank_does_not_end_it(monkeypatch):
    # life_01_025: "Diligent practice has made you a Journeyman at Blocking", and two more decisions to go on.
    s = _arena(monkeypatch)
    plain, shown = s.step, []

    def step(turn, phase):
        after = plain(turn, phase)
        if phase == "partner_block" and not shown:
            shown.append(phase)
            s.cur = after = {**after, "mode": 2}
        return after

    def dismiss(session, held):
        if session.cur["mode"] != 2:
            return None
        s.cur = {**s.cur, "mode": 1}
        return 1, 6, 0, 0.0

    s.step = step
    monkeypatch.setattr(partner.duel_notice, "dismiss_promotion", dismiss)
    out = partner.train(s)
    assert shown and out["outcome"] == "gained" and out["summons"] == 2
    monkeypatch.setattr(partner, "wanted", lambda session: {"Blade"})
    monkeypatch.setattr(partner.duel_notice, "dismiss_promotion", lambda session, held: None)
    s.cur = {**s.cur, "mode": 2}  # any other menu is the player's
    assert partner.train(s)["outcome"] == "menu_opened"


def test_a_stranger_ends_it(monkeypatch):
    out = partner.train(_arena(monkeypatch, company=True))
    assert out["outcome"] == "hostile_near" and "Deal with it" in out["hint"]


def test_the_goals_name_it():
    assert {"endurance", "strength", "blade", "finish_level"} <= set(tracker.SERVES["spar"])
    assert v3.validate_reply_v3({"action": {"type": "spar"}, "note": "x"}, clean=True)["action"] == {
        "type": "spar"}
    assert protocol.HURRY > 1


def _country(s, monkeypatch, people):
    """A road of nodes 500 apart to the east, a guard or two, and her feet."""
    grid = SimpleNamespace(pts=[(500.0 * i, 0.0, 0.0) for i in range(30)], z_tol=None,
                           adj=[[j for j in (i - 1, i + 1) if 0 <= j < 30] for i in range(30)])
    s.nav, s.walks = grid, []
    s.cur["nearby"] = [dict(ref=f"000000B{i}", base="000000C1", ft=35, pos=[x, 0.0, 0.0], dead=0, hostile=0)
                       for i, x in enumerate(people)]

    def travel(session, place):
        s.walks.append(place[0])
        s.cur["pos"] = list(place)
        return {"outcome": "arrived", "steps": 4, "frames": 100}

    monkeypatch.setattr(partner.skills, "nav_for", lambda session, obs: grid)
    monkeypatch.setattr(partner.skills, "travel", travel)


def test_she_walks_to_a_place_without_people_by_herself(monkeypatch):
    # AI-412: life_01_025 went forward five times by hand, and then looked into a food bag instead.
    s = _session(monkeypatch)
    _country(s, monkeypatch, [900.0])
    row = partner.offer(s, s.cur)
    assert row and "walks off" in row["summary"]
    why, spent = partner._walk_apart(s)
    assert why is None and s.walks == [4000.0] and spent == {"steps": 4, "frames": 100}


def test_with_people_all_along_the_road_she_stays(monkeypatch):
    s = _session(monkeypatch)
    _country(s, monkeypatch, [900.0, 5000.0, 9000.0])
    assert partner.offer(s, s.cur) is None
    assert partner._walk_apart(s)[0] == "people_near" and not s.walks


def test_a_town_or_a_house_has_no_place_apart(monkeypatch):
    s = _session(monkeypatch)
    _country(s, monkeypatch, [900.0])
    town = SimpleNamespace(pts=s.nav.pts, adj=s.nav.adj, z_tol=None)
    monkeypatch.setattr(partner.skills, "nav_for", lambda session, obs: town)
    assert partner._apart(s) is None and partner.offer(s, s.cur) is None
