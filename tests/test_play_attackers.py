from types import SimpleNamespace

from vibqa.play import attackers


def _foe(ref, pos, *, act=-1, los=1, dead=0, hostile=1, yaw=None, mp=None):
    return {"ref": ref, "ft": 36, "base": "0x000C8924", "pos": pos, "act": act, "los": los,
            "dead": dead, "hostile": hostile, "yaw": yaw, "mp": mp}


def _session():
    names = {"000C8924": "Clannfear Runt", "000CA21D": "Sigil Stone"}
    world = SimpleNamespace(place=lambda cell: {"0001D0C8": "The Blood Feast"}.get(cell, ""))
    return SimpleNamespace(goal={"finish_targets": ["Sigil Stone"]}, world=world,
                           name_of=lambda ref, base: names.get(base) or names.get(ref))


def test_a_spell_aimed_at_us_from_above_counts_even_with_cover():
    session = _session()
    caster = _foe("0xFF002056", [0, 900, 848], act=2, los=0, yaw=3.15, mp=50)
    away = dict(caster, ref="0xFF002058", yaw=1.17)
    obs = dict(pos=[0, 0, 0], hp=176, nearby=[caster, away])
    attackers.observe(session, obs)
    assert not attackers.outstanding(session)
    attackers.observe(session, dict(obs, nearby=[dict(a, act=3, mp=40.1) for a in obs["nearby"]]))
    assert set(attackers.outstanding(session)) == {"FF002056"}


def test_objective_survives_cell_change_and_local_threats_until_confirmed_dead(monkeypatch):
    s = _session()
    s.opt = SimpleNamespace(goal="kvatch_sigil")
    foe = dict(_foe("0xFF00205C", [300, 0, 0], act=2), hp=75.6)
    obs = dict(cell_id="0x00021082", pos=[0, 0, 0], nearby=[foe], world_frame=90)
    attackers.observe(s, obs)
    monkeypatch.delenv("VIBQA_DUEL_RETURN_ATTACKER", raising=False)
    legacy = attackers.reminder(s, obs)
    assert "objective" not in legacy and "last_seen" not in legacy["foes"][0]
    monkeypatch.setenv("VIBQA_DUEL_RETURN_ATTACKER", "1")
    # c50. Even a nonhostile sighting updates the position. It never confirms death.
    moved = dict(foe, pos=[3197.03, 19651.98, 2102.58], hp=70.0, hostile=0)
    attackers.observe(s, dict(obs, cell_id="0x00021072", nearby=[moved], world_frame=150))
    tower = dict(obs, cell_id="0x0001D0C8", world_frame=765,
                 nearby=[dict(foe, ref=f"FF0020{i:02X}") for i in range(7)])
    attackers.observe(s, tower)
    reminder = attackers.reminder(s, tower)
    row = reminder["foes"][0]
    assert reminder["count"] == 8 and len(reminder["foes"]) == 6
    assert reminder["objective"] == row["ref"] == "FF00205C"
    assert not row["nearby"] and "last_bearing_deg" not in row
    assert row["last_seen"] == dict(cell="00021072", pos=[3197, 19652, 2103], hp=70, seconds_ago=10.2)
    assert attackers.reminder(s, tower) == reminder
    attackers.observe(s, dict(tower, nearby=[dict(foe, dead=1)]))
    assert attackers.reminder(s, tower)["objective"] == "FF002000"


def test_objective_keeps_route_target_and_omits_unobserved_health_and_age(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_RETURN_ATTACKER", "1")
    s = _session()
    s.opt = SimpleNamespace(goal="kvatch_sigil")
    s._attacker_search = SimpleNamespace(ref="FF00205C")
    guards = [_foe(ref, [200, 0, 0], act=2) for ref in ("FF002091", "FF00205C")]
    obs = dict(cell_id="0001D0C8", pos=[0, 0, 0], nearby=guards, world_frame=100)
    attackers.observe(s, obs)
    attackers.observe(s, dict(obs, nearby=[dict(guards[1], pos=None)], world_frame=110))
    view = attackers.reminder(s, dict(obs, world_frame=1, nearby=[]))
    assert view["objective"] == "FF00205C"
    assert view["foes"][0]["last_seen"] == dict(cell="0001D0C8", pos=[200, 0, 0])
    s.opt.goal = "different"
    assert "objective" not in attackers.reminder(s, obs)


def test_alerted_scamp_remains_selectable_when_other_floors_fill_the_list():
    from vibqa.play import protocol as P
    from vibqa.play import v3

    s = _session()
    doors = [dict(ft=24, ref=f"{i + 30:08X}", pos=[0, i * 20, 2500]) for i in range(12)]
    foe = _foe("FF00208E", [1000, 1000, 0])
    obs = dict(mode=1, pos=[0, 0, 0], rot=[0, 0, 0], nearby=[*doors, foe], cell_id="0001D0C8")

    def refs():
        view = v3.model_observation_v3(
            obs, turn=14, world0=0, names={}, last=None, name_of=s.name_of, clean=True,
            preferred_refs=attackers.preferred_refs(s, obs),
        )
        assert len(view["nearby"]) == P.NEARBY_MAX
        return v3.nearby_refs(view)

    assert "FF00208E" in refs()
    foe["hostile"] = 0
    assert "FF00208E" not in refs()
    s._attackers = {"FF00208E": {"dead": False}}
    assert "FF00208E" in refs()
    foe["dead"] = 1
    assert "FF00208E" not in refs()
    foe.update(hostile=1, dead=0, pos=[0, 4200, 0])
    assert "FF00208E" not in refs()
    s.goal = {}
    foe["pos"] = [1000, 1000, 0]
    assert "FF00208E" not in refs()


def test_an_attacker_left_in_another_cell_blocks_the_sigil_until_seen_dead():
    s = _session()
    here = [0.0, 0.0, 0.0]
    attackers.observe(s, {"pos": here, "hp": 100.0, "cell_id": "0x0001D0C8",
                          "nearby": [_foe("0xFF0020B2", [300.0, 0.0, 0.0], act=2),
                                     _foe("0xFF0020B3", [2000.0, 0.0, 0.0])]})
    assert set(attackers.outstanding(s)) == {"FF0020B2"}  # the far one never came for us
    stone = {"target": {"ref": "0x0001D4E0", "base": "0x000CA21D", "form_type": 18}}
    attackers.observe(s, {"pos": here, "hp": 100.0, "cell_id": "0x0001D4D5", "nearby": []})
    refusal = attackers.finish_refusal(s, {"type": "activate"}, stone)
    assert refusal["outcome"] == "refused" and "FF0020B2" in refusal["hint"]
    assert "The Blood Feast" in refusal["hint"]
    assert attackers.finish_refusal(s, {"type": "go_to", "ref": "0001D4E0"}, stone) is None
    door = {"target": {"ref": "0x00085F69", "base": "0x000182E8"}}
    assert attackers.finish_refusal(s, {"type": "activate"}, door) is None
    attackers.observe(s, {"pos": here, "hp": 100.0, "cell_id": "0x0001D0C8",
                          "nearby": [_foe("0xFF0020B2", [300.0, 0.0, 0.0], dead=1, hostile=0)]})
    assert attackers.finish_refusal(s, {"type": "activate"}, stone) is None


def test_a_loosed_arrow_and_a_hit_in_reach_count_but_a_drawn_bow_does_not():
    s = _session()
    far = [0.0, 1000.0, 0.0]
    aim = {"pos": [0.0, 0.0, 0.0], "hp": 100.0, "cell_id": "0x1",
           "nearby": [_foe("0x10", far, act=5, yaw=3.14159)]}
    attackers.observe(s, aim)
    assert not attackers.outstanding(s)
    attackers.observe(s, {**aim, "nearby": [_foe("0x10", far, act=3, yaw=3.14159)]})
    assert attackers.outstanding(s)["00000010"]["reason"] == "aimed_arrow"
    attackers.observe(s, {"pos": [0.0, 0.0, 0.0], "hp": 90.0, "cell_id": "0x1",
                          "nearby": [_foe("0x11", [150.0, 0.0, 0.0], los=0)]})
    assert attackers.outstanding(s)["00000011"]["reason"] == "inferred_hit_in_reach"


def test_an_empty_observation_still_resets_the_hit_baseline():
    # Codex review: HP 100 with an idle foe at 300, then HP 90 with nobody near, then HP 90 with an idle
    # foe at 90. No hit was taken while it was in reach.
    s = _session()
    steps = ((100.0, [_foe("0x12", [300.0, 0.0, 0.0])]), (90.0, []), (90.0, [_foe("0x12", [90.0, 0.0, 0.0])]))
    for hp, near in steps:
        attackers.observe(s, {"pos": [0.0, 0.0, 0.0], "hp": hp, "cell_id": "0x1", "nearby": near})
    assert not attackers.outstanding(s)


def test_search_the_other_side_of_the_door_where_a_foe_disappeared():
    s = _session()
    door = dict(ref="0001D4F0", destination="00085E4F", destination_name="Corridors",
                approach=[160, 860, 2356, -3.05])
    s.world.exits = lambda *_: [door]
    enemy = _foe("0xFF00207A", [106, 834, 2354], act=2)
    here = dict(cell_id="0x0001D0C8", pos=[-176, 757, 2354], nearby=[enemy, door])
    attackers.observe(s, here)
    assert "check_exit" not in attackers.reminder(s, here)["foes"][0]
    gone = dict(here, nearby=[door])
    attackers.observe(s, gone)
    assert attackers.reminder(s, gone)["foes"][0]["check_exit"] == {"ref": "0001D4F0", "to": "Corridors"}
    assert "FF00207A" in attackers.outstanding(s)
    door["approach"][2] += 900
    assert "check_exit" not in attackers.reminder(s, gone)["foes"][0]


def test_return_to_an_attackers_floor_through_a_seen_door(monkeypatch):
    from vibqa.play import floorroute

    session = _session()
    session.world._by_ref = {}
    session._attackers = {"FF002085": dict(pos=[-909, 107, -247], cell="0x0001D0C8", dead=False)}
    step = dict(ref="0001D104", leads_to="Rending Halls")
    calls = []

    def route(nav, world, cell, pos, goal_cell, goal):
        calls.append((cell, goal_cell, goal))
        return [step, dict(ref="0001D118", leads_to="The Blood Feast")]

    monkeypatch.setattr(floorroute, "chain", route)
    obs = dict(cell_id="0x0001D0C8", cflags=1, pos=[-584, 381, 434], nearby=[dict(ref="0x0001D104")])
    report = attackers.reminder(session, obs)
    assert calls == [(0x1D0C8, 0x1D0C8, [-909, 107, -247])]
    assert report["foes"][0]["return_door"] == step
    actor = dict(ref="0xFF002085", los=0)
    near = dict(obs, nearby=[*obs["nearby"], actor])
    report = attackers.reminder(session, near)
    assert report["foes"][0]["separate_floor"] and "separate_floor" in report["hint"]
    actor["los"] = 1
    assert "separate_floor" not in attackers.reminder(session, near)["foes"][0]
    assert "return_door" not in attackers.reminder(session, dict(obs, nearby=[]))["foes"][0]
    assert "return_door" not in attackers.reminder(session, dict(obs, cflags=16))["foes"][0]
    assert "return_door" not in attackers.reminder(session, dict(obs, pos=[0, 0, -250]))["foes"][0]
    assert "FF002085" in attackers.outstanding(session)


def test_remember_a_missing_attacker_across_exterior_cells_but_do_not_aim_through_doors():
    session = _session()
    session.world.same_space = lambda a, b: {a, b} == {"00021084", "00021085"}
    foe = _foe("0xFF002039", [300, 0, 0], act=2)
    start = {"cell_id": "0x00021084", "pos": [0, 0, 0], "rot": [0, 0, 0], "nearby": [foe]}
    attackers.observe(session, start)
    assert attackers.reminder(session, start)["foes"][0]["nearby"]
    outside = {**start, "cell_id": "0x00021085", "pos": [-7000, 0, 0], "nearby": []}
    attackers.observe(session, outside)
    last = attackers.reminder(session, outside)["foes"][0]
    assert not last["nearby"] and last["ref"] == "FF002039"
    assert last["last_distance"] == 7300 and last["last_bearing_deg"] == 90
    inside = {**outside, "cell_id": "0x0001D0C8"}
    last = attackers.reminder(session, inside)["foes"][0]
    assert "last_bearing_deg" not in last and "last_distance" not in last
    session.goal = {}
    assert attackers.reminder(session, start) is None
    session.goal = {"finish_targets": ["Sigil Stone"]}
    attackers.observe(session, {**start, "nearby": [{**foe, "dead": 1}]})
    assert attackers.reminder(session, start) is None
